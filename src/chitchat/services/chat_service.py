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
from chitchat.config.user_preferences import UserPreferences
from chitchat.db.models import (
    ChatMessageRow,
    ChatProfileRow,
    ChatSessionRow,
    DynamicStateRow,
    TurnResultRow,
    UserPersonaRow,
)
from chitchat.db.repositories import RepositoryRegistry
from chitchat.domain.chat_session import InvalidSessionTransitionError, validate_session_transition
from chitchat.domain.dynamic_state import DynamicCharacterState
from chitchat.domain.ids import new_id
from chitchat.domain.prompt_blocks import AssembledPrompt, estimate_tokens
from chitchat.domain.provider_contracts import (
    ChatCompletionMessage, ChatCompletionRequest, ChatSessionStatus, ModelGenerationSettings,
)
from chitchat.providers.base import ProviderApiError, ProviderConnectionError, ProviderError
from chitchat.providers.registry import ProviderRegistry
from chitchat.secrets.key_store import KeyStore, KeyStoreError
from chitchat.domain.scene import SceneState
from chitchat.services.dynamic_state_engine import DynamicStateEngine
from chitchat.services.prompt_service import PromptService
from chitchat.services.state_codec import decode_scene_state, encode_scene_state
from chitchat.security.websocket import FrameRateLimiter

logger = logging.getLogger(__name__)


class SessionConflictError(Exception):
    """세션이 스트리밍 중이거나 CAS revision/version 충돌이 발생한 경우(HTTP 409)."""


class ProviderDisabledError(Exception):
    """비활성화된 Provider가 런타임 호출된 경우(PROV-H09)."""

POST_TURN_TIMEOUT_SECONDS = 30.0

# 콜백 타입: delta 텍스트를 UI에 전달
OnChunkCallback = Callable[[str], None]
OnAnalyzingCallback = Callable[[str], None]  # (assistant_message_id)
OnFinishCallback = Callable[[str, dict[str, object] | None, str, str, int], None]  # (full_text, usage, message_id, turn_result_status, scene_revision)
OnErrorCallback = Callable[[str], None]

_CONTEXT_OVERFLOW_KEYWORDS = (
    "context_length",
    "context length",
    "context window",
    "maximum context",
    "too many tokens",
    "token limit",
    "prompt is too long",
    "input is too long",
    "exceeds the maximum",
    "exceeds context",
    "prompt tokens",
    "max_tokens",
)


def _is_context_overflow_error(exc: Exception) -> bool:
    """R2-H06: Provider 예외가 실제 HTTP 400 컨텍스트 길이 초과 시그널인지 판별한다(비-오버플로 400 오판 차단)."""
    if isinstance(exc, ProviderApiError):
        if exc.status_code != 400:
            return False
        msg = str(exc).casefold()
        return any(kw in msg for kw in _CONTEXT_OVERFLOW_KEYWORDS)
    if isinstance(exc, ProviderError):
        msg = str(exc).casefold()
        return any(kw in msg for kw in _CONTEXT_OVERFLOW_KEYWORDS)
    return False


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

    def _build_initial_dynamic_state(
        self, persona_id: str, session_id: str,
    ) -> DynamicCharacterState:
        """AIPersona source_persona_json에서 초기 RelationshipState를 투영해 DynamicCharacterState를 생성한다."""
        persona = self._repos.ai_personas.get_by_id(persona_id)
        if persona is None or not persona.enabled:
            raise ValueError(f"활성 AIPersona를 찾을 수 없습니다: {persona_id}")
        from chitchat.domain.vibesmith_persona import RelationshipState
        initial_relationship = RelationshipState()
        try:
            source = json.loads(persona.source_persona_json or "{}")
            raw_relationship = source.get("social_model", {}).get("relationship_state")
            if isinstance(raw_relationship, dict):
                initial_relationship = RelationshipState.model_validate(raw_relationship)
        except (json.JSONDecodeError, TypeError, ValueError) as exc:
            raise ValueError(f"AIPersona source 관계 상태가 유효하지 않습니다: {persona_id}") from exc
        engine = self._dse or DynamicStateEngine()
        return engine.create_initial_state(persona_id, session_id, initial_relationship)

    def recover_stuck_streaming_sessions(self) -> int:
        """FD-09 / MED-03: 앱 기동 시 DB에 status='streaming'으로 고착된 세션을 stopped로 복구한다."""
        recovered = 0
        now = datetime.now(timezone.utc).isoformat()
        for session in self._repos.chat_sessions.get_all():
            if session.status == "streaming":
                session.status = "stopped"
                session.updated_at = now
                self._repos.chat_sessions.upsert(session)
                recovered += 1
        return recovered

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
        dynamic_states: list[DynamicCharacterState] = []
        active_persona_ids: list[str] = []
        for persona_id in json.loads(cp.ai_persona_ids_json):
            dynamic_states.append(self._build_initial_dynamic_state(persona_id, row.id))
            active_persona_ids.append(persona_id)
        # FD-05 / HIGH-04: 신규 세션 생성 시 SceneState.present_character_ids를 활성 AI 페르소나 ID로 초기화
        scene = SceneState(
            session_id=row.id,
            present_character_ids=active_persona_ids,
            updated_at_iso=now,
        )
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

    def get_turn_result_status(self, assistant_message_id: str) -> str | None:
        """어시스턴트 메시지에 연결된 TurnResult의 analysis_status를 반환한다."""
        row = self._repos.turn_results.get_by_assistant_message_id(assistant_message_id)
        return row.analysis_status if row is not None else None

    def get_available_chat_profiles(self) -> list[ChatProfileRow]:
        """사용 가능한 채팅 프로필 목록을 반환한다."""
        return self._repos.chat_profiles.get_all()

    def get_available_user_personas(self) -> list[UserPersonaRow]:
        """사용 가능한 사용자 페르소나 목록을 반환한다."""
        return self._repos.user_personas.get_all()

    def delete_session(self, session_id: str) -> bool:
        """[v0.1.2] 채팅 세션과 관련 메시지를 삭제한다.

        FD-09 / MED-03: 락을 보유한 상태에서 _session_locks를 제거하는 경합을 막기 위해
        _session_locks 정리는 close_and_delete_session의 락 해제 이후 수행한다.
        """
        deleted = self._repos.chat_sessions.delete_graph(session_id)
        if deleted:
            self._ws_capabilities.pop(session_id, None)
            self._session_frame_limiters.pop(session_id, None)
            self._session_pending_turns.pop(session_id, None)
        return deleted

    async def close_and_delete_session(self, session_id: str) -> bool:
        """새 turn을 차단하고 session lock 안에서 graph를 삭제한다."""
        self._closing_sessions.add(session_id)
        deleted = False
        try:
            task = self._session_tasks.get(session_id)
            if task is not None and not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
            async with self._session_locks[session_id]:
                deleted = self.delete_session(session_id)
                return deleted
        finally:
            self._closing_sessions.discard(session_id)
            if deleted:
                lock = self._session_locks.get(session_id)
                if lock is not None and not lock.locked():
                    self._session_locks.pop(session_id, None)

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
            # FD-01 / CRIT-01: 스냅샷 조립 지역 변수를 msg_content로 분리하여 파라미터 content(어시스턴트 응답 원문) 섀도잉 방지
            for message in prompt_snapshot.messages:
                encoded = message.content.encode("utf-8")
                remaining = 64 * 1024 - provider_used
                if remaining <= 0:
                    break
                msg_content = encoded[: min(16 * 1024, remaining)].decode("utf-8", errors="ignore")
                provider_messages.append({"role": message.role, "content": msg_content})
                provider_used += len(msg_content.encode("utf-8"))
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
        # FD-05 / MED-04: 실실행(_start_stream_unlocked)과 동일한 기본값(최근 63건, max_output_tokens=2048) 정렬
        rows = self._repos.chat_messages.get_recent_by_session(session_id, limit=63)
        return self._prompt_svc.build_prompt(
            chat_profile_id=session.chat_profile_id,
            user_persona_id=session.user_persona_id,
            history_messages=[(row.role, row.content) for row in rows],
            current_input=content,
            context_budget=capability.context_window_tokens or 8192,
            max_output_tokens=settings.get("max_output_tokens", 2048),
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
        on_analyzing: OnAnalyzingCallback | None = None,
    ) -> None:
        """한 세션의 Provider/후처리 턴을 single-writer로 직렬화한다."""
        async with self._session_locks[session_id]:
            if on_analyzing is not None:
                await self._start_stream_unlocked(
                    session_id, on_chunk, on_finish, on_error, user_message_id, on_analyzing,
                )
            else:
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
        on_analyzing: OnAnalyzingCallback | None = None,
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
        try:
            # FD-09 / MED-03: _session_tasks 등록을 _session_locks 획득 내부로 이동해 덮어쓰기 경합 제거
            async with self._session_locks[session_id]:
                if current_task is not None:
                    self._session_tasks[session_id] = current_task
                try:
                    user_message = self.save_user_message(session_id, content)
                    if on_analyzing is not None:
                        await self._start_stream_unlocked(
                            session_id, on_chunk, on_finish, on_error, user_message.id, on_analyzing,
                        )
                    else:
                        await self._start_stream_unlocked(
                            session_id, on_chunk, on_finish, on_error, user_message.id,
                        )
                finally:
                    if self._session_tasks.get(session_id) is current_task:
                        self._session_tasks.pop(session_id, None)
        finally:
            self._session_pending_turns[session_id] -= 1

    async def _start_stream_unlocked(
        self,
        session_id: str,
        on_chunk: OnChunkCallback,
        on_finish: OnFinishCallback,
        on_error: OnErrorCallback,
        user_message_id: str | None,
        on_analyzing: OnAnalyzingCallback | None = None,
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

            # Provider 로드 (PROV-H09: 비활성화 차단)
            prov = self._repos.providers.get_by_id(mp.provider_profile_id)
            if not prov:
                raise ValueError("Provider를 찾을 수 없습니다")
            if not prov.enabled:
                raise ProviderDisabledError("Provider가 비활성화되어 있습니다.")

            # API Key 조회 (PROV-M02: LM Studio도 secret_ref 존재 시 로컬 토큰 로드)
            api_key: str | None = None
            if prov.secret_ref:
                api_key = self._key_store.get_key(prov.id, prov.provider_kind)
                if api_key is None and prov.provider_kind != "lm_studio":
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

            # 프롬프트 조립 (FD-12: capability.supported_parameters 필터링 + max_output_tokens 클램핑)
            settings = json.loads(mp.settings_json)
            capability = self._repos.model_cache.get_by_provider_model(
                mp.provider_profile_id, mp.model_id,
            )
            if capability is None:
                raise ValueError("모델 capability cache가 없습니다.")
            context_budget = capability.context_window_tokens or 8192
            raw_max_output = int(settings.get("max_output_tokens", 2048))
            if capability.max_output_tokens is not None:
                max_output = max(1, min(raw_max_output, capability.max_output_tokens))
            else:
                max_output = max(1, raw_max_output)

            # PROV-M03: supported_parameters_json == "[]"인 모델은 빈 집합을 엄격 적용(미파싱 시에만 None)
            supported_params: set[str] | None = None
            if capability.supported_parameters_json:
                try:
                    raw_supported = json.loads(capability.supported_parameters_json)
                    if isinstance(raw_supported, list):
                        supported_params = {str(p) for p in raw_supported if isinstance(p, str)}
                except (json.JSONDecodeError, TypeError):
                    supported_params = None

            # Provider 프로필 데이터
            from chitchat.domain.provider_contracts import ProviderProfileData
            profile_data = ProviderProfileData(
                id=prov.id, name=prov.name, provider_kind=prov.provider_kind,  # type: ignore[arg-type]
                base_url=prov.base_url, secret_ref=prov.secret_ref,
                timeout_seconds=prov.timeout_seconds,
            )
            filtered_settings: dict[str, Any] = {}
            for k, v in settings.items():
                if k not in ModelGenerationSettings.model_fields:
                    continue
                if k == "max_output_tokens":
                    filtered_settings[k] = max_output
                    continue
                if supported_params is not None and k not in supported_params:
                    continue
                filtered_settings[k] = v
            filtered_settings["max_output_tokens"] = max_output
            gen_settings = ModelGenerationSettings(**filtered_settings)
            stream_enabled = bool(UserPreferences.instance().streaming_enabled)

            # 스트리밍 실행 (FD-05 / HIGH-01: Provider 400 컨텍스트 초과 시 히스토리/로어북 50% 축소 후 1회 재시도)
            adapter = self._providers.get(prov.provider_kind)  # type: ignore[arg-type]
            full_text = ""
            last_usage: dict[str, object] | None = None
            attempt_history = history
            attempt_history_ids = history_ids
            attempt_lore_max_tokens = 3000
            attempt_world_max_tokens = 5000
            assembled: AssembledPrompt | None = None

            for attempt in range(2):
                assembled = self._prompt_svc.build_prompt(
                    chat_profile_id=session.chat_profile_id,
                    user_persona_id=session.user_persona_id,
                    history_messages=attempt_history,
                    current_input=current_user.content,
                    context_budget=context_budget,
                    max_output_tokens=max_output,
                    history_message_ids=attempt_history_ids,
                    session_id=session_id,
                    lorebook_max_tokens=attempt_lore_max_tokens,
                    worldbook_max_tokens=attempt_world_max_tokens,
                )
                messages = [ChatCompletionMessage(role=m.role, content=m.content) for m in assembled.messages]
                request = ChatCompletionRequest(
                    provider_profile_id=prov.id,
                    model_id=mp.model_id,
                    messages=messages,
                    settings=gen_settings,
                    stream=stream_enabled,
                )
                full_text = ""
                last_usage = None
                try:
                    stream = adapter.stream_chat(profile_data, request, api_key)
                    async with asyncio.timeout(prov.timeout_seconds):
                        try:
                            async for chunk in stream:
                                if chunk.delta:
                                    full_text += chunk.delta
                                    if len(full_text.encode("utf-8")) > 2 * 1024 * 1024:
                                        raise ValueError("Provider 출력이 UTF-8 2 MiB 상한을 초과했습니다.")
                                    on_chunk(chunk.delta)
                                if chunk.usage:
                                    last_usage = chunk.usage
                        finally:
                            close = getattr(stream, "aclose", None)
                            if close is not None:
                                await close()
                    break
                except Exception as stream_exc:
                    if attempt == 0 and not full_text and _is_context_overflow_error(stream_exc):
                        logger.warning(
                            "Provider 컨텍스트 초과 감지(%s) — 컨텍스트 50%% 축소 후 1회 재시도합니다.",
                            type(stream_exc).__name__,
                        )
                        if attempt_history:
                            drop_count = max(1, len(attempt_history) // 2)
                            attempt_history = attempt_history[drop_count:]
                            attempt_history_ids = attempt_history_ids[drop_count:]
                        else:
                            # R2-H06: 히스토리가 비어 있을 때는 worldbook 예산도 50% 축소
                            attempt_world_max_tokens = max(500, attempt_world_max_tokens // 2)
                        attempt_lore_max_tokens = max(500, attempt_lore_max_tokens // 2)
                        continue
                    raise

            if not full_text.strip():
                raise ValueError("Provider 응답이 비어 있어 턴을 완료할 수 없습니다.")

            # 어시스턴트 메시지 저장
            # [v1.0.0] 저장된 메시지 ID를 on_finish에 전달하여 Inspector가 스냅샷을 조회할 수 있게 한다
            saved_msg = self.save_assistant_message(session_id, full_text, assembled, last_usage)

            # FD-02: AI 응답 DB 커밋 직후 후처리 진입(analyzing) 이벤트 송신
            if on_analyzing is not None:
                on_analyzing(saved_msg.id)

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
            # 사용자가 취소함 → streaming → stopped (R2-H07: streaming 상태일 때만 전이 가드)
            session = self._repos.chat_sessions.get_by_id(session_id)
            if session and session.status == "streaming":
                self._transition(session, "stopped")
            on_error("스트리밍이 취소되었습니다.")
        except Exception as exc:
            # 에러 발생 → streaming → failed (PROV-H08/H09: 원인별 안전한 사용자 메시지 세분화)
            logger.error("스트리밍 실패: %s", type(exc).__name__)
            session = self._repos.chat_sessions.get_by_id(session_id)
            if session and session.status == "streaming":
                self._transition(session, "failed")
            if isinstance(exc, KeyStoreError):
                on_error("Provider API Key 설정을 확인해주세요.")
            elif isinstance(exc, ProviderDisabledError):
                on_error("Provider가 비활성화되어 있습니다. 공급자 설정에서 활성화하세요.")
            elif isinstance(exc, ProviderConnectionError):
                on_error("공급자 서버에 연결할 수 없습니다. 네트워크 또는 LM Studio 서버 실행 상태를 확인해주세요.")
            elif isinstance(exc, ProviderApiError):
                if exc.status_code in (401, 403):
                    on_error("API Key 인증에 실패했습니다(401/403). 공급자 설정에서 API Key와 권한을 확인해주세요.")
                elif exc.status_code == 402:
                    on_error("공급자 크레딧 또는 잔액이 부족합니다(402). 결제/잔액을 확인해주세요.")
                elif exc.status_code == 404:
                    on_error("선택한 모델을 공급자에서 찾을 수 없습니다(404). 모델 목록을 새로고침해주세요.")
                elif exc.status_code == 429:
                    on_error("요청 한도를 초과했습니다(429). 잠시 후 다시 시도해주세요.")
                elif exc.status_code == 400:
                    on_error("요청 파라미터 또는 컨텍스트 길이 오류(400)가 발생했습니다. 모델 설정을 확인해주세요.")
                else:
                    on_error("AI 스트리밍 처리에 실패했습니다.")
            elif isinstance(exc, TimeoutError):
                on_error("AI 응답이 시간 초과되었습니다. 타임아웃 설정이나 네트워크 상태를 확인해주세요.")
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

            # 3. FD-11: 64메시지 초과 장기 세션의 롤링 누적 요약 갱신 (비차단)
            if self._repos.chat_messages.count_by_session(session_id) > 64:
                try:
                    self.refresh_rolling_digest(session_id)
                except Exception:
                    logger.warning("롤링 누적 요약 갱신 실패 (비차단)", exc_info=True)

            # 4. scene_revision 결정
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

    def refresh_rolling_digest(self, session_id: str) -> str:
        """FD-11: 64메시지(32턴) 초과 장기 세션에서 윈도우 밖 오래된 턴 요약을 rolling_digest(<=1200자)로 압축 저장한다."""
        scene_row = self._repos.scene_states.get_by_session_id(session_id)
        if scene_row is None:
            return ""
        scene = decode_scene_state(scene_row.state_blob, expected_session_id=session_id)
        total_messages = self._repos.chat_messages.count_by_session(session_id)
        if total_messages <= 64:
            return scene.rolling_digest

        # R2-M02: 스냅샷 blob을 제외한 경량 조회 사용
        turn_results = self._repos.turn_results.get_summaries_by_session_id(session_id)
        overflow_turns = max(1, (total_messages - 64 + 1) // 2)
        older_count = max(overflow_turns, len(turn_results) - 32)
        older_rows = turn_results[:older_count]

        entries: list[str] = []
        for idx, tr_row in enumerate(older_rows, start=1):
            try:
                tr_data = json.loads(tr_row.result_json or "{}")
            except (json.JSONDecodeError, TypeError):
                continue
            summary = str(tr_data.get("summary") or "").strip()
            if not summary or summary.startswith("[분석 실패]") or summary.startswith("[후처리 "):
                continue
            t_num = tr_data.get("turn_number", idx)
            entries.append(f"T{t_num}: {summary}")

        if not entries:
            return scene.rolling_digest

        # R2-M01: 균형 슬라이딩 요약 — 전체가 1200자 이내면 전량 유지, 초과 시 초기 앵커(~400자) + 최신 유실 구간(~780자) 유지
        full_joined = " | ".join(entries)
        if len(full_joined) <= 1200:
            digest = full_joined
        else:
            anchor_budget = 400
            anchor_parts: list[str] = []
            anchor_used = 0
            anchor_end_idx = 0
            for idx, entry in enumerate(entries):
                sep = 3 if anchor_parts else 0
                if anchor_used + sep + len(entry) <= anchor_budget:
                    anchor_parts.append(entry)
                    anchor_used += sep + len(entry)
                    anchor_end_idx = idx + 1
                else:
                    if not anchor_parts:
                        anchor_parts.append(entry[: anchor_budget - 1].rstrip() + "…")
                        anchor_used = len(anchor_parts[0])
                        anchor_end_idx = 1
                    break

            bridge = " | … | "
            tail_budget = max(100, 1200 - anchor_used - len(bridge))
            tail_parts: list[str] = []
            tail_used = 0
            for entry in reversed(entries[anchor_end_idx:]):
                sep = 3 if tail_parts else 0
                if tail_used + sep + len(entry) <= tail_budget:
                    tail_parts.insert(0, entry)
                    tail_used += sep + len(entry)
                else:
                    if not tail_parts:
                        tail_parts.append(entry[: tail_budget - 1].rstrip() + "…")
                    break

            if tail_parts:
                digest = (" | ".join(anchor_parts) + bridge + " | ".join(tail_parts))[:1200]
            else:
                digest = " | ".join(anchor_parts)[:1200]

        if digest != scene.rolling_digest:
            scene.rolling_digest = digest
            scene_row.state_blob = encode_scene_state(scene)
            scene_row.updated_at = datetime.now(timezone.utc).isoformat()
            self._repos.scene_states.upsert(scene_row)
        return digest

    # --- FD-10: 플레이어 제어 (되감기, 재생성, 후처리 재시도, 수동 상태 편집, 초기화, 프로필 전환) ---

    def _check_session_not_busy_fast(self, session_id: str) -> None:
        """R2-M04: 스트리밍 또는 락 점유 중인 세션에 대한 FD-10 REST 요청을 대기 없이 즉시 HTTP 409로 거부한다."""
        lock = self._session_locks.get(session_id)
        if lock is not None and lock.locked():
            raise SessionConflictError("세션이 스트리밍 또는 다른 작업을 처리 중입니다.")
        session = self._repos.chat_sessions.get_by_id(session_id)
        if session is None:
            raise LookupError("세션을 찾을 수 없습니다.")
        if session.status == "streaming":
            raise SessionConflictError("스트리밍 중에는 세션 상태를 변경할 수 없습니다.")

    def _require_editable_session(self, session_id: str) -> ChatSessionRow:
        session = self._repos.chat_sessions.get_by_id(session_id)
        if session is None:
            raise LookupError("세션을 찾을 수 없습니다.")
        if session.status == "streaming":
            raise SessionConflictError("스트리밍 중에는 세션 상태를 변경할 수 없습니다.")
        return session

    async def rewind_session(
        self,
        session_id: str,
        message_id: str,
        *,
        include_target: bool = True,
    ) -> dict[str, Any]:
        """FD-10/R2-M04: 지정 message_id 이후(include_target 포함 여부) 메시지·턴 결과를 삭제하고 직전 스냅샷으로 복원한다."""
        self._check_session_not_busy_fast(session_id)
        async with self._session_locks[session_id]:
            self._require_editable_session(session_id)
            all_msgs = self._repos.chat_messages.get_by_session(session_id)
            target_idx = next((idx for idx, m in enumerate(all_msgs) if m.id == message_id), None)
            if target_idx is None:
                raise LookupError("되감기 대상 메시지를 찾을 수 없습니다.")
            start_idx = target_idx if include_target else target_idx + 1
            # R2-M04: assistant 메시지 기준 include_target=True 되감기 시 쌍을 이룬 user 메시지도 함께 제거(고아 user 방지)
            if include_target and all_msgs[target_idx].role == "assistant":
                tr_for_target = self._repos.turn_results.get_by_assistant_message_id(message_id)
                paired_user_idx: int | None = None
                if tr_for_target is not None:
                    paired_user_idx = next(
                        (idx for idx, m in enumerate(all_msgs[:target_idx]) if m.id == tr_for_target.user_message_id),
                        None,
                    )
                if paired_user_idx is None and target_idx > 0 and all_msgs[target_idx - 1].role == "user":
                    paired_user_idx = target_idx - 1
                if paired_user_idx is not None:
                    start_idx = paired_user_idx
            delete_msgs = all_msgs[start_idx:]
            if not delete_msgs:
                scene_row = self._repos.scene_states.get_by_session_id(session_id)
                return {
                    "session_id": session_id,
                    "deleted_messages": 0,
                    "deleted_turn_results": 0,
                    "scene_revision": scene_row.revision if scene_row else 1,
                    "restored_from_snapshot": False,
                }
            delete_ids = [m.id for m in delete_msgs]
            delete_id_set = set(delete_ids)

            # 삭제 대상 중 가장 이른 TurnResult의 pre-turn 스냅샷을 탐색
            turn_results = self._repos.turn_results.get_by_session_id(session_id)
            earliest_snapshot: TurnResultRow | None = next(
                (
                    tr for tr in turn_results
                    if tr.user_message_id in delete_id_set or tr.assistant_message_id in delete_id_set
                ),
                None,
            )
            del_msgs, del_trs, scene_rev, restored = self._repos.rollback_messages_and_restore_snapshot(
                session_id=session_id,
                delete_message_ids=delete_ids,
                pre_scene_blob=earliest_snapshot.pre_scene_blob if earliest_snapshot else None,
                pre_dynamic_blobs_json=earliest_snapshot.pre_dynamic_blobs_json if earliest_snapshot else None,
            )
            return {
                "session_id": session_id,
                "deleted_messages": del_msgs,
                "deleted_turn_results": del_trs,
                "scene_revision": scene_rev,
                "restored_from_snapshot": restored,
            }

    async def regenerate_message(
        self,
        session_id: str,
        message_id: str,
        *,
        override_content: str | None = None,
    ) -> dict[str, Any]:
        """FD-10: 마지막 어시스턴트 턴을 직전 스냅샷으로 원자적 롤백하고 재전송할 사용자 입력을 반환한다."""
        self._check_session_not_busy_fast(session_id)
        async with self._session_locks[session_id]:
            self._require_editable_session(session_id)
            all_msgs = self._repos.chat_messages.get_by_session(session_id)
            if not all_msgs:
                raise LookupError("세션에 메시지가 없습니다.")
            last_asst = next((m for m in reversed(all_msgs) if m.role == "assistant"), None)
            if last_asst is None or last_asst.id != message_id:
                raise ValueError("가장 최근 어시스턴트 메시지만 재생성할 수 있습니다.")

            tr_row = self._repos.turn_results.get_by_assistant_message_id(message_id)
            asst_idx = next(idx for idx, m in enumerate(all_msgs) if m.id == message_id)
            paired_user: ChatMessageRow | None = None
            if tr_row is not None:
                paired_user = next((m for m in all_msgs if m.id == tr_row.user_message_id), None)
            if paired_user is None:
                paired_user = next(
                    (m for m in reversed(all_msgs[:asst_idx]) if m.role == "user"),
                    None,
                )
            if paired_user is None:
                raise ValueError("재생성할 어시스턴트 메시지의 원본 사용자 메시지를 찾을 수 없습니다.")

            user_content = override_content if (override_content and override_content.strip()) else paired_user.content
            delete_ids = [m.id for m in all_msgs[all_msgs.index(paired_user):]]
            _del_m, _del_tr, scene_rev, restored = self._repos.rollback_messages_and_restore_snapshot(
                session_id=session_id,
                delete_message_ids=delete_ids,
                pre_scene_blob=tr_row.pre_scene_blob if tr_row else None,
                pre_dynamic_blobs_json=tr_row.pre_dynamic_blobs_json if tr_row else None,
            )
            return {
                "session_id": session_id,
                "rolled_back_message_id": message_id,
                "user_content": user_content,
                "scene_revision": scene_rev,
                "restored_from_snapshot": restored,
            }

    async def retry_turn_analysis(
        self, session_id: str, message_id: str,
    ) -> TurnResultRow:
        """FD-10/R2-H03: 최신 어시스턴트 턴의 failed/partial 후처리를 재실행하고 CAS 적용한다."""
        self._check_session_not_busy_fast(session_id)
        async with self._session_locks[session_id]:
            self._require_editable_session(session_id)
            if not self._pta:
                raise ValueError("PostTurnAnalyzer가 설정되어 있지 않습니다.")
            asst_msg = self._repos.chat_messages.get_by_id(message_id)
            if asst_msg is None or asst_msg.session_id != session_id or asst_msg.role != "assistant":
                raise LookupError("어시스턴트 메시지를 찾을 수 없습니다.")

            all_msgs = self._repos.chat_messages.get_by_session(session_id)
            # R2-H03: 과거 턴 재분석 시 최신 상태·스냅샷 체인 오염을 막기 위해 최신 어시스턴트 턴만 허용
            last_asst = next((m for m in reversed(all_msgs) if m.role == "assistant"), None)
            if last_asst is None or last_asst.id != message_id:
                raise ValueError(
                    "가장 최근 어시스턴트 턴만 재분석할 수 있습니다. 과거 턴을 수정하려면 되감기(rewind)를 사용하세요."
                )

            existing_tr = self._repos.turn_results.get_by_assistant_message_id(message_id)
            if existing_tr is not None and existing_tr.analysis_status not in {"failed", "partial"}:
                raise ValueError("이미 성공 처리된 턴은 재분석할 수 없습니다.")

            asst_idx = next((idx for idx, m in enumerate(all_msgs) if m.id == message_id), None)
            if asst_idx is None:
                raise LookupError("메시지를 찾을 수 없습니다.")
            user_msg: ChatMessageRow | None = None
            if existing_tr is not None:
                user_msg = self._repos.chat_messages.get_by_id(existing_tr.user_message_id)
            if user_msg is None:
                user_msg = next((m for m in reversed(all_msgs[:asst_idx]) if m.role == "user"), None)
            if user_msg is None:
                raise ValueError("대응하는 사용자 메시지를 찾을 수 없습니다.")

            turn_number = sum(1 for m in all_msgs[: asst_idx + 1] if m.role == "assistant")

            # R2-H03: partial 턴은 1차 시도에서 DynamicState가 이미 커밋되었으므로 pre_dynamic_blobs_json으로 선복원해 이중 누적 차단
            if (
                existing_tr is not None
                and existing_tr.analysis_status == "partial"
                and existing_tr.pre_dynamic_blobs_json is not None
            ):
                self._repos.restore_dynamic_snapshot(
                    session_id=session_id,
                    pre_dynamic_blobs_json=existing_tr.pre_dynamic_blobs_json,
                    restored_turn_number=max(0, turn_number - 1),
                )

            async with asyncio.timeout(POST_TURN_TIMEOUT_SECONDS):
                turn_result, next_scene, updated_states = await self._pta.analyze_turn(
                    session_id=session_id,
                    user_msg_id=user_msg.id,
                    assistant_msg_id=asst_msg.id,
                    user_text=user_msg.content,
                    assistant_text=asst_msg.content,
                    turn_number=turn_number,
                )
            self._repos.apply_post_turn_result(
                turn_result=turn_result,
                next_scene_state=next_scene,
                dynamic_state_updates=updated_states,
                replace_existing=True,
            )
            saved_tr = self._repos.turn_results.get_by_assistant_message_id(message_id)
            if saved_tr is None:
                raise RuntimeError("재분석 결과 저장 후 조회에 실패했습니다.")
            return saved_tr

    async def update_scene_state_manual(
        self,
        session_id: str,
        *,
        expected_revision: int,
        updates: dict[str, Any],
    ) -> SceneState:
        """FD-10/R2-M05: SQL CAS(expected_revision) 및 present_character_ids 검증 후 SceneState를 수동 갱신한다."""
        self._check_session_not_busy_fast(session_id)
        async with self._session_locks[session_id]:
            session = self._require_editable_session(session_id)
            scene_row = self._repos.scene_states.get_by_session_id(session_id)
            if scene_row is None:
                raise LookupError("장면 상태를 찾을 수 없습니다.")
            if scene_row.revision != expected_revision:
                raise SessionConflictError(
                    f"SceneState revision 충돌: expected={expected_revision}, current={scene_row.revision}"
                )
            # R2-M05: present_character_ids가 현재 세션 ChatProfile의 활성 페르소나인지 검증
            if "present_character_ids" in updates and updates["present_character_ids"] is not None:
                cp = self._repos.chat_profiles.get_by_id(session.chat_profile_id)
                allowed_ids = set(json.loads(cp.ai_persona_ids_json or "[]")) if cp else set()
                for cid in updates["present_character_ids"]:
                    persona = self._repos.ai_personas.get_by_id(cid)
                    if persona is None or not persona.enabled or cid not in allowed_ids:
                        raise ValueError(f"현재 세션에 존재하지 않거나 비활성화된 character_id입니다: {cid}")

            current = decode_scene_state(scene_row.state_blob, expected_session_id=session_id)
            now_iso = datetime.now(timezone.utc).isoformat()
            merged = current.model_dump()
            for field in (
                "location", "time_label", "present_character_ids", "situation_summary",
                "active_events", "active_facts", "unresolved_hooks", "scene_flags", "rolling_digest",
            ):
                if field in updates and updates[field] is not None:
                    merged[field] = updates[field]
            merged["revision"] = current.revision + 1
            merged["updated_at_iso"] = now_iso
            next_scene = SceneState.model_validate(merged)

            updated = self._repos.cas_update_scene_state(
                session_id=session_id,
                expected_revision=expected_revision,
                next_scene=next_scene,
            )
            if not updated:
                raise SessionConflictError("SceneState revision CAS 충돌이 발생했습니다.")
            return next_scene

    async def update_dynamic_state_manual(
        self,
        session_id: str,
        character_id: str,
        *,
        expected_version: int,
        updates: dict[str, Any],
    ) -> DynamicCharacterState:
        """FD-10/R2-M05: SQL CAS(expected_version) 및 topic_comfort 32개 상한 검증 후 DynamicCharacterState를 수동 갱신한다."""
        self._check_session_not_busy_fast(session_id)
        async with self._session_locks[session_id]:
            self._require_editable_session(session_id)
            ds_row = self._repos.dynamic_states.get_by_character_session(character_id, session_id)
            if ds_row is None:
                raise LookupError("캐릭터 동적 상태를 찾을 수 없습니다.")
            if ds_row.version != expected_version:
                raise SessionConflictError(
                    f"DynamicState version 충돌: expected={expected_version}, current={ds_row.version}"
                )
            engine = self._dse or DynamicStateEngine()
            state = engine.decompress_state(
                ds_row.state_blob,
                expected_character_id=character_id,
                expected_session_id=session_id,
            )
            rel_updates = updates.get("relationship_state")
            if isinstance(rel_updates, dict):
                rel_data = state.relationship_state.model_dump()
                for axis, val in rel_updates.items():
                    if axis in rel_data and axis != "topic_comfort" and isinstance(val, int) and not isinstance(val, bool):
                        rel_data[axis] = max(0, min(100, val))
                from chitchat.domain.vibesmith_persona import RelationshipState
                state.relationship_state = RelationshipState.model_validate(rel_data)
            topic_updates = updates.get("topic_comfort")
            if isinstance(topic_updates, dict):
                if len(topic_updates) > 32:
                    raise ValueError("topic_comfort는 최대 32개 주제까지만 허용됩니다.")
                cleaned_topics: dict[str, int] = {}
                for topic, score in topic_updates.items():
                    t_key = str(topic).strip()
                    if t_key and isinstance(score, int) and not isinstance(score, bool):
                        cleaned_topics[t_key[:80]] = max(0, min(100, score))
                if len(cleaned_topics) > 32:
                    raise ValueError("topic_comfort는 최대 32개 주제까지만 허용됩니다.")
                state.relationship_state.topic_comfort = cleaned_topics
            if updates.get("current_emotional_state") is not None:
                state.current_emotional_state = str(updates["current_emotional_state"]).strip()[:500]
            if "active_defense_strategy" in updates:
                raw_def = updates["active_defense_strategy"]
                state.active_defense_strategy = "" if raw_def is None else str(raw_def).strip()[:500]

            now_iso = datetime.now(timezone.utc).isoformat()
            state.version += 1
            state.updated_at_iso = now_iso
            updated = self._repos.cas_update_dynamic_state(
                character_id=character_id,
                session_id=session_id,
                expected_version=expected_version,
                next_state=state,
            )
            if not updated:
                raise SessionConflictError("DynamicState version CAS 충돌이 발생했습니다.")
            return state

    async def reset_session_state(
        self, session_id: str, *, scope: str = "all",
    ) -> dict[str, Any]:
        """FD-10/R2-H01: 단일 트랜잭션에서 지정 범위(scene|dynamic|all) 상태와 모든 MemoryRow·비활성 캐릭터를 초기화한다."""
        if scope not in {"scene", "dynamic", "all"}:
            raise ValueError("scope는 'scene', 'dynamic', 'all' 중 하나여야 합니다.")
        self._check_session_not_busy_fast(session_id)
        async with self._session_locks[session_id]:
            session = self._require_editable_session(session_id)
            cp = self._repos.chat_profiles.get_by_id(session.chat_profile_id)
            persona_ids = json.loads(cp.ai_persona_ids_json) if cp else []
            active_persona_ids = [
                pid for pid in persona_ids
                if (p := self._repos.ai_personas.get_by_id(pid)) is not None and p.enabled
            ]
            initial_dynamic_states = (
                [self._build_initial_dynamic_state(pid, session_id) for pid in active_persona_ids]
                if scope in {"dynamic", "all"}
                else []
            )
            scene_rev, reset_char_ids = self._repos.reset_session_states_tx(
                session_id=session_id,
                reset_scene=scope in {"scene", "all"},
                active_persona_ids=active_persona_ids,
                reset_dynamic=scope in {"dynamic", "all"},
                initial_dynamic_states=initial_dynamic_states,
            )
            return {
                "session_id": session_id,
                "scope": scope,
                "scene_revision": scene_rev,
                "reset_character_ids": reset_char_ids,
            }

    async def switch_session_profile(
        self, session_id: str, chat_profile_id: str,
    ) -> dict[str, Any]:
        """FD-10: 세션 중도 ChatProfile 전환 및 신규 활성 캐릭터 DynamicState 초기 투영/SceneState 동기화."""
        self._check_session_not_busy_fast(session_id)
        async with self._session_locks[session_id]:
            session = self._require_editable_session(session_id)
            cp = self._repos.chat_profiles.get_by_id(chat_profile_id)
            if cp is None:
                raise LookupError("ChatProfile을 찾을 수 없습니다.")
            persona_ids = json.loads(cp.ai_persona_ids_json)
            active_persona_ids: list[str] = []
            initialized_ids: list[str] = []
            engine = self._dse or DynamicStateEngine()
            now_iso = datetime.now(timezone.utc).isoformat()

            for pid in persona_ids:
                persona = self._repos.ai_personas.get_by_id(pid)
                if persona is None or not persona.enabled:
                    continue
                active_persona_ids.append(pid)
                if self._repos.dynamic_states.get_by_character_session(pid, session_id) is None:
                    initial_state = self._build_initial_dynamic_state(pid, session_id)
                    self._repos.dynamic_states.upsert(DynamicStateRow(
                        id=new_id("state_"),
                        character_id=pid,
                        session_id=session_id,
                        state_blob=engine.compress_state(initial_state),
                        version=initial_state.version,
                        turn_count=0,
                        updated_at=now_iso,
                    ))
                    initialized_ids.append(pid)

            session.chat_profile_id = chat_profile_id
            session.updated_at = now_iso
            self._repos.chat_sessions.upsert(session)

            scene_row = self._repos.scene_states.get_by_session_id(session_id)
            scene_rev = scene_row.revision if scene_row else 1
            if scene_row is not None:
                current_scene = decode_scene_state(scene_row.state_blob, expected_session_id=session_id)
                if current_scene.present_character_ids != active_persona_ids:
                    merged = current_scene.model_dump()
                    merged["present_character_ids"] = active_persona_ids
                    merged["revision"] = current_scene.revision + 1
                    merged["updated_at_iso"] = now_iso
                    next_scene = SceneState.model_validate(merged)
                    scene_row.state_blob = encode_scene_state(next_scene)
                    scene_row.revision = next_scene.revision
                    scene_row.updated_at = now_iso
                    self._repos.scene_states.upsert(scene_row)
                    scene_rev = next_scene.revision

            return {
                "id": session.id,
                "title": session.title,
                "status": session.status,
                "chat_profile_id": session.chat_profile_id,
                "scene_revision": scene_rev,
                "initialized_character_ids": initialized_ids,
            }
