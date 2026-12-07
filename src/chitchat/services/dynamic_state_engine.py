# src/chitchat/services/dynamic_state_engine.py
# [v1.0.0] 동적 상태 갱신 엔진
#
# 매 AI 응답 후 실행되어 캐릭터의 동적 상태를 갱신한다.
# AI에게 현재 대화 + 기존 상태를 제공하고, 상태 변경 판단을 요청한다.
# 변경된 상태는 ZSTD 압축 후 SQLite에 저장된다.
#
# 동적 갱신 대상:
# - 관계 상태 변수 (trust, familiarity, emotional_reliance 등 9개)
# - 기억 형성 (MemoryEntry)
# - 감정 상태 갱신
# - 내러티브 이벤트 기록

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Any

import zstandard as zstd

from chitchat.domain.dynamic_state import (
    DynamicCharacterState,
    MemoryEntry,
    NarrativeEvent,
)
from chitchat.domain.ids import new_id
from chitchat.domain.vibesmith_persona import RelationshipState

logger = logging.getLogger(__name__)

_MAX_COMPRESSED_STATE_BYTES = 1 * 1024 * 1024
_MAX_DECOMPRESSED_STATE_BYTES = 4 * 1024 * 1024
_MAX_LIVE_MEMORIES = 32
_MAX_LIVE_EVENTS = 16
# FD-11: 기억 본문 최대 길이(400자), 주제별 편안함 최대 항목(32), 고구간 체감 임계치(80)
_MAX_MEMORY_CONTENT_CHARS = 400
_MAX_TOPIC_COMFORT_KEYS = 32
_DIMINISHING_THRESHOLD = 80
_IMPACT_NUMBER_PATTERN = re.compile(r"[+-]?\d+")
_MEMORY_TOKEN_PATTERN = re.compile(r"[가-힣a-zA-Z0-9]{2,}")
_KO_PARTICLES = (
    "에서는", "으로는", "에게는", "부터는", "까지는",
    "에서", "으로", "에게", "부터", "까지", "처럼", "보다",
    "은", "는", "이", "가", "을", "를", "에", "의", "로", "와", "과", "도", "만",
)


def _normalize_memory_text(text: str) -> str:
    return " ".join(text.strip().casefold().split())


def _extract_memory_tokens(text: str) -> set[str]:
    tokens: set[str] = set()
    for raw in _MEMORY_TOKEN_PATTERN.findall(text.casefold()):
        tokens.add(raw)
        if not raw.isascii():
            for suffix in _KO_PARTICLES:
                if raw.endswith(suffix) and len(raw) - len(suffix) >= 2:
                    tokens.add(raw[: -len(suffix)])
                    break
    return tokens


def _parse_impact_score(impact: str) -> float:
    if not impact:
        return 0.0
    total = sum(abs(int(m)) for m in _IMPACT_NUMBER_PATTERN.findall(impact))
    return float(min(total, 30))


class StateBlobError(ValueError):
    """압축 state blob이 손상되었거나 bounded decode 정책을 위반했다."""

# ZSTD 압축 레벨 (1~22, 기본 3 — 속도와 압축률 균형)
_ZSTD_COMPRESSION_LEVEL = 3

# 기억 저장 트리거 키워드 (AI 분석 전 사전 필터링용)
_MEMORY_TRIGGER_TYPES = [
    "promise_kept",       # 약속 이행
    "promise_broken",     # 약속 불이행
    "praise",             # 칭찬
    "boundary_respect",   # 경계 존중
    "boundary_violation", # 경계 침범
    "vulnerability",      # 취약한 면 드러냄
    "initiation",         # 먼저 다가감
    "conflict_repair",    # 갈등 회복
    "shared_experience",  # 공동 경험
]


class DynamicStateEngine:
    """캐릭터 동적 상태 갱신 엔진.

    매 AI 응답 후 호출되어 대화 분석 → 상태 갱신 → 기억 형성 → 영속화를 수행한다.
    """

    def __init__(self) -> None:
        self._compressor = zstd.ZstdCompressor(level=_ZSTD_COMPRESSION_LEVEL)
        self._decompressor = zstd.ZstdDecompressor()

    def create_initial_state(
        self,
        character_id: str,
        session_id: str,
        initial_relationship: RelationshipState | None = None,
    ) -> DynamicCharacterState:
        """새 세션의 초기 동적 상태를 생성한다.

        PersonaCard의 기본 RelationshipState를 복사하여 초기화한다.
        """
        now = datetime.now(timezone.utc).isoformat()
        return DynamicCharacterState(
            character_id=character_id,
            session_id=session_id,
            relationship_state=initial_relationship or RelationshipState(),
            memories=[],
            current_emotional_state="neutral",
            active_defense_strategy="",
            events=[],
            version=1,
            turn_count=0,
            updated_at_iso=now,
        )

    def create_initial_state_from_persona(
        self,
        persona: Any,
        session_id: str,
    ) -> DynamicCharacterState:
        """R2-M05: AIPersona.source_persona_json에서 초기 RelationshipState를 투영해 초기 상태를 생성한다."""
        initial_relationship = RelationshipState()
        raw_json = getattr(persona, "source_persona_json", "") or "{}"
        try:
            source = json.loads(raw_json)
            if isinstance(source, dict):
                social = source.get("social_model")
                raw_rel = social.get("relationship_state") if isinstance(social, dict) else None
                if isinstance(raw_rel, dict):
                    initial_relationship = RelationshipState.model_validate(raw_rel)
        except (json.JSONDecodeError, TypeError, ValueError) as exc:
            raise ValueError(f"AIPersona source 관계 상태가 유효하지 않습니다: {persona.id}") from exc
        return self.create_initial_state(persona.id, session_id, initial_relationship)

    def add_memory(
        self,
        state: DynamicCharacterState,
        trigger_type: str,
        content: str,
        emotional_impact: str = "",
        *,
        turn_number: int | None = None,
    ) -> MemoryEntry:
        """동적 상태에 새 기억을 추가한다.

        FD-11: 최대 400자 보존, 정규화 기반 중복 방지, 명시적 turn_number(off-by-one 제거) 지원.
        """
        cleaned = content.strip()[:_MAX_MEMORY_CONTENT_CHARS]
        norm_new = _normalize_memory_text(cleaned)
        for existing in state.memories:
            if _normalize_memory_text(existing.content) == norm_new:
                return existing

        effective_turn = turn_number if turn_number is not None else state.turn_count
        now = datetime.now(timezone.utc).isoformat()
        memory = MemoryEntry(
            id=new_id("mem_"),
            trigger_type=trigger_type,
            content=cleaned,
            emotional_impact=emotional_impact,
            turn_number=effective_turn,
            created_at_iso=now,
        )
        state.memories.append(memory)
        logger.info(
            "기억 형성: 캐릭터=%s, 트리거=%s, 턴=%d",
            state.character_id, trigger_type, effective_turn,
        )
        return memory

    def add_event(
        self,
        state: DynamicCharacterState,
        event_type: str,
        description: str,
        impact_summary: str = "",
        *,
        turn_number: int | None = None,
    ) -> NarrativeEvent:
        """동적 상태에 내러티브 이벤트를 추가한다."""
        effective_turn = turn_number if turn_number is not None else state.turn_count
        now = datetime.now(timezone.utc).isoformat()
        event = NarrativeEvent(
            id=new_id("evt_"),
            event_type=event_type,
            description=description,
            impact_summary=impact_summary,
            turn_number=effective_turn,
            created_at_iso=now,
        )
        state.events.append(event)
        logger.info(
            "이벤트 기록: 캐릭터=%s, 유형=%s",
            state.character_id, event_type,
        )
        return event

    def update_relationship(
        self,
        state: DynamicCharacterState,
        changes: dict[str, int],
    ) -> None:
        """관계 상태 변수를 갱신한다.

        FD-11: 80 이상 고구간에서 양수 상승은 50% 체감(diminishing returns)을 적용하고,
        음수 하락은 전액 반영한다.
        """
        rs = state.relationship_state
        for key, delta in changes.items():
            if key == "topic_comfort" or isinstance(delta, bool):
                continue  # 딕셔너리 타입·불리언 제외
            if hasattr(rs, key):
                current = getattr(rs, key)
                if isinstance(current, int) and delta != 0:
                    if delta > 0 and current >= _DIMINISHING_THRESHOLD:
                        effective_delta = max(1, delta // 2)
                    else:
                        effective_delta = delta
                    new_val = max(0, min(100, current + effective_delta))
                    setattr(rs, key, new_val)
                    logger.debug("관계 변수 갱신: %s %d → %d", key, current, new_val)

    def update_topic_comfort(
        self,
        state: DynamicCharacterState,
        topic_changes: dict[str, int],
    ) -> None:
        """FD-11: 주제별 편안함(topic_comfort)을 -20..+20 클램핑 및 0..100 범위로 갱신한다."""
        tc = state.relationship_state.topic_comfort
        for raw_topic, raw_delta in topic_changes.items():
            if isinstance(raw_delta, bool) or not isinstance(raw_delta, (int, float)):
                continue
            topic = str(raw_topic).strip()[:80]
            if not topic:
                continue
            clamped_delta = max(-20, min(20, int(raw_delta)))
            if clamped_delta == 0:
                continue
            base_val = tc.get(topic, 50)
            tc[topic] = max(0, min(100, base_val + clamped_delta))
        while len(tc) > _MAX_TOPIC_COMFORT_KEYS:
            oldest_key = next(iter(tc))
            del tc[oldest_key]

    def regress_emotional_baseline(
        self,
        state: DynamicCharacterState,
        default_baseline: str,
    ) -> bool:
        """FD-11: 명시적 감정 변화가 없는 턴에 감정을 default_baseline 방향으로 완만히 회귀시킨다."""
        baseline = default_baseline.strip()[:500]
        if not baseline:
            return False
        current = state.current_emotional_state.strip()
        if current == baseline:
            return False
        if not current or current.lower() == "neutral" or baseline in current:
            state.current_emotional_state = baseline
        else:
            state.current_emotional_state = f"{current} (→ {baseline}으로 진정)"[:500]
        return True

    def score_and_select_memories(
        self,
        memories: list[MemoryEntry],
        query_text: str,
        *,
        current_turn: int = 0,
        limit: int = 6,
    ) -> list[MemoryEntry]:
        """FD-11: 키워드 연관도·감정 강도·최신성을 합산해 상위 N개(기본 6개) 기억을 선별한다."""
        if not memories:
            return []
        # id 기준 중복 제거
        deduped: dict[str, MemoryEntry] = {}
        for mem in memories:
            deduped[mem.id] = mem
        pool = list(deduped.values())

        query_tokens = _extract_memory_tokens(query_text)
        scored: list[tuple[float, int, str, MemoryEntry]] = []
        for mem in pool:
            mem_norm = _normalize_memory_text(mem.content)
            mem_tokens = _extract_memory_tokens(mem.content)
            overlap = len(query_tokens & mem_tokens)
            # 조사 결합·복합어 부분 일치 보조 가점
            for qt in query_tokens:
                if qt not in mem_tokens and len(qt) >= 2 and qt in mem_norm:
                    overlap += 1
            keyword_score = overlap * 10.0
            impact_score = _parse_impact_score(mem.emotional_impact) * 0.5
            if current_turn > 0:
                recency_score = max(0.0, 5.0 - max(0, current_turn - mem.turn_number) * 0.12)
            else:
                recency_score = min(5.0, mem.turn_number * 0.05)
            total_score = keyword_score + impact_score + recency_score
            scored.append((total_score, mem.turn_number, mem.id, mem))

        scored.sort(key=lambda item: (-item[0], -item[1], item[2]))
        selected = [item[3] for item in scored[: max(1, limit)]]
        selected.sort(key=lambda m: (m.turn_number, m.created_at_iso))
        return selected

    def increment_turn(self, state: DynamicCharacterState) -> None:
        """턴 카운트를 증가시키고 갱신 시각을 기록한다."""
        state.turn_count += 1
        state.updated_at_iso = datetime.now(timezone.utc).isoformat()
        state.version += 1

    # --- ZSTD 직렬화 ---

    def compress_state(self, state: DynamicCharacterState) -> bytes:
        """동적 상태를 ZSTD 압축 JSON blob으로 직렬화한다."""
        self.bound_live_state(state)
        json_bytes = state.model_dump_json().encode("utf-8")
        if len(json_bytes) > _MAX_DECOMPRESSED_STATE_BYTES:
            raise StateBlobError("동적 상태 해제 크기가 상한을 초과합니다.")
        compressed = self._compressor.compress(json_bytes)
        if len(compressed) > _MAX_COMPRESSED_STATE_BYTES:
            raise StateBlobError("동적 상태 압축 크기가 상한을 초과합니다.")
        ratio = len(json_bytes) / max(len(compressed), 1)
        logger.debug(
            "상태 압축: %d bytes → %d bytes (%.1fx)",
            len(json_bytes), len(compressed), ratio,
        )
        return compressed

    def decompress_state(
        self,
        blob: bytes,
        *,
        expected_character_id: str | None = None,
        expected_session_id: str | None = None,
    ) -> DynamicCharacterState:
        """ZSTD 압축 JSON blob에서 동적 상태를 복원한다."""
        if len(blob) > _MAX_COMPRESSED_STATE_BYTES:
            raise StateBlobError("동적 상태 압축 크기가 상한을 초과합니다.")
        try:
            # FD-09/FD-11: 정확한 4 MiB 경계(>) 일치 — 4 MiB 미만과 정확히 4 MiB는 허용, 초과만 거부
            json_bytes = self._decompressor.decompress(
                blob, max_output_size=_MAX_DECOMPRESSED_STATE_BYTES + 1,
            )
            if len(json_bytes) > _MAX_DECOMPRESSED_STATE_BYTES:
                raise StateBlobError("동적 상태 해제 크기가 상한을 초과합니다.")
            data = json.loads(json_bytes.decode("utf-8"))
            state = DynamicCharacterState.model_validate(data)
            if expected_character_id is not None and state.character_id != expected_character_id:
                raise StateBlobError("DynamicState blob의 character identity가 row와 일치하지 않습니다.")
            if expected_session_id is not None and state.session_id != expected_session_id:
                raise StateBlobError("DynamicState blob의 session identity가 row와 일치하지 않습니다.")
        except StateBlobError:
            raise
        except Exception as exc:
            raise StateBlobError("동적 상태 blob이 손상되었거나 지원하지 않는 schema입니다.") from exc
        self.bound_live_state(state)
        return state

    def bound_live_state(self, state: DynamicCharacterState) -> None:
        """live prompt와 write cost가 턴 수에 따라 증가하지 않도록 상한을 적용한다."""
        state.memories = state.memories[-_MAX_LIVE_MEMORIES:]
        state.events = state.events[-_MAX_LIVE_EVENTS:]

    def build_dynamic_prompt_block(
        self,
        state: DynamicCharacterState,
        character_name: str,
        *,
        retrieved_memories: list[MemoryEntry] | None = None,
    ) -> str:
        """프롬프트 조립용 동적 상태 블록을 생성한다.

        FD-11: retrieved_memories가 제공되면 연관 검색 선별 기억을 주입하고, 미제공 시 최근 5개를 사용한다.
        """
        rs = state.relationship_state
        lines = [
            f"[{character_name} — 현재 동적 상태]",
            f"신뢰: {rs.trust}/100",
            f"친밀도: {rs.familiarity}/100",
            f"감정 의존도: {rs.emotional_reliance}/100",
            f"침묵 편안함: {rs.comfort_with_silence}/100",
            f"먼저 다가가려는 의지: {rs.willingness_to_initiate}/100",
            f"거절 공포: {rs.fear_of_rejection}/100",
            f"경계 민감도: {rs.boundary_sensitivity}/100",
            f"갈등 회복력: {rs.repair_ability}/100",
        ]

        # 주제별 편안함
        if rs.topic_comfort:
            tc_str = ", ".join(f"{k}: {v}/100" for k, v in rs.topic_comfort.items())
            lines.append(f"주제별 편안함: {tc_str}")

        # 현재 감정
        lines.append(f"현재 감정: {state.current_emotional_state}")
        if state.active_defense_strategy:
            lines.append(f"활성 방어전략: {state.active_defense_strategy}")

        # 기억 (연관 검색 결과 우선, 없으면 최근 5개)
        display_memories = (
            retrieved_memories
            if retrieved_memories is not None
            else (state.memories[-5:] if state.memories else [])
        )
        if display_memories:
            lines.append("주요 기억:")
            for mem in display_memories:
                lines.append(f"  - [{mem.trigger_type}] {mem.content}")

        # 최근 이벤트 (최대 3개)
        recent_events = state.events[-3:] if state.events else []
        if recent_events:
            lines.append("최근 이벤트:")
            for evt in recent_events:
                lines.append(f"  - [{evt.event_type}] {evt.description}")

        return "\n".join(lines)

    # --- AI 기반 동적 상태 분석 ---

    def build_analysis_prompt(
        self,
        state: DynamicCharacterState,
        character_name: str,
        recent_messages: list[tuple[str, str]],
    ) -> str:
        """AI에게 대화 분석을 요청하는 시스템 프롬프트를 생성한다.

        [v1.0.0] AI가 현재 대화 맥락과 캐릭터 상태를 기반으로
        관계 변수 변경, 기억 형성, 감정 전이를 판단한다.

        Args:
            state: 현재 동적 상태.
            character_name: 캐릭터 이름.
            recent_messages: 최근 대화 [(role, content), ...] (최대 10턴).

        Returns:
            AI에게 전달할 분석 프롬프트 텍스트.
        """
        rs = state.relationship_state

        # 최근 대화 포맷팅
        conversation = "\n".join(
            f"[{role}]: {content[:300]}"
            for role, content in recent_messages[-10:]
        )

        return f"""당신은 캐릭터 상태 분석 AI입니다. 아래 대화와 현재 관계 상태를 분석하여 변경 사항을 JSON으로 출력하세요.

# 캐릭터: {character_name}
# 턴: {state.turn_count}

# 현재 관계 상태 (0~100):
- trust: {rs.trust}
- familiarity: {rs.familiarity}
- emotional_reliance: {rs.emotional_reliance}
- comfort_with_silence: {rs.comfort_with_silence}
- willingness_to_initiate: {rs.willingness_to_initiate}
- fear_of_rejection: {rs.fear_of_rejection}
- boundary_sensitivity: {rs.boundary_sensitivity}
- repair_ability: {rs.repair_ability}

# 현재 감정: {state.current_emotional_state}

# 최근 대화:
{conversation}

# 분석 지침:
1. 대화에서 관계에 영향을 주는 상호작용을 식별하세요.
2. 각 관계 변수의 변경량을 -10~+10 범위로 판단하세요. 변화가 없으면 0.
3. 기억으로 남길 만한 중요한 순간이 있으면 memories에 추가하세요.
4. 대화 후 캐릭터의 감정 상태를 한 단어로 표현하세요.
5. 반드시 아래 JSON 형식만 출력하세요. 다른 텍스트는 포함하지 마세요.

```json
{{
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
      "trigger": "트리거유형",
      "content": "기억 요약 (50자 이내)",
      "impact": "영향 요약"
    }}
  ],
  "emotional_state": "neutral",
  "event": null
}}
```"""

    def parse_analysis_response(self, response_text: str) -> dict[str, Any] | None:
        """AI 분석 응답에서 JSON을 파싱한다.

        [v1.0.0] 응답에서 JSON 블록을 추출하고 유효성을 검증한다.
        파싱 실패 시 None을 반환하여 키워드 폴백으로 전환한다.
        """
        text = response_text.strip()

        # JSON 코드 블록 추출
        if "```json" in text:
            start = text.index("```json") + 7
            end = text.index("```", start)
            text = text[start:end].strip()
        elif "```" in text:
            start = text.index("```") + 3
            end = text.index("```", start)
            text = text[start:end].strip()

        try:
            data: dict[str, Any] = json.loads(text)
        except json.JSONDecodeError:
            logger.warning("AI 분석 응답 JSON 파싱 실패")
            return None

        # 필수 필드 검증
        if "relationship_changes" not in data:
            logger.warning("AI 분석 응답에 relationship_changes 없음")
            return None

        # 변경량 범위 클램핑 (-10~+10)
        changes = data.get("relationship_changes", {})
        for key in changes:
            if isinstance(changes[key], int | float):
                changes[key] = max(-10, min(10, int(changes[key])))

        return data

    def apply_analysis(
        self,
        state: DynamicCharacterState,
        analysis: dict[str, Any],
        *,
        default_baseline: str = "",
        turn_number: int | None = None,
    ) -> None:
        """파싱된 AI 분석 결과를 동적 상태에 적용한다.

        FD-11: 관계 변수(80+ 체감), topic_comfort_changes, active_defense_strategy,
        중복 제거/400자 기억, 감정 전이·baseline 회귀, 이벤트를 일괄 적용한다.
        """
        # 관계 변수 갱신 (-10..+10 클램핑)
        raw_changes = analysis.get("relationship_changes", {})
        if isinstance(raw_changes, dict):
            clamped_changes = {
                k: max(-10, min(10, int(v)))
                for k, v in raw_changes.items()
                if isinstance(v, (int, float)) and not isinstance(v, bool)
            }
            if any(v != 0 for v in clamped_changes.values()):
                self.update_relationship(state, clamped_changes)

        # 주제별 편안함 갱신
        topic_changes = analysis.get("topic_comfort_changes")
        if isinstance(topic_changes, dict) and topic_changes:
            self.update_topic_comfort(state, topic_changes)

        # 활성 방어 전략 갱신 (키가 명시된 경우에만 변경, null/빈 문자열이면 해제)
        if "active_defense_strategy" in analysis:
            raw_def = analysis.get("active_defense_strategy")
            if raw_def is None:
                state.active_defense_strategy = ""
            elif isinstance(raw_def, str):
                state.active_defense_strategy = raw_def.strip()[:500]

        # 기억 형성 (400자 상한, 중복 제거, turn_number 반영)
        memories = analysis.get("memories", [])
        added_count = 0
        if isinstance(memories, list):
            for mem in memories:
                if isinstance(mem, dict) and isinstance(mem.get("content"), str) and mem["content"].strip():
                    before_len = len(state.memories)
                    self.add_memory(
                        state,
                        trigger_type=str(mem.get("trigger") or "ai_analysis")[:100],
                        content=mem["content"][:_MAX_MEMORY_CONTENT_CHARS],
                        emotional_impact=str(mem.get("impact") or "")[:200],
                        turn_number=turn_number,
                    )
                    if len(state.memories) > before_len:
                        added_count += 1

        # 감정 상태 전이 또는 default_baseline 방향 회귀
        new_emotion = analysis.get("emotional_state", "")
        if isinstance(new_emotion, str) and new_emotion.strip():
            state.current_emotional_state = new_emotion.strip()[:500]
        elif default_baseline:
            self.regress_emotional_baseline(state, default_baseline)

        # 이벤트 기록
        event_data = analysis.get("event")
        if event_data and isinstance(event_data, dict) and event_data.get("type"):
            self.add_event(
                state,
                event_type=str(event_data["type"])[:100],
                description=str(event_data.get("description") or "")[:1000],
                impact_summary=str(event_data.get("impact") or "")[:500],
                turn_number=turn_number,
            )

        logger.info(
            "AI 분석 적용 완료: 관계변수=%d개 변경, 기억=%d개 형성, 감정=%s",
            sum(1 for v in (raw_changes.values() if isinstance(raw_changes, dict) else []) if isinstance(v, (int, float)) and v != 0),
            added_count,
            (new_emotion.strip() if isinstance(new_emotion, str) and new_emotion.strip() else "(회귀/유지)"),
        )
