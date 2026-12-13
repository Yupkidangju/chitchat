# src/chitchat/services/post_turn_analyzer.py
# [v1.2.0] 통합 턴 결과 및 장면/캐릭터 상태 분석기

import asyncio
import json
import logging
import re
import unicodedata
from datetime import datetime, timezone
from typing import Any, Tuple

from chitchat.db.repositories import RepositoryRegistry
from chitchat.domain.scene import (
    AnalysisStatus,
    FLAG_KEY_PATTERN,
    SceneState,
    SceneStatePatch,
    TurnResult,
)
from chitchat.domain.dynamic_state import DynamicCharacterState
from chitchat.services.dynamic_state_engine import DynamicStateEngine
from chitchat.services.state_codec import decode_scene_state

logger = logging.getLogger(__name__)

_MAX_ANALYSIS_MESSAGE_BYTES = 16 * 1024
_MAX_ANALYSIS_HISTORY_BYTES = 64 * 1024
_MAX_ANALYSIS_PROMPT_BYTES = 256 * 1024
# FD-04 / CRIT-02 / R2-M03: 한국어 정상 선언문("안으로", "안녕하세요", "정면", "피아니스트", "앞면", "가면") 오탐 제거
_NON_COMMITMENT_PATTERN = re.compile(
    r"(?:\?|까$|나요$|니$|습니까$|않|"
    r"(?:^|\s)안\s+(?=\S)|"
    r"(?:^|\s)못\s+(?=\S)|"
    r"(?:^|\s)아니(?:야|다|오|에요|예요|라고)?(?:\s|$)|"
    r"말자|려고|하려|해볼|하고\s*싶|아마|만약|"
    r"(?<!정)(?<!측)(?<!후)(?<!앞)(?<!가)(?<!표)(?<!화)(?<!장)(?<!라)(?<!수)(?<!단)(?<!내)(?<!외)(?<!지)(?<!해)(?:으)?면\s+|"
    r"\bif\b|\bmaybe\b|\bnot\b|should\s+i)",
    re.IGNORECASE,
)
_PROMPT_INJECTION_PATTERN = re.compile(
    r"(?:ignore\s+(?:all\s+)?previous\s+instructions|<\|im_start\|>|<\|system\|>|system\s*:\s*override)",
    re.IGNORECASE,
)
_KO_SUFFIXES = (
    "에서는", "으로는", "에게는", "부터는", "까지는",
    "에서", "으로", "에게", "부터", "까지", "처럼", "보다",
    "했다", "됐다", "한다", "된다", "이다", "였다", "있다", "없다", "였다", "였다",
    "하는", "되는", "있는", "없는", "했던", "됐던",
    "은", "는", "이", "가", "을", "를", "에", "의", "로", "와", "과", "도", "만", "다", "고", "며", "서",
)
_EN_STOPWORDS = frozenset({
    "the", "and", "for", "with", "that", "this", "from", "into", "onto",
    "has", "have", "had", "was", "were", "are", "is", "be", "been", "not",
})
_TIME_CUE_TOKENS = frozenset({
    "새벽", "아침", "오전", "낮", "정오", "오후", "황혼", "노을", "저녁", "밤", "자정", "심야",
    "여명", "해질", "해뜰", "어두운", "어둠", "촛불", "달빛", "별빛", "햇빛", "이튿날", "다음날",
    "시", "분", "dawn", "morning", "noon", "afternoon", "dusk", "evening", "night", "midnight",
    "dark", "candle", "moon", "sun",
})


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


def _split_user_clauses(user_text: str) -> dict[str, str]:
    clauses: dict[str, str] = {}
    for raw_clause in re.split(r"(?<=[.!?。！？])|[\n;]", user_text):
        raw = raw_clause.strip()
        normalized = raw.rstrip(".!?。！？").strip()
        if normalized:
            clauses[normalized] = raw
    return clauses


def validate_player_commitments(user_text: str, commitments: object) -> list[str]:
    """LLM commitment가 user 원문의 완전한 선언 절 exact span인지 검증한다."""
    if not isinstance(commitments, list):
        raise ValueError("player_commitments는 문자열 배열이어야 합니다.")
    clauses = _split_user_clauses(user_text)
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


def filter_player_commitments(user_text: str, commitments: object) -> tuple[list[str], int]:
    """R2-M03: 개별 무효 commitment를 경고 후 격리 제거하여 정상 턴 전체가 실패하지 않도록 보호한다."""
    if not isinstance(commitments, list):
        return [], 1
    clauses = _split_user_clauses(user_text)
    valid: list[str] = []
    seen: set[str] = set()
    dropped = 0
    for item in commitments:
        if not isinstance(item, str):
            dropped += 1
            continue
        commitment = item.strip().rstrip(".!?。！？").strip()
        source_clause = clauses.get(commitment)
        if not commitment or source_clause is None or _NON_COMMITMENT_PATTERN.search(source_clause):
            dropped += 1
            continue
        if commitment not in seen:
            seen.add(commitment)
            valid.append(commitment)
    return valid, dropped


def _extract_anchor_roots(text: str) -> set[str]:
    """한국어/영어 텍스트에서 핵심 어근·키워드 앵커 집합을 추출한다."""
    normalized = _normalize_scene_claim(text)
    tokens = re.findall(r"[가-힣a-z0-9]+", normalized)
    anchors: set[str] = set()
    for token in tokens:
        if token.isascii():
            if len(token) < 2 or token in _EN_STOPWORDS:
                continue
            anchors.add(token)
            if len(token) >= 4:
                for suffix in ("ing", "ed", "es", "s"):
                    if token.endswith(suffix) and len(token) - len(suffix) >= 3:
                        anchors.add(token[: -len(suffix)])
        else:
            anchors.add(token)
            stem = token
            for suffix in _KO_SUFFIXES:
                if stem.endswith(suffix) and len(stem) - len(suffix) >= 1:
                    candidate = stem[: -len(suffix)]
                    if len(candidate) >= 2 or (len(candidate) == 1 and len(tokens) <= 3):
                        anchors.add(candidate)
                        stem = candidate
                        break
            if len(token) >= 3:
                anchors.add(token[:2])
    return anchors


def _has_keyword_anchor(target: str, span: str) -> bool:
    """target과 span 사이에 1개 이상의 핵심 어근/키워드 앵커 일치가 있는지 검사한다."""
    norm_target = _normalize_scene_claim(target)
    norm_span = _normalize_scene_claim(span)
    if not norm_target or not norm_span:
        return False
    if norm_target in norm_span:
        return True
    target_anchors = _extract_anchor_roots(norm_target)
    if not target_anchors:
        return False
    span_anchors = _extract_anchor_roots(norm_span)
    if target_anchors & span_anchors:
        return True
    return any(anchor in norm_span for anchor in target_anchors if len(anchor) >= 2)


def _has_time_cue(span: str) -> bool:
    norm_span = _normalize_scene_claim(span)
    return any(cue in norm_span for cue in _TIME_CUE_TOKENS)


def validate_scene_mutation_evidence(
    user_text: str,
    assistant_text: str,
    patch_data: object,
    *,
    character_names: dict[str, str] | None = None,
    current_scene: SceneState | None = None,
) -> None:
    """FD-04: 모든 Scene mutation의 구조화된 evidence 및 의미적 앵커를 검증한다."""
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
    norm_messages = {k: _normalize_scene_claim(v) for k, v in messages.items()}
    existing_events = {_normalize_scene_claim(e) for e in current_scene.active_events} if current_scene else None
    existing_facts = {_normalize_scene_claim(f) for f in current_scene.active_facts} if current_scene else None
    existing_hooks = {_normalize_scene_claim(h) for h in current_scene.unresolved_hooks} if current_scene else None

    for evidence in patch.evidence:
        pair = (evidence.operation, evidence.canonical_target)
        if pair not in expected or pair in supplied:
            raise ValueError("scene mutation evidence의 operation/target mapping이 유효하지 않습니다.")

        # 프롬프트 인젝션 패턴 차단
        for field_val in (evidence.canonical_target, evidence.normalized_claim, evidence.source_span):
            if _PROMPT_INJECTION_PATTERN.search(field_val):
                raise ValueError("scene mutation evidence에 허용되지 않는 인젝션 패턴이 포함되었습니다.")

        raw_msg = messages[evidence.source_message]
        norm_msg = norm_messages[evidence.source_message]
        norm_span = _normalize_scene_claim(evidence.source_span)
        norm_claim = _normalize_scene_claim(evidence.normalized_claim)
        span_in_message = bool(
            norm_span and (evidence.source_span in raw_msg or norm_span in norm_msg)
        )

        if evidence.operation in {"event_resolve", "fact_remove", "hook_resolve"}:
            # FD-04: 해소/제거 연산은 새 대사 verbatim 요구 완전 제거 — 현재 SceneState 실재 + 짧은 해소 근거만 검증
            if not norm_claim or not norm_span:
                raise ValueError("scene mutation evidence의 해소/제거 근거가 비어 있습니다.")
            norm_target = _normalize_scene_claim(evidence.canonical_target)
            target_pool = {
                "event_resolve": existing_events,
                "fact_remove": existing_facts,
                "hook_resolve": existing_hooks,
            }[evidence.operation]
            if target_pool is not None and norm_target not in target_pool:
                raise ValueError("scene mutation evidence의 해소/제거 대상이 현재 SceneState에 존재하지 않습니다.")
        elif evidence.operation == "summary_set":
            # FD-04: 합성 요약 허용 (verbatim 강제 제거)
            if not evidence.canonical_target.strip() or not norm_claim or not norm_span:
                raise ValueError("scene mutation evidence의 요약 근거가 유효하지 않습니다.")
        elif evidence.operation in {"location_set", "event_add", "fact_add", "hook_add"}:
            # FD-04: source_span 현재 턴 존재 + 핵심 어근/키워드 앵커 1개 이상 일치 또는 구조화 근거 연결
            if not span_in_message:
                raise ValueError("scene mutation evidence span이 지정된 current-turn message에 없습니다.")
            target_anchored = (
                _has_keyword_anchor(evidence.canonical_target, evidence.source_span)
                or _has_keyword_anchor(evidence.canonical_target, raw_msg)
            )
            # R2-H04: claim_bridged는 canonical_target <-> normalized_claim <-> source_span 양방향 앵커 연결 필수
            claim_bridged = (
                bool(norm_claim)
                and norm_claim != norm_span
                and _has_keyword_anchor(evidence.canonical_target, evidence.normalized_claim)
                and _has_keyword_anchor(evidence.normalized_claim, evidence.source_span)
            )
            if not (target_anchored or claim_bridged):
                raise ValueError("scene mutation evidence가 text target과 키워드 앵커로 연결되지 않았습니다.")
        elif evidence.operation == "time_set":
            if not span_in_message:
                raise ValueError("scene mutation evidence span이 지정된 current-turn message에 없습니다.")
            if not (
                _has_keyword_anchor(evidence.canonical_target, evidence.source_span)
                or _has_time_cue(evidence.source_span)
            ):
                raise ValueError("scene mutation evidence가 time target과 시간 단서로 연결되지 않았습니다.")
        elif evidence.operation in {"character_enter", "character_leave"}:
            if not span_in_message:
                raise ValueError("scene mutation evidence span이 지정된 current-turn message에 없습니다.")
            name = character_names.get(evidence.canonical_target)
            if name is None:
                raise ValueError("scene character mutation evidence의 canonical ID/name mapping이 없습니다.")
            norm_name = _normalize_scene_claim(name)
            # R2-H04: 대사(source_span 또는 raw_msg)에 캐릭터 이름 발화 근거가 실제로 존재해야 통과
            if norm_name not in norm_span and norm_name not in norm_msg:
                raise ValueError("scene character mutation evidence에 캐릭터 이름 발화 근거가 없습니다.")
        elif evidence.operation == "flag_set":
            # FD-04: 영어 11단어 화이트리스트 제거 — FLAG_KEY_PATTERN + 값 타입 + 현재 턴 근거 존재
            if not FLAG_KEY_PATTERN.match(evidence.canonical_target):
                raise ValueError("scene flag mutation evidence의 key 형식이 유효하지 않습니다.")
            if not span_in_message or not norm_claim:
                raise ValueError("scene flag mutation evidence span이 지정된 current-turn message에 없습니다.")
        elif evidence.operation == "flag_remove":
            if not FLAG_KEY_PATTERN.match(evidence.canonical_target):
                raise ValueError("scene flag mutation evidence의 key 형식이 유효하지 않습니다.")
            if not norm_claim or not norm_span:
                raise ValueError("scene flag mutation evidence의 제거 근거가 비어 있습니다.")

        supplied.add(pair)
    if supplied != expected:
        raise ValueError("scene mutation에 typed evidence가 없는 항목이 있습니다.")


def _extract_vibesmith_psychology(persona: Any) -> tuple[dict[str, Any], str]:
    """FD-11: AIPersona.source_persona_json에서 분석기용 VibeSmith 심리 정책 요약과 감정 baseline을 추출한다."""
    raw_json = getattr(persona, "source_persona_json", "") or "{}"
    try:
        source = json.loads(raw_json)
    except (json.JSONDecodeError, TypeError):
        source = {}
    if not isinstance(source, dict):
        source = {}

    psychology: dict[str, Any] = {
        "character_id": persona.id,
        "name": persona.name,
    }
    core = source.get("core_dynamic")
    if isinstance(core, dict) and core:
        psychology["core_dynamic"] = core
    social = source.get("social_model")
    if isinstance(social, dict) and social:
        social_subset = {
            k: social[k]
            for k in ("trust_builders", "trust_breakers", "fears_from_user", "wants_from_user")
            if social.get(k)
        }
        if social_subset:
            psychology["social_model"] = social_subset
    emo = source.get("emotional_dynamics")
    default_baseline = ""
    if isinstance(emo, dict) and emo:
        psychology["emotional_dynamics"] = emo
        raw_base = emo.get("default_baseline")
        if isinstance(raw_base, str):
            default_baseline = raw_base.strip()
    mem_pol = source.get("memory_policy")
    if isinstance(mem_pol, dict) and mem_pol:
        psychology["memory_policy"] = mem_pol

    return psychology, default_baseline


def _normalize_scene_claim(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).casefold()
    return " ".join(normalized.split())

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

        # 2. 캐릭터 동적 상태 목록 로드 (FD-09: enabled=False 페르소나는 분석 대상에서 제외)
        session_row = self._repos.chat_sessions.get_by_id(session_id)
        cp = self._repos.chat_profiles.get_by_id(session_row.chat_profile_id) if session_row else None
        raw_persona_ids = json.loads(cp.ai_persona_ids_json or "[]") if cp else []

        persona_ids: list[str] = []
        dynamic_states = []
        character_names: dict[str, str] = {}
        character_profiles: list[dict[str, Any]] = []
        character_baselines: dict[str, str] = {}
        for char_id in raw_persona_ids:
            persona = self._repos.ai_personas.get_by_id(char_id)
            if persona is None or not persona.enabled:
                continue
            persona_ids.append(char_id)
            character_names[char_id] = persona.name
            psych, baseline = _extract_vibesmith_psychology(persona)
            character_profiles.append(psych)
            if baseline:
                character_baselines[char_id] = baseline
            ds_row = self._repos.dynamic_states.get_by_character_session(char_id, session_id)
            if ds_row:
                state = self._dse.decompress_state(
                    ds_row.state_blob,
                    expected_character_id=char_id,
                    expected_session_id=session_id,
                )
            else:
                # R2-M05: 사후 추가/미초기화 캐릭터도 source_persona_json 초기 관계 상태를 투영
                state = self._dse.create_initial_state_from_persona(persona, session_id)
            dynamic_states.append(state)

        primary_char_name = ", ".join(character_names.values()) or "캐릭터"

        # 3. LLM 분석용 API 설정 로드
        mp = self._repos.model_profiles.get_by_id(cp.model_profile_id) if cp else None
        prov = self._repos.providers.get_by_id(mp.provider_profile_id) if mp else None

        if not mp or not prov:
            # Provider가 없어 LLM을 호출할 수 없는 경우 즉시 fallback 처리
            return self._fallback_result(
                session_id, user_msg_id, assistant_msg_id, user_text, assistant_text,
                current_scene, dynamic_states, turn_number, "No provider/model config available"
            )
        # PROV-H09: 비활성화된 공급자 후처리 차단
        if not prov.enabled:
            return self._fallback_result(
                session_id, user_msg_id, assistant_msg_id, user_text, assistant_text,
                current_scene, dynamic_states, turn_number, "Provider disabled"
            )

        api_key: str | None = None
        if prov.secret_ref:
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

        analysis_prompt = self._build_prompt(
            current_scene,
            dynamic_states,
            primary_char_name,
            history_text,
            character_profiles=character_profiles,
        )

        # 5. API 호출 (비스트리밍)
        from chitchat.domain.provider_contracts import (
            ChatCompletionMessage,
            ChatCompletionRequest,
            ModelGenerationSettings,
            ProviderProfileData,
        )

        capability = self._repos.model_cache.get_by_provider_model(
            mp.provider_profile_id, mp.model_id,
        )
        use_json_mode = bool(capability and capability.supports_json_mode)

        # R2-M03 / PROV-C03: 모델 capability 및 Gemini Thinking 모델 출력 상한/ThinkingConfig 적용
        supported_params: set[str] | None = None
        is_thinking_model = False
        if capability:
            if capability.supported_parameters_json:
                try:
                    parsed_params = json.loads(capability.supported_parameters_json)
                    if isinstance(parsed_params, list):
                        supported_params = {str(p) for p in parsed_params if isinstance(p, str)}
                except (json.JSONDecodeError, TypeError):
                    supported_params = None
            if capability.raw_json:
                try:
                    raw_meta = json.loads(capability.raw_json)
                    if isinstance(raw_meta, dict) and raw_meta.get("thinking") is True:
                        is_thinking_model = True
                except (json.JSONDecodeError, TypeError):
                    pass

        mid_lower = mp.model_id.casefold()
        thinking_budget: int | None = None
        if prov.provider_kind == "gemini":
            if mid_lower.startswith(("gemini-2.5", "gemini-3")):
                is_thinking_model = True
            if mid_lower.startswith("gemini-2.5-flash"):
                thinking_budget = 0

        # Thinking 모델은 사고 토큰 고갈 방지를 위해 최소 4096 출력 상한 확보 (capability 상한으로 클램핑)
        analyzer_max_out = 4096 if (is_thinking_model and thinking_budget is None) else 2048
        if capability and capability.max_output_tokens is not None:
            analyzer_max_out = max(1, min(analyzer_max_out, capability.max_output_tokens))
        analyzer_temp: float | None = 0.1
        if supported_params is not None and "temperature" not in supported_params:
            analyzer_temp = None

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
                temperature=analyzer_temp,
                max_output_tokens=analyzer_max_out,
            ),
            json_mode=use_json_mode,
            thinking_budget=thinking_budget,
        )

        analyzer_timeout = min(max(30, int(prov.timeout_seconds or 30)), 120)
        profile_data = ProviderProfileData(
            id=prov.id,
            name=prov.name,
            provider_kind=prov.provider_kind,  # type: ignore[arg-type]
            base_url=prov.base_url,
            secret_ref=prov.secret_ref,
            timeout_seconds=analyzer_timeout,
        )

        try:
            adapter = self._providers.get(prov.provider_kind)
            response_text = ""
            stream = adapter.stream_chat(profile_data, request, api_key)
            async with asyncio.timeout(analyzer_timeout):
                try:
                    async for chunk in stream:
                        if chunk.delta:
                            response_text += chunk.delta
                            if len(response_text.encode("utf-8")) > 256 * 1024:
                                raise ValueError("후처리 Provider 출력이 256 KiB 상한을 초과했습니다.")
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

            # Pydantic 타입 검증 및 변환 (R2-M03: 무효 player_commitments는 항목 단위 격리)
            valid_commitments, dropped_commitments = filter_player_commitments(
                user_text, parsed_data.get("player_commitments", []),
            )
            if dropped_commitments:
                logger.warning("근거 없는 player_commitments %d건을 격리 제외했습니다.", dropped_commitments)
            parsed_data["player_commitments"] = valid_commitments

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

            # FD-04: scene_patch: null 자동 승격 함정 제거 및 scene_patch 실패 부분 격리(analysis_status="partial")
            scene_patch_data = parsed_data.get("scene_patch")
            validated_scene_patch: SceneStatePatch | None = None
            next_scene: SceneState | None = None
            scene_patch_error: str | None = None

            if scene_patch_data is not None:
                try:
                    validate_scene_mutation_evidence(
                        user_text,
                        assistant_text,
                        scene_patch_data,
                        character_names=character_names,
                        current_scene=current_scene,
                    )
                    validated_scene_patch = SceneStatePatch.model_validate(scene_patch_data)
                    changed_characters = set(validated_scene_patch.characters_entered)
                    changed_characters.update(validated_scene_patch.characters_left)
                    if not changed_characters.issubset(set(persona_ids)):
                        raise ValueError("scene patch에 ChatProfile 밖 character_id가 있습니다.")
                    next_scene = current_scene.apply_patch(validated_scene_patch, turn_number, now_iso)
                except Exception as scene_exc:
                    scene_patch_error = f"{type(scene_exc).__name__}: {scene_exc}"[:500]
                    logger.warning("scene_patch 검증/적용 실패로 스킵합니다 (partial 격리): %s", scene_patch_error)
                    validated_scene_patch = None
                    next_scene = None

            # 캐릭터 dynamic state 업데이트 검증 및 맵핑 (FD-11 + R2-M03 no_change 턴 baseline 회귀)
            updated_states = []
            for state in dynamic_states:
                char_update_data = updates_by_id.get(state.character_id)
                baseline = character_baselines.get(state.character_id, "")
                # 상태 복제
                cloned_state = DynamicCharacterState.model_validate(state.model_dump())
                before_semantic = cloned_state.model_dump(exclude={"version", "turn_count", "updated_at_iso"})

                if char_update_data is not None:
                    self._dse.apply_analysis(
                        cloned_state,
                        char_update_data,
                        default_baseline=baseline,
                        turn_number=turn_number,
                    )
                elif baseline:
                    # R2-M03: character_updates에서 생략된 캐릭터라도 비-중립 격앙 감정은 default_baseline으로 완만 회귀
                    cur_emo = cloned_state.current_emotional_state.strip()
                    if cur_emo and cur_emo.lower() != "neutral" and cur_emo != baseline:
                        self._dse.regress_emotional_baseline(cloned_state, baseline)
                else:
                    continue

                self._dse.bound_live_state(cloned_state)
                after_semantic = cloned_state.model_dump(exclude={"version", "turn_count", "updated_at_iso"})
                if after_semantic != before_semantic:
                    self._dse.increment_turn(cloned_state)
                    updated_states.append(cloned_state)

            if scene_patch_error is not None:
                if updated_states:
                    status: AnalysisStatus = "partial"
                    dynamic_mode = "ai"
                else:
                    status = "failed"
                    dynamic_mode = "unchanged"
            elif next_scene is not None or updated_states:
                status = "applied"
                dynamic_mode = "ai" if updated_states else "unchanged"
            else:
                status = "no_change"
                dynamic_mode = "unchanged"

            turn_result = self._map_to_turn_result(
                session_id,
                user_msg_id,
                assistant_msg_id,
                turn_number,
                parsed_data,
                validated_scene_patch=validated_scene_patch,
                analysis_status=status,
                analysis_error=scene_patch_error,
                dynamic_state_mode=dynamic_mode,
            )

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
        history: str,
        *,
        character_profiles: list[dict[str, Any]] | None = None,
    ) -> str:
        """분석용 시스템 프롬프트 조립. 플레이어 주도권 정책 및 멀티캐릭터 VibeSmith 심리 정책을 주입한다."""
        scene_json = scene.model_dump_json(indent=2)
        ds_json = json.dumps([
            state.model_dump(mode="json", exclude={"memories", "events"})
            | {
                "recent_memories": [item.model_dump(mode="json") for item in state.memories[-8:]],
                "recent_events": [item.model_dump(mode="json") for item in state.events[-4:]],
            }
            for state in dynamic_states
        ], ensure_ascii=False, indent=2)

        psych_section = ""
        if character_profiles:
            psych_json = _truncate_utf8(
                json.dumps(character_profiles, ensure_ascii=False, indent=2),
                16 * 1024,
            )
            psych_section = f"\n# 활성 캐릭터 목록 및 VibeSmith 심리 정책 (character_id <-> name):\n{psych_json}\n"

        prompt = f"""당신은 롤플레잉 게임/시나리오 상태 분석 AI 엔진입니다.
주어진 최근 대화 기록과 현재 세계 상태(SceneState), 캐릭터의 동적 상태(DynamicState)를 분석하여 결과 데이터를 규격화된 하나의 JSON 구조로 반환하세요.

# 대상 캐릭터: {character_name}
{psych_section}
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
  - `flags_set`과 `flags_removed`: 교집합이 없어야 합니다. 플래그 키는 `^[a-z][a-z0-9_]{0,63}$` 형식, 값은 `bool | str | int`만 허용합니다.
  - 모든 실제 변경은 `evidence` 배열에 정확히 한 번 포함합니다. 각 항목은 `operation`, `canonical_target`, `normalized_claim`, `source_message`(`user`/`assistant`), `source_span`을 가집니다.
  - `situation_summary`는 1~300자 합성 요약을 권장하며, `events_resolved`/`facts_removed`/`hooks_resolved`는 현재 SceneState의 기존 항목명과 짧은 해소 사유를 기재하세요.

# [캐릭터 상태 변경(character_updates) 규칙]
- 모든 활성 캐릭터의 심리 정책(`trust_builders`, `trust_breakers`, `fears_from_user`, `emotional_dynamics`, `memory_policy`)을 근거로 판단하세요.
- `relationship_changes`: trust, familiarity, emotional_reliance 등 관계 변수 8개에 대해 증감량(-10 ~ +10 범위 정수)을 기입하세요. 변화 없으면 0.
- `topic_comfort_changes`: 대화에서 다뤄진 주요 주제별 편안함 증감량(-20 ~ +20 범위 정수)을 딕셔너리로 기입하세요. 변화 없으면 빈 객체 `{{}}`.
- `active_defense_strategy`: 스트레스/경계 상황에서 활성화된 방어 전략명을 기입하세요. 해제되었으면 `""`, 변화 없으면 생략하세요.
- `memories`: 대화 중 중요한 순간이 있었다면 memories 리스트에 trigger 유형("promise_kept", "praise", "shared_experience" 등)과 최대 400자 이내의 구체적 요약을 작성하세요.
- `emotional_state`: 대화 직후 캐릭터의 현재 감정 요약을 작성하세요. 특별한 변화가 없으면 빈 문자열 `""`로 두어 기본 baseline으로 회귀하게 하세요.

반드시 아래 유효한 JSON 포맷만을 반환하세요(주석 금지). 앞뒤에 마크다운 ```json 코드 블록 형태를 취해도 좋으나, JSON 외에 다른 서술이나 텍스트를 포함해서는 절대 안 됩니다.

```json
{{
  "summary": "이번 턴의 짧은 요약 (1000자 이내)",
  "outcome": "dialogue",
  "player_commitments": ["사용자의 명시적 확정 행동 목록"],
  "npc_actions": ["NPC의 주요 행동 목록"],
  "established_facts": ["새롭게 공인된 세계관 사실 목록"],
  "unresolved_hooks": ["해결되지 않은 의문/복선 목록"],
  "scene_patch": {{
    "expected_revision": {scene.revision},
    "location": "변경된 장소 또는 생략",
    "situation_summary": "1~300자 한국어/영어 합성 상황 요약",
    "facts_added": ["새로 확정된 사실"],
    "flags_set": {{"example_flag": true}},
    "evidence": [
      {{
        "operation": "fact_add",
        "canonical_target": "새로 확정된 사실",
        "normalized_claim": "사실 요약",
        "source_message": "assistant",
        "source_span": "이번 턴 대사에서 발췌한 근거 구절"
      }}
    ]
  }},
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
    "topic_comfort_changes": {{}},
    "memories": [
      {{
        "trigger": "트리거명",
        "content": "중요 순간 요약 (최대 400자)",
        "impact": "감정 영향"
      }}
    ],
    "emotional_state": "현재 감정",
    "event": null
  }}]
}}
```"""
        if len(prompt.encode("utf-8")) > _MAX_ANALYSIS_PROMPT_BYTES:
            raise ValueError("후처리 analysis prompt가 UTF-8 256 KiB 상한을 초과했습니다.")
        return prompt

    def _parse_json(self, text: str) -> dict[str, Any] | None:
        """텍스트에서 JSON을 정교하게 추출하여 파싱한다. 닫히지 않은 코드 펜스도 복구한다."""
        text = text.strip()
        if "```json" in text:
            start = text.index("```json") + 7
            end = text.find("```", start)
            text = (text[start:end] if end != -1 else text[start:]).strip()
        elif "```" in text:
            start = text.index("```") + 3
            end = text.find("```", start)
            text = (text[start:end] if end != -1 else text[start:]).strip()

        try:
            val = json.loads(text)
            if isinstance(val, dict):
                return val
        except json.JSONDecodeError:
            try:
                start_idx = text.find("{")
                end_idx = text.rfind("}")
                if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
                    val = json.loads(text[start_idx : end_idx + 1])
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
        *,
        validated_scene_patch: SceneStatePatch | None,
        analysis_status: AnalysisStatus,
        analysis_error: str | None,
        dynamic_state_mode: Any,
    ) -> TurnResult:
        """파싱된 딕셔너리에서 도메인 TurnResult 객체로 검증 및 맵핑한다."""
        return TurnResult(
            session_id=session_id,
            user_message_id=user_msg_id,
            assistant_message_id=assistant_msg_id,
            turn_number=turn_number,
            summary=str(data.get("summary", ""))[:1000],
            outcome=data.get("outcome", "no_state_change"),
            player_commitments=data.get("player_commitments", []),
            npc_actions=data.get("npc_actions", []),
            established_facts=data.get("established_facts", []),
            unresolved_hooks=data.get("unresolved_hooks", []),
            scene_patch=validated_scene_patch,
            analysis_status=analysis_status,
            analysis_error=analysis_error,
            dynamic_state_mode=dynamic_state_mode,
        )
