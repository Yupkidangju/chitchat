# src/chitchat/domain/scene.py
# [v1.2.0] 장면 상태 및 턴 결과 Pydantic 모델 정의

import re
import unicodedata
from typing import Literal, Any
from pydantic import BaseModel, ConfigDict, Field, model_validator

PrimitiveFlag = str | int | bool
FLAG_KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
MAX_SCENE_EVIDENCE_ITEMS = 227
MAX_SCENE_LIST_ITEMS = 32
MAX_SCENE_FLAGS = 64


def _normalize_item_key(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())

def _validate_string_list(lst: list[str], field_name: str) -> list[str]:
    """문자열 리스트의 개별 원소 길이(1..500자, strip 적용)와 중복을 검증한다."""
    seen = set()
    cleaned = []
    for item in lst:
        val = item.strip()
        if not (1 <= len(val) <= 500):
            raise ValueError(f"{field_name}의 원소 길이는 공백 제거 후 1자 이상 500자 이하여야 합니다: '{val}'")
        if val in seen:
            raise ValueError(f"{field_name}에 중복된 원소가 존재합니다: '{val}'")
        seen.add(val)
        cleaned.append(val)
    return cleaned

def _validate_flags(flags: dict[str, Any], field_name: str) -> dict[str, PrimitiveFlag]:
    """플래그 키 포맷 및 값 타입을 검증한다."""
    if len(flags) > 64:
        raise ValueError(f"{field_name}은 최대 64개의 키만 허용합니다.")

    validated = {}
    for key, value in flags.items():
        if not FLAG_KEY_PATTERN.match(key):
            raise ValueError(f"{field_name}의 키 형식이 올바르지 않습니다: '{key}' (정규식: ^[a-z][a-z0-9_]{0,63}$)")

        # float, list, dict, None 등은 허용하지 않고 오직 str, int, bool만 허용
        # float는 int와 구별되어야 하므로 strict type check
        if isinstance(value, float) or isinstance(value, (list, dict)) or value is None:
            raise ValueError(f"{field_name}의 값은 float, list, dict, null을 허용하지 않습니다: '{value}'")

        if isinstance(value, str):
            if len(value) > 500:
                raise ValueError(f"{field_name}의 문자열 플래그 값은 최대 500자입니다: '{value}'")
        elif not isinstance(value, (int, bool)):
            raise ValueError(f"{field_name}의 값 타입이 유효하지 않습니다 (str, int, bool만 허용).")

        validated[key] = value
    return validated


class SceneState(BaseModel):
    """현재 세션의 장면 상태를 나타내는 도메인 객체."""
    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(min_length=1, max_length=80)
    location: str = Field(default="", max_length=200)
    time_label: str = Field(default="", max_length=100)
    present_character_ids: list[str] = Field(default_factory=list, max_length=32)
    situation_summary: str = Field(default="", max_length=2000)
    active_events: list[str] = Field(default_factory=list, max_length=32)
    active_facts: list[str] = Field(default_factory=list, max_length=32)
    unresolved_hooks: list[str] = Field(default_factory=list, max_length=32)
    scene_flags: dict[str, PrimitiveFlag] = Field(default_factory=dict)
    # FD-11: 64메시지 초과 장기 세션의 롤링 누적 요약 (최대 1200자)
    rolling_digest: str = Field(default="", max_length=1200)
    revision: int = Field(default=1, ge=1)
    updated_turn: int = Field(default=0, ge=0)
    updated_at_iso: str = ""

    @model_validator(mode="after")
    def validate_scene_state(self) -> "SceneState":
        self.present_character_ids = _validate_string_list(self.present_character_ids, "present_character_ids")
        self.active_events = _validate_string_list(self.active_events, "active_events")
        self.active_facts = _validate_string_list(self.active_facts, "active_facts")
        self.unresolved_hooks = _validate_string_list(self.unresolved_hooks, "unresolved_hooks")
        self.scene_flags = _validate_flags(self.scene_flags, "scene_flags")
        return self

    def apply_patch(self, patch: "SceneStatePatch", turn_number: int, now_iso: str) -> "SceneState":
        """장면 상태 패치를 적용하여 새로운 SceneState 인스턴스를 반환한다.

        변경이 없을 경우 ValueError를 발생시킨다. (TR-SC06 거부 조건 준수)
        """
        # 1. revision 검증
        if patch.expected_revision != self.revision:
            raise ValueError(f"revision 불일치: expected={patch.expected_revision}, current={self.revision}")

        # 복사본 생성
        next_location = self.location if patch.location is None else patch.location
        next_time = self.time_label if patch.time_label is None else patch.time_label
        next_summary = self.situation_summary if patch.situation_summary is None else patch.situation_summary

        # 4. characters_left 제거 후 characters_entered 추가 (FD-04: 삽입 순서 보존)
        next_chars = list(self.present_character_ids)
        for c in patch.characters_left:
            if c not in next_chars:
                raise ValueError(f"현재 장면에 없는 character를 퇴장 처리하려 했습니다: '{c}'")
            next_chars.remove(c)
        for c in patch.characters_entered:
            if c in next_chars:
                raise ValueError(f"이미 존재하는 character를 재입장 처리하려 했습니다: '{c}'")
            next_chars.append(c)

        # 5. events_resolved 제거 후 events_added 추가 (FD-04: 삽입 순서 보존 + 32개 FIFO 퇴거)
        next_events = list(self.active_events)
        for e in patch.events_resolved:
            norm_e = _normalize_item_key(e)
            match_idx = next((idx for idx, existing in enumerate(next_events) if _normalize_item_key(existing) == norm_e), None)
            if match_idx is None:
                raise ValueError(f"현재 active_events에 없는 event를 해결 처리하려 했습니다: '{e}'")
            next_events.pop(match_idx)
        existing_event_keys = {_normalize_item_key(item) for item in next_events}
        for e in patch.events_added:
            norm_e = _normalize_item_key(e)
            if norm_e not in existing_event_keys:
                next_events.append(e)
                existing_event_keys.add(norm_e)
        if len(next_events) > MAX_SCENE_LIST_ITEMS:
            next_events = next_events[-MAX_SCENE_LIST_ITEMS:]

        next_facts = list(self.active_facts)
        for fact in patch.facts_removed:
            norm_f = _normalize_item_key(fact)
            next_facts = [item for item in next_facts if _normalize_item_key(item) != norm_f]
        existing_fact_keys = {_normalize_item_key(item) for item in next_facts}
        for fact in patch.facts_added:
            norm_f = _normalize_item_key(fact)
            if norm_f not in existing_fact_keys:
                next_facts.append(fact)
                existing_fact_keys.add(norm_f)
        if len(next_facts) > MAX_SCENE_LIST_ITEMS:
            next_facts = next_facts[-MAX_SCENE_LIST_ITEMS:]

        next_hooks = list(self.unresolved_hooks)
        for hook in patch.hooks_resolved:
            norm_h = _normalize_item_key(hook)
            next_hooks = [item for item in next_hooks if _normalize_item_key(item) != norm_h]
        existing_hook_keys = {_normalize_item_key(item) for item in next_hooks}
        for hook in patch.hooks_added:
            norm_h = _normalize_item_key(hook)
            if norm_h not in existing_hook_keys:
                next_hooks.append(hook)
                existing_hook_keys.add(norm_h)
        if len(next_hooks) > MAX_SCENE_LIST_ITEMS:
            next_hooks = next_hooks[-MAX_SCENE_LIST_ITEMS:]

        # 6. flags_removed 제거 후 flags_set 적용 (FD-04: 삽입 순서 보존 + 64개 FIFO 퇴거)
        current_flags = dict(self.scene_flags)
        for f in patch.flags_removed:
            current_flags.pop(f, None)
        for k, v in patch.flags_set.items():
            if k in current_flags:
                # 갱신된 키는 최신 순서로 유지
                del current_flags[k]
            current_flags[k] = v
        while len(current_flags) > MAX_SCENE_FLAGS:
            oldest_key = next(iter(current_flags))
            del current_flags[oldest_key]

        # 7. 실제 값이 하나 이상 바뀌었는지 검증
        has_changed = (
            next_location != self.location or
            next_time != self.time_label or
            next_summary != self.situation_summary or
            next_chars != self.present_character_ids or
            next_events != self.active_events or
            next_facts != self.active_facts or
            next_hooks != self.unresolved_hooks or
            current_flags != self.scene_flags
        )
        if not has_changed:
            raise ValueError("결과적으로 아무 값도 바뀌지 않는 applied patch입니다.")

        return SceneState(
            session_id=self.session_id,
            location=next_location,
            time_label=next_time,
            present_character_ids=next_chars,
            situation_summary=next_summary,
            active_events=next_events,
            active_facts=next_facts,
            unresolved_hooks=next_hooks,
            scene_flags=current_flags,
            rolling_digest=self.rolling_digest,
            revision=self.revision + 1,
            updated_turn=turn_number,
            updated_at_iso=now_iso
        )


SceneMutationOperation = Literal[
    "location_set", "time_set", "summary_set",
    "character_enter", "character_leave",
    "event_add", "event_resolve", "fact_add", "fact_remove",
    "hook_add", "hook_resolve", "flag_set", "flag_remove",
]
EvidenceSourceMessage = Literal["user", "assistant"]


class SceneMutationEvidence(BaseModel):
    """Scene mutation 하나의 current-turn provenance."""

    model_config = ConfigDict(extra="forbid")

    operation: SceneMutationOperation
    canonical_target: str = Field(min_length=1, max_length=2_000)
    normalized_claim: str = Field(min_length=1, max_length=2_000)
    source_message: EvidenceSourceMessage
    source_span: str = Field(min_length=1, max_length=2_000)


class SceneStatePatch(BaseModel):
    """세계 상태를 갱신하기 위한 패치 제안 도메인 객체."""
    model_config = ConfigDict(extra="forbid")

    expected_revision: int = Field(ge=1)
    location: str | None = Field(default=None, max_length=200)
    time_label: str | None = Field(default=None, max_length=100)
    situation_summary: str | None = Field(default=None, max_length=2000)
    characters_entered: list[str] = Field(default_factory=list, max_length=16)
    characters_left: list[str] = Field(default_factory=list, max_length=16)
    events_added: list[str] = Field(default_factory=list, max_length=16)
    events_resolved: list[str] = Field(default_factory=list, max_length=16)
    facts_added: list[str] = Field(default_factory=list, max_length=16)
    facts_removed: list[str] = Field(default_factory=list, max_length=16)
    hooks_added: list[str] = Field(default_factory=list, max_length=16)
    hooks_resolved: list[str] = Field(default_factory=list, max_length=16)
    flags_set: dict[str, PrimitiveFlag] = Field(default_factory=dict)
    flags_removed: list[str] = Field(default_factory=list, max_length=32)
    evidence: list[SceneMutationEvidence] = Field(
        default_factory=list, max_length=MAX_SCENE_EVIDENCE_ITEMS,
    )

    @model_validator(mode="after")
    def validate_patch(self) -> "SceneStatePatch":
        self.characters_entered = _validate_string_list(self.characters_entered, "characters_entered")
        self.characters_left = _validate_string_list(self.characters_left, "characters_left")
        self.events_added = _validate_string_list(self.events_added, "events_added")
        self.events_resolved = _validate_string_list(self.events_resolved, "events_resolved")
        self.facts_added = _validate_string_list(self.facts_added, "facts_added")
        self.facts_removed = _validate_string_list(self.facts_removed, "facts_removed")
        self.hooks_added = _validate_string_list(self.hooks_added, "hooks_added")
        self.hooks_resolved = _validate_string_list(self.hooks_resolved, "hooks_resolved")
        self.flags_removed = _validate_string_list(self.flags_removed, "flags_removed")
        self.flags_set = _validate_flags(self.flags_set, "flags_set")

        # entered와 left 교집합 비어있어야 함
        entered_set = set(self.characters_entered)
        left_set = set(self.characters_left)
        if entered_set & left_set:
            raise ValueError(f"characters_entered와 characters_left의 교집합은 비어있어야 합니다: {entered_set & left_set}")

        # events_added와 events_resolved 교집합 비어있어야 함
        added_events_set = set(self.events_added)
        resolved_events_set = set(self.events_resolved)
        if added_events_set & resolved_events_set:
            raise ValueError(f"events_added와 events_resolved의 교집합은 비어있어야 합니다: {added_events_set & resolved_events_set}")

        # flags_set과 flags_removed 교집합 비어있어야 함
        set_flags_set = set(self.flags_set.keys())
        removed_flags_set = set(self.flags_removed)
        if set_flags_set & removed_flags_set:
            raise ValueError(f"flags_set과 flags_removed의 교집합은 비어있어야 합니다: {set_flags_set & removed_flags_set}")

        return self


TurnOutcome = Literal[
    "dialogue",
    "action_succeeded",
    "action_partially_succeeded",
    "action_failed",
    "observation",
    "scene_transition",
    "no_state_change",
]
AnalysisStatus = Literal["applied", "partial", "no_change", "failed"]
DynamicStateMode = Literal["ai", "unchanged"]


class TurnResult(BaseModel):
    """한 턴의 대화 결과를 나타내는 도메인 객체."""
    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(min_length=1, max_length=80)
    user_message_id: str = Field(min_length=1, max_length=80)
    assistant_message_id: str = Field(min_length=1, max_length=80)
    turn_number: int = Field(ge=1)
    summary: str = Field(max_length=1000)
    outcome: TurnOutcome
    player_commitments: list[str] = Field(default_factory=list, max_length=16)
    npc_actions: list[str] = Field(default_factory=list, max_length=16)
    established_facts: list[str] = Field(default_factory=list, max_length=16)
    unresolved_hooks: list[str] = Field(default_factory=list, max_length=16)
    scene_patch: SceneStatePatch | None = None
    analysis_status: AnalysisStatus
    analysis_error: str | None = Field(default=None, max_length=1000)
    dynamic_state_mode: DynamicStateMode

    @model_validator(mode="after")
    def validate_turn_result(self) -> "TurnResult":
        self.player_commitments = _validate_string_list(self.player_commitments, "player_commitments")
        self.npc_actions = _validate_string_list(self.npc_actions, "npc_actions")
        self.established_facts = _validate_string_list(self.established_facts, "established_facts")
        self.unresolved_hooks = _validate_string_list(self.unresolved_hooks, "unresolved_hooks")

        if self.analysis_status == "applied":
            if self.scene_patch is None and self.dynamic_state_mode == "unchanged":
                raise ValueError("analysis_status가 'applied'이면 scene 또는 dynamic 변경이 필요합니다.")
        elif self.analysis_status == "partial":
            if self.scene_patch is not None:
                raise ValueError("analysis_status가 'partial'인 경우 실패한 scene_patch는 None이어야 합니다.")
            if self.dynamic_state_mode == "unchanged":
                raise ValueError("analysis_status가 'partial'이면 유효한 dynamic 상태 변경이 필요합니다.")
            if not self.analysis_error:
                raise ValueError("analysis_status가 'partial'인 경우 analysis_error가 필수입니다.")
        elif self.analysis_status == "no_change":
            if self.scene_patch is not None or self.analysis_error is not None:
                raise ValueError("analysis_status가 'no_change'인 경우 scene_patch와 analysis_error는 None이어야 합니다.")
        elif self.analysis_status == "failed":
            if self.scene_patch is not None:
                raise ValueError("analysis_status가 'failed'인 경우 scene_patch는 None이어야 합니다.")
            if not self.analysis_error:
                raise ValueError("analysis_status가 'failed'인 경우 analysis_error가 필수입니다.")

        return self
