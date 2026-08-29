# src/chitchat/services/post_turn_analyzer.py
# [v1.2.0] 통합 턴 결과 및 장면/캐릭터 상태 분석기

import asyncio
import json
import logging
import re
import unicodedata
from itertools import product
from datetime import datetime, timezone
from typing import Any, Tuple, Literal

from chitchat.db.repositories import RepositoryRegistry
from chitchat.domain.scene import SceneState, SceneStatePatch, TurnResult
from chitchat.domain.dynamic_state import DynamicCharacterState
from chitchat.services.dynamic_state_engine import DynamicStateEngine
from chitchat.services.state_codec import decode_scene_state

logger = logging.getLogger(__name__)

_MAX_ANALYSIS_MESSAGE_BYTES = 16 * 1024
_MAX_ANALYSIS_HISTORY_BYTES = 64 * 1024
_MAX_ANALYSIS_PROMPT_BYTES = 256 * 1024
_NON_COMMITMENT_PATTERN = re.compile(
    r"(?:\?|까$|나요$|니$|습니까$|않|(?:^|\s)안\s*|(?:^|\s)못\s*|아니|말자|려고|하려|"
    r"해볼|하고\s*싶|아마|만약|(?:으)?면(?:[\s,，]|$)|\bif\b|\bmaybe\b|\bnot\b|should\s+i)",
    re.IGNORECASE,
)


def _truncate_utf8(text: str, limit: int) -> str:
    encoded = text.encode("utf-8")
    if len(encoded) <= limit:
        return text
    return encoded[:limit].decode("utf-8", errors="ignore")


def build_bounded_analysis_history(message_rows: list[Any]) -> str:
    """최신 대화를 우선해 analyzer history를 64 KiB 안에 유지한다."""
    selected: list[str] = []
    used = 0
    for row in reversed(message_rows):
        content = _truncate_utf8(str(row.content), _MAX_ANALYSIS_MESSAGE_BYTES)
        piece = f"[{row.role}]: {content}"
        size = len(piece.encode("utf-8")) + 1
        if used + size > _MAX_ANALYSIS_HISTORY_BYTES:
            break
        selected.insert(0, piece)
        used += size
    return "\n".join(selected)


def validate_player_commitments(user_text: str, commitments: object) -> list[str]:
    """LLM commitment가 user 원문의 완전한 선언 절 exact span인지 검증한다."""
    if not isinstance(commitments, list):
        raise ValueError("player_commitments는 문자열 배열이어야 합니다.")
    clauses: dict[str, str] = {}
    for raw_clause in re.split(r"(?<=[.!?。！？])|[\n;]", user_text):
        raw = raw_clause.strip()
        normalized = raw.rstrip(".!?。！？").strip()
        if normalized:
            clauses[normalized] = raw
    validated: list[str] = []
    for item in commitments:
        if not isinstance(item, str):
            raise ValueError("player_commitments는 문자열 배열이어야 합니다.")
        commitment = item.strip().rstrip(".!?。！？").strip()
        source_clause = clauses.get(commitment)
        if not commitment or source_clause is None or _NON_COMMITMENT_PATTERN.search(source_clause):
            raise ValueError("player_commitments에 명시적 선언 절 근거가 없는 항목이 있습니다.")
        validated.append(commitment)
    return validated


def validate_scene_mutation_evidence(
    user_text: str,
    assistant_text: str,
    patch_data: object,
    *,
    character_names: dict[str, str] | None = None,
) -> None:
    """모든 Scene mutation의 typed target과 지정 message exact span을 검증한다."""
    if patch_data is None:
        return
    if not isinstance(patch_data, dict):
        raise ValueError("scene_patch는 JSON 객체 또는 null이어야 합니다.")
    character_names = character_names or {}
    try:
        patch = SceneStatePatch.model_validate(patch_data)
    except ValueError as exc:
        raise ValueError("scene mutation evidence schema가 유효하지 않습니다.") from exc

    expected: set[tuple[str, str]] = set()
    scalar_operations = {
        "location": "location_set",
        "time_label": "time_set",
        "situation_summary": "summary_set",
    }
    for field_name, operation in scalar_operations.items():
        value = getattr(patch, field_name)
        if value is not None:
            expected.add((operation, value))

    list_operations = {
        "characters_entered": "character_enter",
        "characters_left": "character_leave",
        "events_added": "event_add",
        "events_resolved": "event_resolve",
        "facts_added": "fact_add",
        "facts_removed": "fact_remove",
        "hooks_added": "hook_add",
        "hooks_resolved": "hook_resolve",
        "flags_removed": "flag_remove",
    }
    for field_name, operation in list_operations.items():
        expected.update((operation, target) for target in getattr(patch, field_name))
    expected.update(("flag_set", target) for target in patch.flags_set)

    supplied: set[tuple[str, str]] = set()
    messages = {"user": user_text, "assistant": assistant_text}
    for evidence in patch.evidence:
        pair = (evidence.operation, evidence.canonical_target)
        if pair not in expected or pair in supplied:
            raise ValueError("scene mutation evidence의 operation/target mapping이 유효하지 않습니다.")
        if evidence.source_span not in messages[evidence.source_message]:
            raise ValueError("scene mutation evidence span이 지정된 current-turn message에 없습니다.")
        normalized_span = _normalize_scene_claim(evidence.source_span)
        normalized_claim = _normalize_scene_claim(evidence.normalized_claim)
        if normalized_claim not in normalized_span:
            raise ValueError("scene mutation evidence normalized claim이 source span에 없습니다.")
        if evidence.operation in {
            "location_set", "time_set", "summary_set",
            "event_add", "event_resolve", "fact_add", "fact_remove",
            "hook_add", "hook_resolve",
        }:
            normalized_target = _normalize_scene_claim(evidence.canonical_target)
            if normalized_claim != normalized_target or normalized_target not in normalized_span:
                raise ValueError("scene mutation evidence가 text target과 인과적으로 연결되지 않았습니다.")
        elif evidence.operation in {"character_enter", "character_leave"}:
            name = character_names.get(evidence.canonical_target)
            if (
                name is None
                or normalized_claim != _normalize_scene_claim(name)
                or normalized_claim not in normalized_span
            ):
                raise ValueError("scene character mutation evidence의 canonical ID/name mapping이 없습니다.")
        elif evidence.operation in {"flag_set", "flag_remove"}:
            value = patch.flags_set.get(evidence.canonical_target)
            if not _flag_claim_matches(
                evidence.canonical_target, value, evidence.operation, normalized_claim,
            ):
                raise ValueError("scene flag mutation evidence의 canonical alias/state mapping이 없습니다.")
        supplied.add(pair)
    if supplied != expected:
        raise ValueError("scene mutation에 typed evidence가 없는 항목이 있습니다.")


def _normalize_scene_claim(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).casefold()
    return " ".join(normalized.split())


_FLAG_TOKEN_ALIASES: dict[str, set[str]] = {
    "door": {"door", "문이", "문을", "문은"},
    "room": {"room", "방이", "방을", "방은"},
    "window": {"window", "창문이", "창문을", "창문은"},
    "locked": {"locked", "잠겼", "잠긴", "잠금"},
    "open": {"open", "opened", "열렸", "열린", "열림"},
    "closed": {"closed", "닫혔", "닫힌", "닫힘"},
    "active": {"active", "활성"},
    "ready": {"ready", "준비"},
    "light": {"light", "불", "조명"},
    "on": {"on", "켜졌", "켜진"},
    "off": {"off", "꺼졌", "꺼진"},
}
_FLAG_INVERSE_ALIASES: dict[str, set[str]] = {
    "locked": {"unlocked", "잠금 해제", "열렸", "열린", "열림"},
    "open": {"closed", "닫혔", "닫힌", "닫힘"},
    "closed": {"open", "opened", "열렸", "열린", "열림"},
    "active": {"inactive", "비활성", "해제"},
    "ready": {"not ready", "준비 해제", "준비되지"},
    "on": {"off", "꺼졌", "꺼진"},
    "off": {"on", "켜졌", "켜진"},
}


def _flag_claim_matches(
    target: str,
    value: object,
    operation: str,
    normalized_claim: str,
) -> bool:
    tokens = target.casefold().split("_")
    match_groups: list[list[int]] = []
    for index, token in enumerate(tokens):
        inverse = operation == "flag_remove" or (operation == "flag_set" and value is False)
        aliases = (
            _FLAG_INVERSE_ALIASES.get(token)
            if inverse and index == len(tokens) - 1
            else None
        ) or _FLAG_TOKEN_ALIASES.get(token, {token})
        positions = [
            position
            for alias in aliases
            for position in _alias_positions(normalized_claim, alias)
        ]
        if not positions:
            return False
        match_groups.append(positions)
    if operation == "flag_set" and not isinstance(value, bool):
        normalized_value = _normalize_scene_claim(str(value))
        value_positions = _alias_positions(normalized_claim, normalized_value)
        if not value_positions:
            return False
        match_groups.append(value_positions)
    return any(max(indexes) - min(indexes) <= 64 for indexes in product(*match_groups))


def _alias_positions(claim: str, alias: str) -> list[int]:
    if alias.isascii() and re.fullmatch(r"[a-z0-9 ]+", alias):
        pattern = rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])"
        return [match.start() for match in re.finditer(pattern, claim)]
    positions: list[int] = []
    start = 0
    while (position := claim.find(alias, start)) >= 0:
        positions.append(position)
        start = position + max(1, len(alias))
    return positions

class PostTurnAnalyzer:
    """스트리밍 대화 완료 후 LLM을 1회 호출하여 턴 결과, 장면 패치, 캐릭터 동적 상태 변경을 통합 분석한다."""

    def __init__(
        self,
        repos: RepositoryRegistry,
        providers: Any,
        key_store: Any,
        dse: DynamicStateEngine
    ) -> None:
        self._repos = repos
        self._providers = providers
        self._key_store = key_store
        self._dse = dse

    async def analyze_turn(
        self,
        session_id: str,
        user_msg_id: str,
        assistant_msg_id: str,
        user_text: str,
        assistant_text: str,
        turn_number: int
    ) -> Tuple[TurnResult, SceneState | None, list[DynamicCharacterState]]:
        """1회 LLM 호출로 턴 요약, 패치, 캐릭터 상태 변화를 통합 도출한다.

        실패 시 fallback 분석 및 failed TurnResult를 반환한다. (TR-SC07)
        """
        now_iso = datetime.now(timezone.utc).isoformat()

        # 1. DB에서 현재 장면 상태 로드
        scene_row = self._repos.scene_states.get_by_session_id(session_id)
        if scene_row is None:
            raise ValueError(f"세션 '{session_id}'의 SceneState가 없습니다.")
        current_scene = decode_scene_state(
            scene_row.state_blob, expected_session_id=session_id,
        )

        # 2. 캐릭터 동적 상태 목록 로드 (세션에 참여 중인 모든 캐릭터들 대상)
        session_row = self._repos.chat_sessions.get_by_id(session_id)
        cp = self._repos.chat_profiles.get_by_id(session_row.chat_profile_id) if session_row else None
        persona_ids = json.loads(cp.ai_persona_ids_json or "[]") if cp else []

        dynamic_states = []
        character_names: dict[str, str] = {}
        for char_id in persona_ids:
            ds_row = self._repos.dynamic_states.get_by_character_session(char_id, session_id)
            if ds_row:
                state = self._dse.decompress_state(
                    ds_row.state_blob,
                    expected_character_id=char_id,
                    expected_session_id=session_id,
                )
            else:
                state = self._dse.create_initial_state(char_id, session_id)
            dynamic_states.append(state)

            persona = self._repos.ai_personas.get_by_id(char_id)
            if persona:
                character_names[char_id] = persona.name

        primary_char_name = next(iter(character_names.values()), "캐릭터")

        # 3. LLM 분석용 API 설정 로드
        mp = self._repos.model_profiles.get_by_id(cp.model_profile_id) if cp else None
        prov = self._repos.providers.get_by_id(mp.provider_profile_id) if mp else None

        if not mp or not prov:
            # Provider가 없어 LLM을 호출할 수 없는 경우 즉시 fallback 처리
            return self._fallback_result(
                session_id, user_msg_id, assistant_msg_id, user_text, assistant_text,
                current_scene, dynamic_states, turn_number, "No provider/model config available"
            )

        api_key: str | None = None
        if prov.provider_kind != "lm_studio" and prov.secret_ref:
            try:
                api_key = self._key_store.get_key(prov.id, prov.provider_kind)
            except Exception as e:
                return self._fallback_result(
                    session_id, user_msg_id, assistant_msg_id, user_text, assistant_text,
                    current_scene, dynamic_states, turn_number, f"KeyStore Error: {e}"
                )

        # 4. 프롬프트 조립
        # 최근 메시지를 byte budget 안에서 최신 순서로 보존한다.
        msg_rows = self._repos.chat_messages.get_recent_by_session(session_id, limit=10)
        history_text = build_bounded_analysis_history(msg_rows)

        analysis_prompt = self._build_prompt(current_scene, dynamic_states, primary_char_name, history_text)

        # 5. API 호출 (비스트리밍)
        from chitchat.domain.provider_contracts import (
            ChatCompletionMessage,
            ChatCompletionRequest,
            ModelGenerationSettings,
            ProviderProfileData,
        )

        request = ChatCompletionRequest(
            provider_profile_id=prov.id,
            model_id=mp.model_id,
            messages=[
                ChatCompletionMessage(role="system", content=analysis_prompt),
                ChatCompletionMessage(
                    role="user",
                    content="위 대화를 철저히 분석하고 JSON 포맷 규격을 엄수하여 단 하나의 JSON 객체로만 응답하세요.",
                ),
            ],
            settings=ModelGenerationSettings(
                temperature=0.1,  # P19.1.7 분석 temperature 강제
                max_output_tokens=2048,  # P19.1.7 max output tokens 강제
            ),
        )

        profile_data = ProviderProfileData(
            id=prov.id,
            name=prov.name,
            provider_kind=prov.provider_kind,  # type: ignore[arg-type]
            base_url=prov.base_url,
            secret_ref=prov.secret_ref,
            timeout_seconds=30,  # P19.1.7 분석 timeout 30초 강제
        )

        try:
            adapter = self._providers.get(prov.provider_kind)
            response_text = ""
            stream = adapter.stream_chat(profile_data, request, api_key)
            async with asyncio.timeout(30):
                try:
                    async for chunk in stream:
                        response_text += chunk.delta
                        if len(response_text.encode("utf-8")) > 256 * 1024:
                            raise ValueError("후처리 Provider 출력이 256 KiB 상한을 초과했습니다.")
                        if chunk.finish_reason:
                            break
                finally:
                    close = getattr(stream, "aclose", None)
                    if close is not None:
                        await close()

            if not response_text.strip():
                raise ValueError("LLM response was empty")

            # 6. JSON 추출 및 검증 파싱
            parsed_data = self._parse_json(response_text)
            if not parsed_data:
                raise ValueError("JSON parsing failed")

            # Pydantic 타입 검증 및 변환
            parsed_data["player_commitments"] = validate_player_commitments(
                user_text, parsed_data.get("player_commitments", []),
            )

            raw_updates = parsed_data.get("character_updates", [])
            if not isinstance(raw_updates, list):
                raise ValueError("character_updates는 character_id를 가진 배열이어야 합니다.")
            updates_by_id: dict[str, dict[str, Any]] = {}
            for update in raw_updates:
                if not isinstance(update, dict) or not isinstance(update.get("character_id"), str):
                    raise ValueError("character update에 character_id가 필요합니다.")
                character_id = update["character_id"]
                if character_id not in persona_ids:
                    raise ValueError(f"허용되지 않은 character_id입니다: {character_id}")
                if character_id in updates_by_id:
                    raise ValueError(f"중복 character update입니다: {character_id}")
                updates_by_id[character_id] = update

            scene_patch_data = parsed_data.get("scene_patch")
            facts = parsed_data.get("established_facts", [])
            hooks = parsed_data.get("unresolved_hooks", [])
            if (facts or hooks) and scene_patch_data is None:
                scene_patch_data = {"expected_revision": current_scene.revision}
            if isinstance(scene_patch_data, dict):
                scene_patch_data = dict(scene_patch_data)
                scene_patch_data.setdefault("facts_added", facts)
                scene_patch_data.setdefault("hooks_added", hooks)
                parsed_data["scene_patch"] = scene_patch_data
            validate_scene_mutation_evidence(
                user_text, assistant_text, parsed_data.get("scene_patch"),
                character_names=character_names,
            )

            turn_result = self._map_to_turn_result(
                session_id, user_msg_id, assistant_msg_id, turn_number,
                parsed_data, bool(updates_by_id),
            )

            # 장면 패치 적용 검증
            next_scene = None
            if turn_result.analysis_status == "applied" and turn_result.scene_patch:
                changed_characters = set(turn_result.scene_patch.characters_entered)
                changed_characters.update(turn_result.scene_patch.characters_left)
                if not changed_characters.issubset(set(persona_ids)):
                    raise ValueError("scene patch에 ChatProfile 밖 character_id가 있습니다.")
                # SceneState.apply_patch 수행 시 revision 검증 및 logical check 작동
                next_scene = current_scene.apply_patch(turn_result.scene_patch, turn_number, now_iso)

            # 캐릭터 dynamic state 업데이트 검증 및 맵핑
            updated_states = []
            for state in dynamic_states:
                char_update_data = updates_by_id.get(state.character_id)
                if char_update_data is None:
                    continue
                # 상태 복제
                cloned_state = DynamicCharacterState.model_validate(state.model_dump())
                before_semantic = cloned_state.model_dump(exclude={"version", "turn_count", "updated_at_iso"})

                if char_update_data:
                    # 관계 변경량 적용
                    changes = char_update_data.get("relationship_changes", {})
                    if changes:
                        # 변경량 범위 -10 ~ +10 클램핑
                        clamped_changes = {
                            k: max(-10, min(10, int(v))) for k, v in changes.items() if isinstance(v, (int, float))
                        }
                        self._dse.update_relationship(cloned_state, clamped_changes)

                    # 기억 추가
                    memories = char_update_data.get("memories", [])
                    for mem in memories:
                        if isinstance(mem, dict) and mem.get("content"):
                            self._dse.add_memory(
                                cloned_state,
                                trigger_type=mem.get("trigger", "ai_analysis"),
                                content=mem["content"][:100],
                                emotional_impact=mem.get("impact", "")
                            )

                    # 감정 전이
                    new_emotion = char_update_data.get("emotional_state", "")
                    if new_emotion and isinstance(new_emotion, str):
                        cloned_state.current_emotional_state = new_emotion[:500]

                    # 이벤트 기록
                    event_data = char_update_data.get("event")
                    if event_data and isinstance(event_data, dict) and event_data.get("type"):
                        self._dse.add_event(
                            cloned_state,
                            event_type=event_data["type"][:100],
                            description=event_data.get("description", "")[:1000],
                            impact_summary=event_data.get("impact", "")[:500]
                        )
                self._dse.bound_live_state(cloned_state)
                after_semantic = cloned_state.model_dump(exclude={"version", "turn_count", "updated_at_iso"})
                if after_semantic != before_semantic:
                    self._dse.increment_turn(cloned_state)
                    updated_states.append(cloned_state)

            if next_scene is None and not updated_states and turn_result.analysis_status == "applied":
                turn_data = turn_result.model_dump()
                turn_data.update({
                    "analysis_status": "no_change",
                    "dynamic_state_mode": "unchanged",
                    "scene_patch": None,
                })
                turn_result = TurnResult.model_validate(turn_data)

            return turn_result, next_scene, updated_states

        except Exception as e:
            logger.warning(f"후처리 분석 중 에러 발생, fallback 적용: {e}")
            return self._fallback_result(
                session_id, user_msg_id, assistant_msg_id, user_text, assistant_text,
                current_scene, dynamic_states, turn_number, type(e).__name__
            )

    def _fallback_result(
        self,
        session_id: str,
        user_msg_id: str,
        assistant_msg_id: str,
        user_text: str,
        assistant_text: str,
        current_scene: SceneState,
        dynamic_states: list[DynamicCharacterState],
        turn_number: int,
        error_msg: str
    ) -> Tuple[TurnResult, SceneState | None, list[DynamicCharacterState]]:
        """분석 실패를 state 불변의 durable TurnResult 후보로 정규화한다."""

        turn_result = TurnResult(
            session_id=session_id,
            user_message_id=user_msg_id,
            assistant_message_id=assistant_msg_id,
            turn_number=turn_number,
            summary="[분석 실패] 대화는 보존되었으며 상태는 변경되지 않았습니다.",
            outcome="no_state_change",
            player_commitments=[],
            npc_actions=[],
            established_facts=[],
            unresolved_hooks=[],
            scene_patch=None,
            analysis_status="failed",
            analysis_error=error_msg[:1000],
            dynamic_state_mode="unchanged"
        )
        return turn_result, None, []

    def _build_prompt(
        self,
        scene: SceneState,
        dynamic_states: list[DynamicCharacterState],
        character_name: str,
        history: str
    ) -> str:
        """분석용 시스템 프롬프트 조립. 플레이어 주도권 정책을 강제 지시함."""
        scene_json = scene.model_dump_json(indent=2)
        ds_json = json.dumps([
            state.model_dump(mode="json", exclude={"memories", "events"})
            | {
                "recent_memories": [item.model_dump(mode="json") for item in state.memories[-8:]],
                "recent_events": [item.model_dump(mode="json") for item in state.events[-4:]],
            }
            for state in dynamic_states
        ], ensure_ascii=False, indent=2)

        prompt = f"""당신은 롤플레잉 게임/시나리오 상태 분석 AI 엔진입니다.
주어진 최근 대화 기록과 현재 세계 상태(SceneState), 캐릭터의 동적 상태(DynamicState)를 분석하여 결과 데이터를 규격화된 하나의 JSON 구조로 반환하세요.

# 대상 캐릭터: {character_name}

# 현재 장면 상태 (SceneState):
{scene_json}

# 현재 캐릭터 상태 (DynamicCharacterState):
{ds_json}

# 분석할 대화 기록:
{history}

# [필수 준수 지침 — 플레이어 주도권 정책]
1. `player_commitments`에는 사용자(user) 메시지의 완전한 선언 절을 글자 그대로 인용해야 합니다.
   - “~하려 한다”, “~해볼까”, “아마”, 질문문, 조건문(예: ~하면 ~한다)은 확정 행동이 아니므로 절대 기록하지 마세요.
   - 캐릭터(assistant)의 응답에서 묘사한 사용자의 감정, 생각, 강제 동의, 강제 이동은 확정 행동이 아니므로 제외하세요.
2. NPC의 대사나 주장은 narrator가 사실로 공인하거나 상태 변화(scene_patch)로 확정되기 전에는 `established_facts`에 기록하지 마세요.
3. 미래의 예고나 불확실한 선택지는 `unresolved_hooks`에만 기록하고 scene flag나 fact로 승격하지 마세요.
4. 모든 문자열 원소는 앞뒤 공백을 제거한 1자 이상 500자 이내여야 합니다.

# [장면 패치(scene_patch) 규칙]
- 장면의 주요 정보가 변하지 않는 경우 `scene_patch`는 반드시 null이어야 합니다.
- 만약 장면 정보가 변경된다면 `scene_patch`는 다음 규칙을 준수해야 합니다:
  - `expected_revision`: 현재 SceneState의 revision 값인 `{scene.revision}`을 반드시 지정해야 합니다.
  - `location`, `time_label`, `situation_summary`: 변하지 않는 항목은 null로 두거나 누락시키고, 변한 값만 문자열로 넣으세요.
  - `characters_entered`와 `characters_left`: 교집합이 없어야 합니다. 이미 존재하는 캐릭터를 enter하거나 없는 캐릭터를 left 할 수 없습니다.
  - `events_added`와 `events_resolved`: 교집합이 없어야 합니다.
  - `facts_added`와 `facts_removed`: 확정 사실의 live projection을 추가/제거합니다.
  - `hooks_added`와 `hooks_resolved`: 미해결 훅의 live projection을 추가/해결합니다.
  - `flags_set`과 `flags_removed`: 교집합이 없어야 합니다. 플래그 키는 오직 `^[a-z][a-z0-9_]{0,63}$` 형식만 지원합니다.
  - 모든 실제 변경은 `evidence`에 정확히 한 번 포함합니다. 각 항목은 `operation`, 내부 canonical ID/key 또는 patch 값인 `canonical_target`, target 의미를 자연어로 정규화한 `normalized_claim`, `source_message`(`user`/`assistant`), 지정 message에서 글자 그대로 복사한 `source_span`을 가집니다.
  - location/time/summary/event/fact/hook의 `normalized_claim`은 canonical target과 같고 source span 안에 그대로 있어야 합니다. message의 무관한 문구를 evidence로 사용하지 마세요.
  - flag는 `true`나 내부 key를 자연어에서 찾지 말고, 예를 들어 `flag_set`/`door_locked`와 실제 문장 `문이 잠겼다` span을 연결합니다.

# [캐릭터 상태 변경(character_updates) 규칙]
- `relationship_changes`: trust, familiarity, emotional_reliance 등 관계 변수 8개에 대해 증감량(-10 ~ +10 범위 정수)을 기입하세요. 변화 없으면 0.
- `memories`: 대화 중 중요한 순간이 있었다면 memories 리스트에 trigger 유형("promise_kept", "praise", "shared_experience" 등)과 내용 요약을 작성하세요.
- `emotional_state`: 대화 직후 캐릭터의 현재 감정 요약을 작성하세요.

반드시 아래 JSON 포맷만을 반환하세요. 앞뒤에 마크다운 ```json 코드 블록 형태를 취해도 좋으나, JSON 외에 다른 서술이나 텍스트를 포함해서는 절대 안 됩니다.

```json
{{
  "summary": "이번 턴의 짧은 요약 (1000자 이내)",
  "outcome": "dialogue | action_succeeded | action_partially_succeeded | action_failed | observation | scene_transition | no_state_change 중 하나",
  "player_commitments": ["사용자의 명시적 확정 행동 목록"],
  "npc_actions": ["NPC의 주요 행동 목록"],
  "established_facts": ["새롭게 공인된 세계관 사실 목록"],
  "unresolved_hooks": ["해결되지 않은 의문/복선 목록"],
  "scene_patch": null, // 또는 위의 SceneStatePatch 객체 규격
  "character_updates": [{{
    "character_id": "ai_...",
    "relationship_changes": {{
      "trust": 0,
      "familiarity": 0,
      "emotional_reliance": 0,
      "comfort_with_silence": 0,
      "willingness_to_initiate": 0,
      "fear_of_rejection": 0,
      "boundary_sensitivity": 0,
      "repair_ability": 0
    }},
    "memories": [
      {{
        "trigger": "트리거명",
        "content": "중요 순간 요약",
        "impact": "감정 영향"
      }}
    ],
    "emotional_state": "현재 감정",
    "event": null // 또는 {{ "type": "이벤트유형", "description": "설명", "impact": "영향" }}
  }}]
}}
```"""
        if len(prompt.encode("utf-8")) > _MAX_ANALYSIS_PROMPT_BYTES:
            raise ValueError("후처리 analysis prompt가 UTF-8 256 KiB 상한을 초과했습니다.")
        return prompt

    def _parse_json(self, text: str) -> dict[str, Any] | None:
        """텍스트에서 JSON을 정교하게 추출하여 파싱한다."""
        text = text.strip()
        if "```json" in text:
            start = text.index("```json") + 7
            end = text.index("```", start)
            text = text[start:end].strip()
        elif "```" in text:
            start = text.index("```") + 3
            end = text.index("```", start)
            text = text[start:end].strip()

        try:
            val = json.loads(text)
            if isinstance(val, dict):
                return val
        except json.JSONDecodeError:
            try:
                start_idx = text.find("{")
                end_idx = text.rfind("}")
                if start_idx != -1 and end_idx != -1:
                    val = json.loads(text[start_idx:end_idx+1])
                    if isinstance(val, dict):
                        return val
            except Exception:
                pass
        return None

    def _map_to_turn_result(
        self,
        session_id: str,
        user_msg_id: str,
        assistant_msg_id: str,
        turn_number: int,
        data: dict[str, Any],
        has_character_updates: bool,
    ) -> TurnResult:
        """파싱된 딕셔너리에서 도메인 TurnResult 객체로 검증 및 맵핑한다."""
        scene_patch_data = data.get("scene_patch")
        scene_patch = None
        if scene_patch_data and isinstance(scene_patch_data, dict):
            scene_patch = SceneStatePatch.model_validate(scene_patch_data)

        # analysis_status 매핑
        has_patch = scene_patch is not None
        status: Literal["applied", "no_change", "failed"] = (
            "applied" if has_patch or has_character_updates else "no_change"
        )

        return TurnResult(
            session_id=session_id,
            user_message_id=user_msg_id,
            assistant_message_id=assistant_msg_id,
            turn_number=turn_number,
            summary=data.get("summary", "")[:1000],
            outcome=data.get("outcome", "no_state_change"),
            player_commitments=data.get("player_commitments", []),
            npc_actions=data.get("npc_actions", []),
            established_facts=data.get("established_facts", []),
            unresolved_hooks=data.get("unresolved_hooks", []),
            scene_patch=scene_patch,
            analysis_status=status,
            analysis_error=None,
            dynamic_state_mode="ai" if has_character_updates else "unchanged"
        )
