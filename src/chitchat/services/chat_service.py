# src/chitchat/services/chat_service.py
# [v1.0.0] 채팅 스트리밍 서비스
#
# [v0.1.0b0 → v1.0.0 변경사항]
# - DynamicStateEngine 주입: 스트리밍 완료 후 캐릭터 동적 상태 자동 갱신
# - 기억/관계/감정 변화를 ZSTD 압축 blob으로 SQLite에 영속화
# 스트리밍 실행/취소, 세션 상태 전이, 메시지 저장을 관리한다.
from __future__ import annotations
import asyncio
import json
import logging
import secrets
from collections.abc import Callable
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Tuple
from chitchat.db.models import ChatMessageRow, ChatProfileRow, ChatSessionRow, UserPersonaRow
from chitchat.db.repositories import RepositoryRegistry
from chitchat.domain.chat_session import InvalidSessionTransitionError, validate_session_transition
from chitchat.domain.ids import new_id
from chitchat.domain.prompt_blocks import AssembledPrompt, estimate_tokens
from chitchat.domain.provider_contracts import (
    ChatCompletionMessage, ChatCompletionRequest, ChatSessionStatus, ModelGenerationSettings,
)
from chitchat.providers.registry import ProviderRegistry
from chitchat.secrets.key_store import KeyStore, KeyStoreError
from chitchat.domain.scene import SceneState
from chitchat.services.dynamic_state_engine import DynamicStateEngine
from chitchat.services.prompt_service import PromptService
from chitchat.security.websocket import FrameRateLimiter

logger = logging.getLogger(__name__)

POST_TURN_TIMEOUT_SECONDS = 30.0

# 콜백 타입: delta 텍스트를 UI에 전달
OnChunkCallback = Callable[[str], None]
OnFinishCallback = Callable[[str, dict[str, object] | None, str, str, int], None]  # (full_text, usage, message_id, turn_result_status, scene_revision)
OnErrorCallback = Callable[[str], None]


class ChatService:
    """채팅 스트리밍 서비스.

    세션 생성, 메시지 저장, 스트리밍 실행/취소를 관리한다.
    [v1.2.0] PostTurnAnalyzer를 통해 매 턴 후 장면/캐릭터 상태를 원자적 트랜잭션으로 분석/갱신한다.
    """
    def __init__(
        self,
        repos: RepositoryRegistry,
        providers: ProviderRegistry,
        key_store: KeyStore,
        prompt_service: PromptService,
        dynamic_state_engine: DynamicStateEngine | None = None,
        post_turn_analyzer: Any | None = None,
    ) -> None:
        self._repos = repos
        self._providers = providers
        self._key_store = key_store
        self._prompt_svc = prompt_service
        self._dse = dynamic_state_engine
        self._pta = post_turn_analyzer
        self._session_tasks: dict[str, asyncio.Task[None]] = {}
        self._session_locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._session_frame_limiters: defaultdict[str, FrameRateLimiter] = defaultdict(FrameRateLimiter)
        self._session_pending_turns: defaultdict[str, int] = defaultdict(int)
        self._ws_capabilities: dict[str, str] = {}
        self._session_ws_connections: defaultdict[str, int] = defaultdict(int)
        self._closing_sessions: set[str] = set()

    # --- 세션 관리 ---

    def create_session(self, title: str, chat_profile_id: str, user_persona_id: str) -> ChatSessionRow:
        """새 세션, SceneState와 selected character state를 원자적으로 생성한다."""
        cp = self._repos.chat_profiles.get_by_id(chat_profile_id)
        if cp is None:
            raise ValueError("ChatProfile을 찾을 수 없습니다.")
        user_persona = self._repos.user_personas.get_by_id(user_persona_id)
        if user_persona is None or not user_persona.enabled:
            raise ValueError("활성 UserPersona를 찾을 수 없습니다.")
        now = datetime.now(timezone.utc).isoformat()
        row = ChatSessionRow(
            id=new_id("cs_"), title=title, chat_profile_id=chat_profile_id,
            user_persona_id=user_persona_id, status="draft",
            created_at=now, updated_at=now,
        )
        scene = SceneState(session_id=row.id, updated_at_iso=now)
        engine = self._dse or DynamicStateEngine()
        dynamic_states = []
        from chitchat.domain.vibesmith_persona import RelationshipState
        for persona_id in json.loads(cp.ai_persona_ids_json):
            persona = self._repos.ai_personas.get_by_id(persona_id)
            if persona is None or not persona.enabled:
                raise ValueError(f"활성 AIPersona를 찾을 수 없습니다: {persona_id}")
            initial_relationship = RelationshipState()
            try:
                source = json.loads(persona.source_persona_json or "{}")
                raw_relationship = source.get("social_model", {}).get("relationship_state")
                if isinstance(raw_relationship, dict):
                    initial_relationship = RelationshipState.model_validate(raw_relationship)
            except (json.JSONDecodeError, TypeError, ValueError) as exc:
                raise ValueError(f"AIPersona source 관계 상태가 유효하지 않습니다: {persona_id}") from exc
            dynamic_states.append(engine.create_initial_state(
                persona_id, row.id, initial_relationship,
            ))
        return self._repos.chat_sessions.create_with_scene(row, scene, dynamic_states)

    def get_session(self, id_: str) -> ChatSessionRow | None:
        return self._repos.chat_sessions.get_by_id(id_)

    def get_all_sessions(self) -> list[ChatSessionRow]:
        return self._repos.chat_sessions.get_all()

    def get_session_messages(self, session_id: str) -> list[ChatMessageRow]:
        return self._repos.chat_messages.get_by_session(session_id)

    def get_session_message_page(
        self, session_id: str, *, limit: int = 50, before_id: str | None = None,
    ) -> tuple[list[ChatMessageRow], bool]:
        return self._repos.chat_messages.get_page_by_session(
            session_id, limit=limit, before_id=before_id,
        )

    def get_session_message_preview_page(
        self, session_id: str, *, limit: int = 50, before_id: str | None = None,
    ) -> tuple[list[Any], bool]:
        return self._repos.chat_messages.get_preview_page_by_session(
            session_id, limit=limit, before_id=before_id,
        )

    def get_message(self, message_id: str) -> ChatMessageRow | None:
        return self._repos.chat_messages.get_by_id(message_id)

    def get_available_chat_profiles(self) -> list[ChatProfileRow]:
        """사용 가능한 채팅 프로필 목록을 반환한다."""
        return self._repos.chat_profiles.get_all()

    def get_available_user_personas(self) -> list[UserPersonaRow]:
        """사용 가능한 사용자 페르소나 목록을 반환한다."""
        return self._repos.user_personas.get_all()

    def delete_session(self, session_id: str) -> bool:
        """[v0.1.2] 채팅 세션과 관련 메시지를 삭제한다.

        세션 삭제 시 해당 세션의 모든 메시지도 함께 삭제된다.
        """
        deleted = self._repos.chat_sessions.delete_graph(session_id)
        if deleted:
            self._ws_capabilities.pop(session_id, None)
            self._session_locks.pop(session_id, None)
            self._session_frame_limiters.pop(session_id, None)
            self._session_pending_turns.pop(session_id, None)
        return deleted

    async def close_and_delete_session(self, session_id: str) -> bool:
        """새 turn을 차단하고 session lock 안에서 graph를 삭제한다."""
        self._closing_sessions.add(session_id)
        try:
            task = self._session_tasks.get(session_id)
            if task is not None and not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
            async with self._session_locks[session_id]:
                return self.delete_session(session_id)
        finally:
            self._closing_sessions.discard(session_id)

    def acquire_ws_connection(self, session_id: str, *, limit: int = 2) -> None:
        if self._session_ws_connections[session_id] >= limit:
            raise ValueError("세션 WebSocket connection limit을 초과했습니다.")
        self._session_ws_connections[session_id] += 1

    def release_ws_connection(self, session_id: str) -> None:
        if self._session_ws_connections.get(session_id, 0) <= 1:
            self._session_ws_connections.pop(session_id, None)
        else:
            self._session_ws_connections[session_id] -= 1

    def issue_ws_capability(self, session_id: str) -> str:
        """REST-authorized caller에게 session-bound 단기 runtime capability를 발급한다."""
        if self._repos.chat_sessions.get_by_id(session_id) is None:
            raise ValueError("세션을 찾을 수 없습니다.")
        capability = secrets.token_urlsafe(32)
        self._ws_capabilities[session_id] = capability
        return capability

    def validate_ws_capability(self, session_id: str, capability: str | None) -> bool:
        expected = self._ws_capabilities.get(session_id)
        return bool(expected and capability and secrets.compare_digest(expected, capability))

    def consume_ws_capability(self, session_id: str, capability: str | None) -> bool:
        if not self.validate_ws_capability(session_id, capability):
            return False
        self._ws_capabilities.pop(session_id, None)
        return True

    def check_ws_frame(self, session_id: str, frame: str) -> None:
        """같은 session의 모든 connection frame을 하나의 limiter로 집계한다."""
        self._session_frame_limiters[session_id].check(frame)


    def _transition(self, session: ChatSessionRow, target: ChatSessionStatus) -> ChatSessionRow:
        """세션 상태를 전이한다."""
        current = session.status
        if not validate_session_transition(current, target):  # type: ignore[arg-type]
            raise InvalidSessionTransitionError(current, target)  # type: ignore[arg-type]
        session.status = target
        session.updated_at = datetime.now(timezone.utc).isoformat()
        return self._repos.chat_sessions.upsert(session)

    # --- 메시지 저장 ---

    def save_user_message(self, session_id: str, content: str) -> ChatMessageRow:
        """사용자 메시지를 저장한다."""
        if len(content.encode("utf-8")) > 32 * 1024:
            raise ValueError("사용자 메시지는 UTF-8 32 KiB를 초과할 수 없습니다.")
        now = datetime.now(timezone.utc).isoformat()
        row = ChatMessageRow(
            id=new_id("msg_"), session_id=session_id, role="user",
            content=content, token_estimate=estimate_tokens(content),
            created_at=now,
        )
        return self._repos.chat_messages.insert(row)

    def save_assistant_message(
        self, session_id: str, content: str,
        prompt_snapshot: AssembledPrompt | None = None,
        usage: dict[str, object] | None = None,
    ) -> ChatMessageRow:
        """[v0.1.3] 어시스턴트 메시지를 저장한다.

        prompt_snapshot이 전달되면 spec §12.6 규격의 PromptSnapshot을 생성한다.
        포함 필드: chat_profile_id, user_persona_id, model_profile_id,
        prompt_order, blocks, matched_lore_entry_ids,
        truncated_history_message_ids, total_token_estimate, created_at_iso
        """
        now = datetime.now(timezone.utc).isoformat()
        snapshot_json: str | None = None
        if prompt_snapshot:
            # [v0.1.3] 세션에서 프로필 정보를 조회하여 spec §12.6 필드를 채운다
            chat_profile_id = ""
            user_persona_id = ""
            model_profile_id = ""
            session = self._repos.chat_sessions.get_by_id(session_id)
            if session:
                chat_profile_id = session.chat_profile_id
                user_persona_id = session.user_persona_id
                cp = self._repos.chat_profiles.get_by_id(session.chat_profile_id)
                if cp:
                    model_profile_id = cp.model_profile_id

            # 로어북 매칭 ID: assembled에서 수집된 ID 사용
            matched_lore_ids = prompt_snapshot.matched_lore_entry_ids

            # 프롬프트 순서: 블록 종류 목록
            prompt_order = [
                {"kind": b.kind, "token_estimate": b.token_estimate}
                for b in prompt_snapshot.blocks
            ]

            provider_messages: list[dict[str, str]] = []
            provider_used = 0
            for message in prompt_snapshot.messages:
                encoded = message.content.encode("utf-8")
                remaining = 64 * 1024 - provider_used
                if remaining <= 0:
                    break
                content = encoded[: min(16 * 1024, remaining)].decode("utf-8", errors="ignore")
                provider_messages.append({"role": message.role, "content": content})
                provider_used += len(content.encode("utf-8"))
            snapshot = {
                "chat_profile_id": chat_profile_id,
                "user_persona_id": user_persona_id,
                "model_profile_id": model_profile_id,
                "prompt_order": prompt_order,
                "blocks": [
                    {"kind": b.kind, "token_estimate": b.token_estimate,
                     "source_id": b.source_id, "source_category": b.source_category}
                    for b in prompt_snapshot.blocks
                ],
                "matched_lore_entry_ids": matched_lore_ids,
                # [v0.1.4] spec §12.6: 잘린 히스토리 메시지 ID를 assembled에서 수집
                "truncated_history_message_ids": prompt_snapshot.truncated_history_message_ids,
                "total_token_estimate": prompt_snapshot.total_tokens,
                "budget_tokens": prompt_snapshot.budget_tokens,
                "history_count": prompt_snapshot.history_count,
                "truncated_count": prompt_snapshot.truncated_count,
                "usage": usage,
                "provider_messages": provider_messages,
                "provider_payload_bytes": provider_used,
                "created_at_iso": now,
            }
            snapshot_json = json.dumps(snapshot, ensure_ascii=False)
            if len(snapshot_json.encode("utf-8")) > 256 * 1024:
                snapshot_json = json.dumps({
                    "chat_profile_id": chat_profile_id,
                    "user_persona_id": user_persona_id,
                    "model_profile_id": model_profile_id,
                    "total_token_estimate": prompt_snapshot.total_tokens,
                    "history_count": prompt_snapshot.history_count,
                    "truncated_count": prompt_snapshot.truncated_count,
                    "snapshot_truncated": True,
                    "created_at_iso": now,
                }, ensure_ascii=False)
        row = ChatMessageRow(
            id=new_id("msg_"), session_id=session_id, role="assistant",
            content=content, prompt_snapshot_json=snapshot_json,
            token_estimate=estimate_tokens(content), created_at=now,
        )
        return self._repos.chat_messages.insert(row)

    def build_prompt_preview(self, session_id: str, content: str) -> AssembledPrompt:
        """DB write/Provider 호출 없이 현재 입력의 bounded prompt를 조립한다."""
        if not content.strip() or len(content.encode("utf-8")) > 32 * 1024:
            raise ValueError("사용자 메시지는 비어 있지 않은 UTF-8 32 KiB 이하여야 합니다.")
        session = self._repos.chat_sessions.get_by_id(session_id)
        if session is None:
            raise ValueError("세션을 찾을 수 없습니다.")
        cp = self._repos.chat_profiles.get_by_id(session.chat_profile_id)
        if cp is None:
            raise ValueError("ChatProfile을 찾을 수 없습니다.")
        mp = self._repos.model_profiles.get_by_id(cp.model_profile_id)
        if mp is None:
            raise ValueError("ModelProfile을 찾을 수 없습니다.")
        capability = self._repos.model_cache.get_by_provider_model(
            mp.provider_profile_id, mp.model_id,
        )
        if capability is None:
            raise ValueError("모델 capability cache가 없습니다.")
        settings = json.loads(mp.settings_json)
        rows = self._repos.chat_messages.get_recent_by_session(session_id, limit=64)
        return self._prompt_svc.build_prompt(
            chat_profile_id=session.chat_profile_id,
            user_persona_id=session.user_persona_id,
            history_messages=[(row.role, row.content) for row in rows],
            current_input=content,
            context_budget=capability.context_window_tokens or 8192,
            max_output_tokens=settings.get("max_output_tokens", 1024),
            history_message_ids=[row.id for row in rows],
            session_id=session_id,
        )

    # --- 스트리밍 ---

    async def start_stream(
        self,
        session_id: str,
        on_chunk: OnChunkCallback,
        on_finish: OnFinishCallback,
        on_error: OnErrorCallback,
        user_message_id: str | None = None,
    ) -> None:
        """한 세션의 Provider/후처리 턴을 single-writer로 직렬화한다."""
        async with self._session_locks[session_id]:
            await self._start_stream_unlocked(
                session_id, on_chunk, on_finish, on_error, user_message_id,
            )

    async def start_user_turn(
        self,
        session_id: str,
        content: str,
        on_chunk: OnChunkCallback,
        on_finish: OnFinishCallback,
        on_error: OnErrorCallback,
    ) -> None:
        """frame acceptance 이후 user save부터 post-turn까지 인과 순서로 직렬화한다."""
        if session_id in self._closing_sessions:
            on_error("세션이 종료 중입니다.")
            return
        if self._session_pending_turns[session_id] >= 2:
            on_error("세션의 대기 중인 턴이 가득 찼습니다. 현재 응답 후 다시 시도하세요.")
            return
        self._session_pending_turns[session_id] += 1
        current_task = asyncio.current_task()
        if current_task is not None:
            self._session_tasks[session_id] = current_task
        try:
            async with self._session_locks[session_id]:
                user_message = self.save_user_message(session_id, content)
                await self._start_stream_unlocked(
                    session_id, on_chunk, on_finish, on_error, user_message.id,
                )
        finally:
            self._session_pending_turns[session_id] -= 1
            if self._session_tasks.get(session_id) is current_task:
                self._session_tasks.pop(session_id, None)

    async def _start_stream_unlocked(
        self,
        session_id: str,
        on_chunk: OnChunkCallback,
        on_finish: OnFinishCallback,
        on_error: OnErrorCallback,
        user_message_id: str | None,
    ) -> None:
        """스트리밍을 시작한다.

        1. 세션을 active → streaming으로 전이한다.
        2. 프롬프트를 조립한다.
        3. Provider의 stream_chat()을 호출하여 chunk를 수신한다.
        4. 완료 시 streaming → active로 전이하고 메시지를 저장한다.
        """
        session = self._repos.chat_sessions.get_by_id(session_id)
        if not session:
            on_error("세션을 찾을 수 없습니다.")
            return

        try:
            # draft/stopped/failed는 다음 전송 전에 active로 복구한다.
            if session.status in {"draft", "stopped", "failed"}:
                session = self._transition(session, "active")

            session = self._transition(session, "streaming")

            # ChatProfile 로드
            cp = self._repos.chat_profiles.get_by_id(session.chat_profile_id)
            if not cp:
                raise ValueError("ChatProfile을 찾을 수 없습니다")

            # ModelProfile 로드
            mp = self._repos.model_profiles.get_by_id(cp.model_profile_id)
            if not mp:
                raise ValueError("ModelProfile을 찾을 수 없습니다")

            # Provider 로드
            prov = self._repos.providers.get_by_id(mp.provider_profile_id)
            if not prov:
                raise ValueError("Provider를 찾을 수 없습니다")

            # API Key 조회
            api_key: str | None = None
            if prov.provider_kind != "lm_studio" and prov.secret_ref:
                api_key = self._key_store.get_key(prov.id, prov.provider_kind)
                if api_key is None:
                    raise KeyStoreError(
                        "보안 저장소 업그레이드로 인해 기존 API Key가 유실되었거나 마이그레이션이 필요합니다. "
                        "Provider 설정 화면에서 API Key를 다시 입력하고 저장해주세요."
                    )

            # 히스토리 로드
            msgs = self._repos.chat_messages.get_recent_by_session(session_id, limit=64)
            current_user = (
                self._repos.chat_messages.get_by_id(user_message_id)
                if user_message_id else next((m for m in reversed(msgs) if m.role == "user"), None)
            )
            if current_user is None or current_user.session_id != session_id or current_user.role != "user":
                raise ValueError("현재 턴의 user message를 찾을 수 없습니다.")
            history_rows = [m for m in msgs if m.id != current_user.id]
            history = [(m.role, m.content) for m in history_rows]
            # [v0.1.4] 잘린 메시지 ID 추적을 위해 ID 리스트 추출
            history_ids = [m.id for m in history_rows]

            # 프롬프트 조립
            settings = json.loads(mp.settings_json)
            capability = self._repos.model_cache.get_by_provider_model(
                mp.provider_profile_id, mp.model_id,
            )
            if capability is None:
                raise ValueError("모델 capability cache가 없습니다.")
            context_budget = capability.context_window_tokens or 8192
            max_output = settings.get("max_output_tokens", 2048)

            assembled = self._prompt_svc.build_prompt(
                chat_profile_id=session.chat_profile_id,
                user_persona_id=session.user_persona_id,
                history_messages=history,
                current_input=current_user.content,
                context_budget=context_budget,
                max_output_tokens=max_output,
                history_message_ids=history_ids,
                session_id=session_id,
            )

            messages = [ChatCompletionMessage(role=m.role, content=m.content) for m in assembled.messages]
            gen_settings = ModelGenerationSettings(**{k: v for k, v in settings.items()
                if k in ModelGenerationSettings.model_fields})
            request = ChatCompletionRequest(
                provider_profile_id=prov.id,
                model_id=mp.model_id, messages=messages, settings=gen_settings,
            )

            # Provider 프로필 데이터
            from chitchat.domain.provider_contracts import ProviderProfileData
            profile_data = ProviderProfileData(
                id=prov.id, name=prov.name, provider_kind=prov.provider_kind,  # type: ignore[arg-type]
                base_url=prov.base_url, secret_ref=prov.secret_ref,
                timeout_seconds=prov.timeout_seconds,
            )

            # 스트리밍 실행
            adapter = self._providers.get(prov.provider_kind)  # type: ignore[arg-type]
            full_text = ""
            last_usage: dict[str, object] | None = None

            stream = adapter.stream_chat(profile_data, request, api_key)
            async with asyncio.timeout(prov.timeout_seconds):
                try:
                    async for chunk in stream:
                        full_text += chunk.delta
                        if len(full_text.encode("utf-8")) > 2 * 1024 * 1024:
                            raise ValueError("Provider 출력이 UTF-8 2 MiB 상한을 초과했습니다.")
                        on_chunk(chunk.delta)
                        if chunk.usage:
                            last_usage = chunk.usage
                        if chunk.finish_reason:
                            break
                finally:
                    close = getattr(stream, "aclose", None)
                    if close is not None:
                        await close()

            if not full_text.strip():
                raise ValueError("Provider 응답이 비어 있어 턴을 완료할 수 없습니다.")

            # 어시스턴트 메시지 저장
            # [v1.0.0] 저장된 메시지 ID를 on_finish에 전달하여 Inspector가 스냅샷을 조회할 수 있게 한다
            saved_msg = self.save_assistant_message(session_id, full_text, assembled, last_usage)

            # [v1.2.0] 동적 상태 및 장면 상태 통합 후처리 프로세스 실행
            # user 메시지와 assistant 메시지 ID를 확보하여 후처리 엔진 호출
            user_msg = current_user
            assistant_msg = saved_msg

            turn_count = self._repos.chat_messages.count_by_session_role(session_id, "assistant")

            turn_result_status = "no_change"
            scene_revision = 1

            if user_msg and assistant_msg:
                turn_result_status, scene_revision = await self._post_turn_process(
                    session_id, user_msg, assistant_msg, turn_count
                )

            # streaming → active 전이
            session = self._repos.chat_sessions.get_by_id(session_id)
            if session:
                self._transition(session, "active")

            on_finish(full_text, last_usage, saved_msg.id, turn_result_status, scene_revision)

        except asyncio.CancelledError:
            # 사용자가 취소함 → streaming → stopped
            session = self._repos.chat_sessions.get_by_id(session_id)
            if session:
                self._transition(session, "stopped")
            on_error("스트리밍이 취소되었습니다.")
        except Exception as exc:
            # 에러 발생 → streaming → failed
            logger.error("스트리밍 실패: %s", type(exc).__name__)
            session = self._repos.chat_sessions.get_by_id(session_id)
            if session and session.status == "streaming":
                self._transition(session, "failed")
            if isinstance(exc, KeyStoreError):
                on_error("Provider API Key 설정을 확인해주세요.")
            else:
                on_error("AI 스트리밍 처리에 실패했습니다.")

    # [v0.1.0b0 Remediation] run_stream(), stop_stream() 삭제
    # 삭제 사유: threading 기반 스트리밍은 ui/async_bridge.py의 AsyncSignalBridge로 대체.
    # 삭제 버전: v0.1.0b0 정합성 감사 Remediation

    # --- 동적 상태 갱신 ---

    async def _post_turn_process(
        self,
        session_id: str,
        user_msg: ChatMessageRow,
        assistant_msg: ChatMessageRow,
        turn_number: int
    ) -> Tuple[str, int]:
        """대화 완료 후 장면 상태와 캐릭터 동적 상태를 통합 분석하고 원자적 트랜잭션으로 저장한다.

        [v1.2.0] PostTurnAnalyzer 분석 구동 및 DB 원자적 저장 적용.
        """
        if not self._pta:
            logger.warning("PostTurnAnalyzer가 제공되지 않았습니다. 폴백 실행.")
            return "no_change", 1

        try:
            # 1. PostTurnAnalyzer 통합 분석 수행 (30초 timeout, low temp 0.1)
            async with asyncio.timeout(POST_TURN_TIMEOUT_SECONDS):
                turn_result, next_scene, updated_states = await self._pta.analyze_turn(
                    session_id=session_id,
                    user_msg_id=user_msg.id,
                    assistant_msg_id=assistant_msg.id,
                    user_text=user_msg.content,
                    assistant_text=assistant_msg.content,
                    turn_number=turn_number
                )

            # 2. DB 원자적 롤백 트랜잭션 저장 적용 (TR-SC08)
            self._repos.apply_post_turn_result(
                turn_result=turn_result,
                next_scene_state=next_scene,
                dynamic_state_updates=updated_states
            )

            # 3. scene_revision 결정
            if turn_result.analysis_status == "applied" and next_scene:
                scene_rev = next_scene.revision
            else:
                scene_row = self._repos.scene_states.get_by_session_id(session_id)
                scene_rev = scene_row.revision if scene_row else 1

            logger.info(
                "턴 후처리 프로세스 완료: 세션=%s, 상태=%s, 장면_revision=%d",
                session_id, turn_result.analysis_status, scene_rev
            )
            return turn_result.analysis_status, scene_rev

        except asyncio.CancelledError:
            from chitchat.domain.scene import TurnResult

            failed = TurnResult(
                session_id=session_id,
                user_message_id=user_msg.id,
                assistant_message_id=assistant_msg.id,
                turn_number=turn_number,
                summary="[후처리 취소] 대화는 보존되었으며 상태는 변경되지 않았습니다.",
                outcome="no_state_change",
                analysis_status="failed",
                analysis_error="CancelledError: 후처리 작업 취소",
                dynamic_state_mode="unchanged",
            )
            try:
                async with asyncio.timeout(2):
                    await asyncio.shield(
                        asyncio.to_thread(self._repos.record_failed_turn_result, failed),
                    )
            except Exception:
                logger.exception("취소된 턴의 durable failure 기록 실패")
            raise
        except Exception as exc:
            logger.exception("턴 후처리 프로세스 실패 (비차단)")
            from chitchat.domain.scene import TurnResult

            failed = TurnResult(
                session_id=session_id,
                user_message_id=user_msg.id,
                assistant_message_id=assistant_msg.id,
                turn_number=turn_number,
                summary="[후처리 실패] 대화는 보존되었으며 상태는 변경되지 않았습니다.",
                outcome="no_state_change",
                analysis_status="failed",
                analysis_error=f"{type(exc).__name__}: 후처리 상태 적용 실패",
                dynamic_state_mode="unchanged",
            )
            try:
                self._repos.record_failed_turn_result(failed)
            except Exception:
                logger.exception("durable failed TurnResult 보상 기록 실패")
            scene_row = self._repos.scene_states.get_by_session_id(session_id)
            return "failed", scene_row.revision if scene_row else 1
