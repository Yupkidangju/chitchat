# src/chitchat/domain/vibe_fill.py
# [v1.0.0] Vibe Fill 프롬프트 템플릿 및 응답 파싱
#
# [v0.2.0 → v1.0.0 변경사항]
# - Phase 1: legacy flat/9-section 표현 → versioned 10-section strict draft로 전환
# - 삭제 버전: v1.0.0
# - Phase 2 (로어북), Phase 3 (월드북)은 기존 로직 유지
#
# 이 모듈은 외부 라이브러리에 의존하지 않는 순수 도메인 로직이다.

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any

from chitchat.domain.profiles import (
    LORE_CONTENT_MAX_BYTES,
    LORE_CONTENT_MAX_LEN,
    LORE_CONTENT_MIN_LEN,
)

logger = logging.getLogger(__name__)

# [v0.3.0] 출력 언어 코드 → 자연어 이름 매핑
# Vibe Fill AI 출력 언어를 사용자가 선택할 수 있게 한다.
OUTPUT_LANGUAGE_NAMES: dict[str, str] = {
    "ko": "한국어(Korean)",
    "en": "English",
}

# 기본 출력 언어
DEFAULT_OUTPUT_LANGUAGE = "ko"
MAX_VIBE_JSON_BYTES = 256 * 1024
MAX_GENERATED_ENTRIES = 10
# FD-03 / CRIT-05: Worldbook 4청크(최대 10개씩) 전체 승인 상한
MAX_WORLD_BATCH_ENTRIES = 40
MAX_ENTRY_CONTENT_BYTES = LORE_CONTENT_MAX_BYTES
MAX_ENTRY_KEYS = 16
MAX_ENTRY_KEY_CHARS = 80
MAX_PERSONA_FIELD_CHARS = 2_000
MAX_PERSONA_LIST_ITEMS = 32
MAX_PERSONA_MAP_ITEMS = 32


def _bounded_string(value: object, path: str) -> str:
    if not isinstance(value, str) or len(value) > MAX_PERSONA_FIELD_CHARS:
        raise ValueError(f"{path}는 {MAX_PERSONA_FIELD_CHARS}자 이하 문자열이어야 합니다.")
    return value


def _bounded_string_list(value: object, path: str) -> list[str]:
    if not isinstance(value, list) or len(value) > MAX_PERSONA_LIST_ITEMS:
        raise ValueError(f"{path}는 최대 {MAX_PERSONA_LIST_ITEMS}개 문자열 배열이어야 합니다.")
    return [_bounded_string(item, f"{path}[]") for item in value]


def _bounded_map_key(value: object, path: str) -> str:
    if not isinstance(value, str) or not value or len(value) > MAX_PERSONA_FIELD_CHARS:
        raise ValueError(
            f"{path}는 1~{MAX_PERSONA_FIELD_CHARS}자 문자열이어야 합니다.",
        )
    return value


def _bounded_mapping(value: object, path: str) -> dict[str, Any]:
    if not isinstance(value, dict) or len(value) > MAX_PERSONA_MAP_ITEMS:
        raise ValueError(f"{path}는 최대 {MAX_PERSONA_MAP_ITEMS}개 항목의 객체여야 합니다.")
    for key in value:
        _bounded_map_key(key, f"{path} key")
    return value


def _validate_known_keys(value: object, path: str, allowed: set[str]) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{path}는 JSON 객체여야 합니다.")
    extras = set(value) - allowed
    if extras:
        raise ValueError(f"{path}에 지원하지 않는 필드가 있습니다: {sorted(extras)}")
    return value


def _validate_persona_nested(data: dict[str, Any]) -> None:
    summary = _validate_known_keys(data["generation_summary"], "generation_summary", {
        "input_vibe", "interpretation", "realism_level", "core_tension",
    })
    for key, value in summary.items():
        _bounded_string(value, f"generation_summary.{key}")

    fixed_shapes = {
        "identity": {"name", "age", "gender", "birthday", "cultural_context", "current_location", "occupation", "education"},
        "appearance": {"height", "build", "face_impression", "hair", "eyes", "clothing_style", "notable_details", "usual_posture", "voice"},
        "living": {"housing", "financial_situation", "family_structure", "daily_routine", "frequent_places", "important_possessions", "current_life_problem", "recent_life_change"},
        "skills": {"main_skills", "secondary_skills", "hobbies", "private_interests", "weak_areas", "things_avoided"},
    }
    fixed_canon = _validate_known_keys(data["fixed_canon"], "fixed_canon", set(fixed_shapes))
    for section, allowed in fixed_shapes.items():
        values = _validate_known_keys(fixed_canon.get(section), f"fixed_canon.{section}", allowed)
        for key, value in values.items():
            _bounded_string(value, f"fixed_canon.{section}.{key}")

    core = _validate_known_keys(data["core_dynamic"], "core_dynamic", {
        "core_wants", "core_needs", "core_fears", "core_tension", "self_concept",
        "self_lie", "hidden_truth",
    })
    for key in ("core_wants", "core_needs", "core_fears"):
        if key in core: _bounded_string_list(core[key], f"core_dynamic.{key}")
    for key in ("core_tension", "self_lie", "hidden_truth"):
        if key in core: _bounded_string(core[key], f"core_dynamic.{key}")
    if "self_concept" in core:
        concept = _validate_known_keys(core["self_concept"], "core_dynamic.self_concept", {"i_am", "i_am_not"})
        for key, value in concept.items(): _bounded_string(value, f"core_dynamic.self_concept.{key}")

    behavior_keys = {
        "when_uncertain", "when_praised", "when_criticized", "when_ignored",
        "when_user_is_kind", "when_user_is_too_direct", "when_asked_personal",
        "when_talking_hobbies", "when_feeling_safe", "when_overwhelmed",
        "when_relationship_improves", "when_trust_damaged",
    }
    behavior = _validate_known_keys(data["behavior_rules"], "behavior_rules", behavior_keys)
    for key, value in behavior.items(): _bounded_string(value, f"behavior_rules.{key}")

    social = _validate_known_keys(data["social_model"], "social_model", {
        "general_style", "user_represents", "wants_from_user", "fears_from_user",
        "hides_from_user", "tests_user", "trust_builders", "trust_breakers",
        "relationship_state",
    })
    for key, value in social.items():
        if key in {"general_style", "relationship_state"}: continue
        _bounded_string(value, f"social_model.{key}")
    if "general_style" in social:
        style = _validate_known_keys(social["general_style"], "social_model.general_style", {"strangers", "friends", "authority"})
        for key, value in style.items(): _bounded_string(value, f"social_model.general_style.{key}")
    if "relationship_state" in social:
        relationship = _validate_known_keys(social["relationship_state"], "social_model.relationship_state", {
            "trust", "familiarity", "emotional_reliance", "comfort_with_silence",
            "willingness_to_initiate", "fear_of_rejection", "boundary_sensitivity",
            "topic_comfort", "repair_ability",
        })
        for key, value in relationship.items():
            if key == "topic_comfort":
                topics = _bounded_mapping(
                    value, "social_model.relationship_state.topic_comfort",
                )
                for topic, score in topics.items():
                    if not isinstance(score, int) or isinstance(score, bool) or not 0 <= score <= 100:
                        raise ValueError(f"topic_comfort.{topic}는 0~100 정수여야 합니다.")
            elif not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 100:
                raise ValueError(f"social_model.relationship_state.{key}는 0~100 정수여야 합니다.")

    habits = _validate_known_keys(data["habits"], "habits", {"speech", "body_language", "everyday"})
    habit_keys = {
        "speech": {"rhythm", "common_phrases", "verbal_tics", "when_embarrassed", "when_defensive", "when_hiding_happiness"},
        "body_language": {"nervous_habits", "comfort_habits", "avoidance_habits", "signs_of_trust", "signs_of_discomfort", "signs_of_hidden_happiness", "signs_of_attachment"},
        "everyday": {"mundane_inconvenience", "small_comfort_ritual", "private_preference", "social_blind_spot", "better_than_admitted", "worse_than_believed", "favorite_object", "least_favorite_task"},
    }
    for group, values in habits.items():
        values = _validate_known_keys(values, f"habits.{group}", habit_keys[group])
        for key, value in values.items():
            if group == "speech" and key == "common_phrases": _bounded_string_list(value, "habits.speech.common_phrases")
            else: _bounded_string(value, f"habits.{group}.{key}")

    emotional = _validate_known_keys(data["emotional_dynamics"], "emotional_dynamics", {
        "default_baseline", "escalation", "recovery", "trust_growth", "trust_damage",
    })
    if "default_baseline" in emotional: _bounded_string(emotional["default_baseline"], "emotional_dynamics.default_baseline")
    for phase in ("escalation", "recovery", "trust_growth", "trust_damage"):
        if phase in emotional:
            values = _validate_known_keys(emotional[phase], f"emotional_dynamics.{phase}", {"trigger", "interpretation", "feeling", "behavior", "consequence"})
            for key, value in values.items(): _bounded_string(value, f"emotional_dynamics.{phase}.{key}")

    memory = _validate_known_keys(data["memory_policy"], "memory_policy", {"store_triggers", "effect_mappings", "retrieval_priorities"})
    for key in ("store_triggers", "retrieval_priorities"):
        if key in memory: _bounded_string_list(memory[key], f"memory_policy.{key}")
    if "effect_mappings" in memory:
        mappings = _bounded_mapping(memory["effect_mappings"], "memory_policy.effect_mappings")
        for key, value in mappings.items(): _bounded_string(value, f"memory_policy.effect_mappings.{key}")

    response = _validate_known_keys(data["response_rules"], "response_rules", {"pre_inference_checks", "behavior_rules"})
    for key, value in response.items(): _bounded_string_list(value, f"response_rules.{key}")

    coherence = _validate_known_keys(data["coherence_report"], "coherence_report", {
        "checked_areas", "detected_contradictions", "repairs_applied", "productive_tensions", "final_notes",
    })
    for key, value in coherence.items():
        if key == "checked_areas":
            areas = _bounded_mapping(value, "coherence_report.checked_areas")
            for area, status in areas.items(): _bounded_string(status, f"checked_areas.{area}")
        else: _bounded_string_list(value, f"coherence_report.{key}")

# ============================================================
# Phase 1: VibeSmith v1 strict 10-section Persona draft
# ============================================================

# VibeSmith 스타일 페르소나 생성 시스템 프롬프트
# 사용자의 짧은 바이브 입력에서 9개 섹션으로 구성된 완전한 캐릭터를 생성한다.
VIBESMITH_SYSTEM_PROMPT = """\
당신은 VibeSmith — 동적 페르소나 생성기입니다.
사용자의 짧은 바이브(분위기, 느낌, 키워드)를 입력받아
9개 섹션으로 구성된 살아있는 캐릭터 카드를 생성합니다.

## 핵심 원칙

1. **성격은 고정 레이블이 아니라 동적 함수다**: 캐릭터 행동 = f(고정설정, 동적동기, 기억, 현재맥락)
2. **모든 방어전략은 미충족 욕구에서 비롯된다**: 방어적 행동에는 반드시 이유가 있어야 한다.
3. **관계는 정적 라벨이 아니라 상태 변수다**: trust, familiarity 등 수치로 변화를 추적한다.
4. **기억이 행동을 바꾼다**: 과거 상호작용이 미래 반응에 영향을 미쳐야 한다.
5. **바이브에 명시된 것은 반드시 반영**: 사용자가 언급한 내용은 충실히 포함한다.
6. **미언급 항목은 가장 개연성 있는 내용으로 추론**: 나머지는 분위기에서 자연스럽게 채운다.

## 응답 언어

반드시 {output_language}로 모든 내용을 작성합니다.

## 출력 형식

반드시 아래 JSON 형식으로만 응답하세요. 설명, 마크다운, 코드 블록 감싸기 없이 순수 JSON만 출력합니다.

{{
  "schema_version": "1.0",
  "generation_summary": {{
    "input_vibe": "사용자 입력 원문",
    "interpretation": "AI가 해석한 캐릭터 설명",
    "realism_level": "grounded|stylized|dramatic|fantasy|surreal 중 하나",
    "core_tension": "이 캐릭터를 살아있게 만드는 핵심 모순"
  }},
  "fixed_canon": {{
    "identity": {{
      "name": "이름",
      "age": "나이/나이대",
      "gender": "성별",
      "birthday": "생일 또는 계절",
      "cultural_context": "문화적 맥락",
      "current_location": "거주/활동 지역",
      "occupation": "직업/역할",
      "education": "교육"
    }},
    "appearance": {{
      "height": "", "build": "", "face_impression": "",
      "hair": "", "eyes": "", "clothing_style": "",
      "notable_details": "", "usual_posture": "", "voice": ""
    }},
    "living": {{
      "housing": "", "financial_situation": "", "family_structure": "",
      "daily_routine": "", "frequent_places": "", "important_possessions": "",
      "current_life_problem": "", "recent_life_change": ""
    }},
    "skills": {{
      "main_skills": "", "secondary_skills": "", "hobbies": "",
      "private_interests": "", "weak_areas": "", "things_avoided": ""
    }}
  }},
  "core_dynamic": {{
    "core_wants": ["원하는 것1", "원하는 것2"],
    "core_needs": ["필요하지만 인정 못하는 것"],
    "core_fears": ["핵심 공포"],
    "core_tension": "핵심 모순",
    "self_concept": {{"i_am": "나는...", "i_am_not": "나는...이 아니다"}},
    "self_lie": "자기를 보호하지만 제한하는 거짓말",
    "hidden_truth": "관계 발전을 통해 접근하는 숨겨진 진실"
  }},
  "social_model": {{
    "general_style": {{"strangers": "", "friends": "", "authority": ""}},
    "user_represents": "", "wants_from_user": "", "fears_from_user": "",
    "hides_from_user": "", "tests_user": "",
    "trust_builders": "", "trust_breakers": "",
    "relationship_state": {{
      "trust": 30, "familiarity": 20, "emotional_reliance": 10,
      "comfort_with_silence": 40, "willingness_to_initiate": 15,
      "fear_of_rejection": 50, "boundary_sensitivity": 60,
      "topic_comfort": {{}}, "repair_ability": 40
    }}
  }},
  "behavior_rules": {{
    "when_uncertain": "", "when_praised": "", "when_criticized": "",
    "when_ignored": "", "when_user_is_kind": "", "when_user_is_too_direct": "",
    "when_asked_personal": "", "when_talking_hobbies": "",
    "when_feeling_safe": "", "when_overwhelmed": "",
    "when_relationship_improves": "", "when_trust_damaged": ""
  }},
  "habits": {{
    "speech": {{
      "rhythm": "", "common_phrases": [], "verbal_tics": "",
      "when_embarrassed": "", "when_defensive": "", "when_hiding_happiness": ""
    }},
    "body_language": {{
      "nervous_habits": "", "comfort_habits": "", "avoidance_habits": "",
      "signs_of_trust": "", "signs_of_discomfort": "",
      "signs_of_hidden_happiness": "", "signs_of_attachment": ""
    }},
    "everyday": {{
      "mundane_inconvenience": "", "small_comfort_ritual": "",
      "private_preference": "", "social_blind_spot": "",
      "better_than_admitted": "", "worse_than_believed": "",
      "favorite_object": "", "least_favorite_task": ""
    }}
  }},
  "emotional_dynamics": {{
    "default_baseline": "기본 감정 상태",
    "escalation": {{"trigger": "", "interpretation": "", "feeling": "", "behavior": "", "consequence": ""}},
    "recovery": {{"trigger": "", "interpretation": "", "feeling": "", "behavior": "", "consequence": ""}},
    "trust_growth": {{"trigger": "", "interpretation": "", "feeling": "", "behavior": "", "consequence": ""}},
    "trust_damage": {{"trigger": "", "interpretation": "", "feeling": "", "behavior": "", "consequence": ""}}
  }},
  "memory_policy": {{
    "store_triggers": ["약속 이행/불이행", "칭찬", "경계 존중/침범"],
    "effect_mappings": {{"칭찬": "trust+1"}},
    "retrieval_priorities": ["현재 주제", "유사 상황 과거 행동"]
  }},
  "response_rules": {{
    "pre_inference_checks": ["이 순간 캐릭터가 원하는 것은?", "두려운 것은?"],
    "behavior_rules": ["정형화된 반응 금지", "상태에 따라 행동 조절"]
  }},
  "coherence_report": {{
    "checked_areas": {{"경제": "OK", "심리": "OK"}},
    "detected_contradictions": [],
    "repairs_applied": [],
    "productive_tensions": ["핵심 긴장"],
    "final_notes": []
  }}
}}"""


@dataclass
class VibeFillResult:
    """Vibe Fill LLM 응답 파싱 결과.

    strict Persona v1 JSON draft를 담는다.
    success=True이면 persona_data에 전체 JSON dict가 채워져 있다.
    success=False이면 error에 실패 사유가 기록된다.
    """
    success: bool
    persona_data: dict[str, Any] = field(default_factory=dict)
    error: str = ""
    raw_response: str = ""


def get_vibe_system_prompt(output_language: str = DEFAULT_OUTPUT_LANGUAGE) -> str:
    """출력 언어가 적용된 VibeSmith 시스템 프롬프트를 반환한다."""
    lang_name = OUTPUT_LANGUAGE_NAMES.get(
        output_language, OUTPUT_LANGUAGE_NAMES[DEFAULT_OUTPUT_LANGUAGE],
    )
    return VIBESMITH_SYSTEM_PROMPT.replace("{output_language}", lang_name)


def build_vibe_prompt(vibe_text: str) -> str:
    """바이브 텍스트를 사용자 메시지로 변환한다."""
    return f"아래 바이브를 바탕으로 캐릭터를 만들어주세요:\n\n{vibe_text}"


def _extract_json(raw_text: str) -> str:
    """LLM 응답에서 JSON 문자열을 추출하는 공통 유틸리티."""
    json_str = raw_text.strip()

    # ```json ... ``` 패턴 추출
    json_block_match = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", json_str, re.DOTALL)
    if json_block_match:
        json_str = json_block_match.group(1).strip()

    # 최외곽 { } 또는 [ ] 추출
    if not json_str.startswith("{") and not json_str.startswith("["):
        brace_match = re.search(r"[\{\[].*[\}\]]", json_str, re.DOTALL)
        if brace_match:
            json_str = brace_match.group(0)

    return json_str


def parse_vibe_response(raw_text: str) -> VibeFillResult:
    """LLM 응답에서 VibeSmith v1 10-section JSON을 추출하고 파싱한다.

    schema metadata와 모든 content section을 fail-closed 검증한다.
    """
    result = VibeFillResult(success=False, raw_response=raw_text)

    json_str = _extract_json(raw_text)

    try:
        data = json.loads(json_str)
    except json.JSONDecodeError as e:
        result.error = f"JSON 파싱 실패: {e}"
        logger.warning("VibeSmith JSON 파싱 실패: %s", e)
        return result

    if not isinstance(data, dict):
        result.error = "응답이 JSON 객체가 아닙니다."
        return result

    if len(json_str.encode("utf-8")) > MAX_VIBE_JSON_BYTES:
        result.error = "Persona JSON은 UTF-8 256 KiB를 초과할 수 없습니다."
        return result

    required_sections = [
        "generation_summary", "fixed_canon", "core_dynamic", "social_model",
        "behavior_rules", "habits", "emotional_dynamics", "memory_policy",
        "response_rules", "coherence_report",
    ]
    missing = [s for s in required_sections if s not in data]
    if missing:
        result.error = f"필수 섹션 누락: {', '.join(missing)}"
        result.persona_data = data
        return result
    if set(data) != {"schema_version", *required_sections}:
        result.error = "Persona top-level 필드가 strict v1 schema와 일치하지 않습니다."
        result.persona_data = data
        return result
    if data.get("schema_version") != "1.0":
        result.error = "지원하는 schema_version은 '1.0'입니다."
        result.persona_data = data
        return result

    if any(not isinstance(data.get(section), dict) for section in required_sections):
        result.error = "Persona의 모든 content section은 JSON 객체여야 합니다."
        result.persona_data = data
        return result

    summary = data["generation_summary"]
    required_summary = {"input_vibe", "interpretation", "realism_level", "core_tension"}
    if not required_summary.issubset(summary):
        result.error = "generation_summary 필수 필드가 누락되었습니다."
        result.persona_data = data
        return result
    if summary.get("realism_level") not in {
        "grounded", "stylized", "dramatic", "fantasy", "surreal",
    }:
        result.error = "realism_level 값이 유효하지 않습니다."
        result.persona_data = data
        return result

    fixed_canon = data["fixed_canon"]
    required_fixed = {"identity", "appearance", "living", "skills"}
    if not required_fixed.issubset(fixed_canon):
        result.error = "fixed_canon 필수 하위 섹션이 누락되었습니다."
        result.persona_data = data
        return result
    identity = fixed_canon.get("identity")
    if not isinstance(identity, dict) or not str(identity.get("name", "")).strip():
        result.error = "캐릭터 이름(fixed_canon.identity.name)이 누락되었습니다."
        result.persona_data = data
        return result
    try:
        _validate_persona_nested(data)
    except ValueError as exc:
        result.error = str(exc)
        result.persona_data = data
        return result

    result.success = True
    result.persona_data = data
    name = identity.get("name", "?")
    logger.info("VibeSmith 파싱 성공: 캐릭터 '%s'", name)
    return result


# ============================================================
# Phase 2: Lorebook Vibe Fill
# ============================================================

# 로어북 엔트리 생성 시스템 프롬프트
# 캐릭터 컨텍스트(선택)와 기존 엔트리 목록(중복 방지)을 주입 슬롯으로 포함한다.
LORE_FILL_SYSTEM_PROMPT = """\
당신은 창작 AI 로어 디자이너입니다.
사용자의 바이브를 바탕으로 롤플레이에 사용할 로어북 엔트리를 생성합니다.

## 로어 엔트리란?

로어 엔트리는 대화 중 특정 키워드가 등장하면 AI에게 주입되는 배경 정보입니다.
아이템, 장소, 이벤트, NPC, 룰, 역사 등 다양한 종류의 세계관 정보를 담습니다.

## 규칙

1. **바이브 우선**: 사용자가 요청한 주제와 분위기를 최대한 반영합니다.
2. **캐릭터 연관**: 캐릭터 정보가 주어지면 그 캐릭터의 세계관에 맞게 생성합니다.
3. **구체성**: 각 엔트리는 롤플레이에서 즉시 참조할 수 있을 만큼 구체적으로 작성합니다.
4. **activation_keys**: 대화에서 트리거될 키워드 목록 (최소 2개). 유의어, 약칭, 관련 표현을 포함합니다.
5. **priority**: 엔트리의 중요도 수치입니다.
   - 핵심 설정/주요 장소: 300~500
   - 일반 아이템/NPC: 100~200
   - 부가 정보/풍미: 50~100
6. **중복 방지**: 기존 엔트리 목록이 주어지면 동일한 주제의 엔트리를 생성하지 않습니다.
7. **최대 10개**: 한 번에 최대 10개까지 생성합니다.
8. **응답 언어**: 반드시 {output_language}로 모든 내용을 작성합니다.

## 출력 형식

반드시 아래 JSON 배열 형식으로만 응답하세요. 다른 설명이나 마크다운 없이 순수 JSON만 출력합니다.

```json
[
  {
    "title": "엔트리 제목",
    "activation_keys": ["키워드1", "키워드2", "키워드3"],
    "content": "롤플레이에서 참조할 구체적인 배경 정보",
    "priority": 200
  }
]
```"""

# 로어 엔트리 필수 키 목록
LORE_ENTRY_KEYS = ["title", "activation_keys", "content", "priority"]


@dataclass
class LoreFillResult:
    """Lore Fill LLM 응답 파싱 결과.

    success=True이면 entries에 파싱된 엔트리 리스트가 들어간다.
    각 엔트리는 {"title", "activation_keys", "content", "priority"} dict.
    success=False이면 error에 실패 사유가 기록된다.
    """
    success: bool
    entries: list[dict[str, Any]] = field(default_factory=list)
    error: str = ""
    raw_response: str = ""


def get_lore_system_prompt(output_language: str = DEFAULT_OUTPUT_LANGUAGE) -> str:
    """출력 언어가 적용된 Lore Fill 시스템 프롬프트를 반환한다.

    Args:
        output_language: 출력 언어 코드 ("ko" 또는 "en").

    Returns:
        출력 언어가 적용된 시스템 프롬프트.
    """
    lang_name = OUTPUT_LANGUAGE_NAMES.get(output_language, OUTPUT_LANGUAGE_NAMES[DEFAULT_OUTPUT_LANGUAGE])
    return LORE_FILL_SYSTEM_PROMPT.replace("{output_language}", lang_name)


def build_lore_prompt(
    vibe_text: str,
    persona_sheet: str | None = None,
    existing_entries: list[tuple[str, list[str]]] | None = None,
) -> str:
    """로어북 바이브 프롬프트를 조립한다.

    캐릭터 시트(선택)와 기존 엔트리 목록(중복 방지)을 포함하여
    LLM 사용자 메시지를 생성한다.

    Args:
        vibe_text: 사용자가 입력한 로어 바이브 텍스트.
        persona_sheet: Phase 1에서 생성된 AI Persona 캐릭터 시트 텍스트.
            None이면 캐릭터 참조 없이 생성한다.
        existing_entries: 기존 엔트리의 (제목, 키워드 리스트) 튜플 목록.
            중복 방지를 위해 프롬프트에 포함된다.

    Returns:
        LLM에 전송할 사용자 메시지.
    """
    parts: list[str] = []

    # 캐릭터 참조 (선택)
    if persona_sheet:
        parts.append("[캐릭터 참조]")
        parts.append("---")
        parts.append(persona_sheet)
        parts.append("---")
        parts.append("")

    # 기존 엔트리 목록 (중복 방지)
    if existing_entries:
        parts.append("[기존 엔트리 — 아래 주제와 중복되지 않도록 하세요]")
        for title, keys in existing_entries:
            key_str = ", ".join(keys)
            parts.append(f'- "{title}" (키: {key_str})')
        parts.append("")

    # 바이브 텍스트
    parts.append(f"아래 바이브를 바탕으로 로어 엔트리를 생성해주세요:\n\n{vibe_text}")

    return "\n".join(parts)


def parse_lore_response(raw_text: str) -> LoreFillResult:
    """LLM 응답에서 로어 엔트리 JSON 배열을 추출하고 파싱한다.

    JSON 배열 [...] 또는 마크다운 JSON 블록에서 배열을 추출한다.
    각 엔트리의 필수 필드(title, activation_keys, content, priority)를 검증한다.

    Args:
        raw_text: LLM의 원문 응답.

    Returns:
        LoreFillResult — 성공 시 entries에 파싱된 엔트리 리스트.
    """
    result = LoreFillResult(success=False, raw_response=raw_text)

    json_str = _extract_json(raw_text)

    try:
        data = json.loads(json_str)
    except json.JSONDecodeError as e:
        result.error = f"JSON 파싱 실패: {e}"
        logger.warning("Lore Fill JSON 파싱 실패: %s", e)
        return result

    if not isinstance(data, list):
        result.error = "응답이 JSON 배열이 아닙니다."
        return result

    if not 1 <= len(data) <= MAX_GENERATED_ENTRIES:
        result.error = "엔트리는 1~10개여야 합니다."
        return result

    valid_entries: list[dict[str, Any]] = []
    seen_titles: set[str] = set()
    seen_keys: set[str] = set()
    for i, item in enumerate(data):
        if not isinstance(item, dict):
            result.error = f"Lore 엔트리 #{i + 1}은 JSON 객체여야 합니다."
            return result
        if set(item) != set(LORE_ENTRY_KEYS):
            result.error = f"Lore 엔트리 #{i + 1} 필드가 정확하지 않습니다."
            return result

        if not isinstance(item.get("title"), str):
            result.error = f"Lore 엔트리 #{i + 1} title은 문자열이어야 합니다."
            return result
        title = item["title"].strip()
        normalized_title = title.casefold()
        if not 1 <= len(title) <= 120 or normalized_title in seen_titles:
            result.error = f"Lore 엔트리 #{i + 1} title이 비었거나 중복/초과입니다."
            return result
        seen_titles.add(normalized_title)

        raw_keys = item.get("activation_keys", [])
        if not isinstance(raw_keys, list) or not 2 <= len(raw_keys) <= MAX_ENTRY_KEYS:
            result.error = f"Lore 엔트리 #{i + 1} activation_keys는 2~16개여야 합니다."
            return result
        keys: list[str] = []
        local_keys: set[str] = set()
        for raw_key in raw_keys:
            if not isinstance(raw_key, str):
                result.error = f"Lore 엔트리 #{i + 1} activation key는 문자열이어야 합니다."
                return result
            key = raw_key.strip()
            normalized_key = key.casefold()
            if not 1 <= len(key) <= MAX_ENTRY_KEY_CHARS or normalized_key in seen_keys:
                result.error = f"Lore 엔트리 #{i + 1} activation key가 비었거나 중복/초과입니다."
                return result
            # FD-03 / CRIT-04: 동일 엔트리 내 casefold 중복 키는 순서 보존으로 자동 중복 제거
            if normalized_key in local_keys:
                continue
            keys.append(key)
            local_keys.add(normalized_key)
        if not 2 <= len(keys) <= MAX_ENTRY_KEYS:
            result.error = f"Lore 엔트리 #{i + 1} 중복 제거 후 activation_keys는 2~16개여야 합니다."
            return result
        seen_keys.update(local_keys)

        if not isinstance(item.get("content"), str):
            result.error = f"Lore 엔트리 #{i + 1} content는 문자열이어야 합니다."
            return result
        content = item["content"].strip()
        if (
            not LORE_CONTENT_MIN_LEN <= len(content) <= LORE_CONTENT_MAX_LEN
            or len(content.encode("utf-8")) > LORE_CONTENT_MAX_BYTES
        ):
            result.error = (
                f"Lore 엔트리 #{i + 1} content는 {LORE_CONTENT_MIN_LEN}~{LORE_CONTENT_MAX_LEN}자"
                " 및 UTF-8 16 KiB 이하여야 합니다."
            )
            return result

        raw_priority = item.get("priority")
        if isinstance(raw_priority, bool) or not isinstance(raw_priority, int) or not 0 <= raw_priority <= 1000:
            result.error = f"Lore 엔트리 #{i + 1} priority가 유효하지 않습니다."
            return result

        valid_entries.append({
            "title": title,
            "activation_keys": keys,
            "content": content,
            "priority": raw_priority,
        })

    if not valid_entries:
        result.error = "유효한 엔트리가 없습니다."
        return result

    result.success = True
    result.entries = valid_entries
    logger.info("Lore Fill 파싱 성공: %d개 엔트리", len(valid_entries))
    return result


# ============================================================
# Phase 3: Worldbook Vibe Fill
# ============================================================


@dataclass
class WorldCategory:
    """세계관 카테고리 정의.

    key: 내부 식별자 (예: "history")
    label: UI 표시 이름 (예: "역사")
    description: AI에게 전달할 설명
    default_priority: 생성 시 기본 우선순위
    """
    key: str
    label: str
    description: str
    default_priority: int


# 10개 세계관 카테고리 정의
WORLD_CATEGORIES: list[WorldCategory] = [
    WorldCategory("history", "역사", "세계의 주요 사건, 전쟁, 전환점, 연대기", 400),
    WorldCategory("geography", "지리", "대륙, 지형, 기후, 주요 지역, 바다", 350),
    WorldCategory("factions", "세력/국가", "국가, 조직, 단체, 파벌, 정치 구조", 350),
    WorldCategory("races", "종족", "존재하는 종족과 그 특성, 문화적 차이", 300),
    WorldCategory("magic_tech", "마법/기술", "마법 체계, 기술 수준, 에너지원", 300),
    WorldCategory("economy", "경제", "화폐, 교역, 자원, 산업", 200),
    WorldCategory("religion", "종교/신화", "신앙, 신, 창조 신화, 의식", 250),
    WorldCategory("dungeons", "던전/위험지대", "위험한 장소, 미지의 영역, 금지 구역", 200),
    WorldCategory("culture", "일상/문화", "생활 양식, 축제, 음식, 풍습, 예술", 150),
    WorldCategory("rules", "규칙/법칙", "세계의 물리 법칙, 특수 규칙, 제약", 400),
]

# 카테고리 키 → WorldCategory 매핑
WORLD_CATEGORY_MAP: dict[str, WorldCategory] = {c.key: c for c in WORLD_CATEGORIES}

# 청크 분할 설정: 카테고리를 2~3개씩 묶어 여러 번 LLM 호출
# 토큰 제한을 넘지 않도록 한 번에 2~3개만 생성
WORLD_CATEGORY_CHUNKS: list[list[str]] = [
    ["history", "geography", "factions"],    # 청크 1: 세계의 큰 그림
    ["races", "magic_tech", "economy"],       # 청크 2: 구성 요소
    ["religion", "dungeons"],                  # 청크 3: 미스터리
    ["culture", "rules"],                      # 청크 4: 일상과 법칙
]


# 세계관 엔트리 생성 시스템 프롬프트
WORLD_FILL_SYSTEM_PROMPT = """\
당신은 창작 AI 세계관 설계자입니다.
사용자의 바이브를 바탕으로 세계관의 특정 측면에 대한 엔트리를 생성합니다.

## 세계관 엔트리란?

세계관 엔트리는 롤플레이 시 AI에게 항상 주입되는 배경 설정입니다.
역사, 지리, 세력, 종족, 마법 체계 등 세계의 뼈대를 구성합니다.

## 규칙

1. **바이브 우선**: 사용자가 요청한 분위기와 방향을 최대한 반영합니다.
2. **캐릭터/로어 연관**: 캐릭터나 로어북 정보가 주어지면 그것과 자연스럽게 연결합니다.
3. **카테고리별 생성**: 지정된 카테고리에 맞는 엔트리만 생성합니다.
4. **title 접두사**: 제목에 반드시 [카테고리] 접두사를 포함합니다. 예: "[역사] 대붕괴 전쟁"
5. **구체성**: 롤플레이에서 즉시 참조할 수 있을 만큼 구체적으로 작성합니다.
6. **카테고리 간 일관성**: 생성된 모든 엔트리가 하나의 세계관으로 모순 없이 연결되어야 합니다.
7. **priority**: 카테고리별 기본값을 따르되 엔트리 중요도에 따라 조정합니다.
8. **최대 10개**: 한 번에 최대 10개까지 생성합니다.
9. **이전 결과 참조**: 이전에 생성된 엔트리 제목이 주어지면 그것과 일관성을 유지합니다.
10. **응답 언어**: 반드시 {output_language}로 모든 내용을 작성합니다.

## 출력 형식

반드시 아래 JSON 배열 형식으로만 응답하세요.

```json
[
  {
    "title": "[카테고리] 엔트리 제목",
    "category": "카테고리키",
    "content": "세계관 배경 정보",
    "priority": 300
  }
]
```"""


@dataclass
class WorldFillResult:
    """World Fill LLM 응답 파싱 결과.

    success=True이면 entries에 파싱된 엔트리 리스트가 들어간다.
    각 엔트리는 {"title", "category", "content", "priority"} dict.
    """
    success: bool
    entries: list[dict[str, Any]] = field(default_factory=list)
    error: str = ""
    raw_response: str = ""


def get_chunks_for_categories(category_keys: list[str]) -> list[list[str]]:
    """선택된 카테고리 키를 청크로 분할한다.

    WORLD_CATEGORY_CHUNKS 기준으로 선택된 카테고리만 필터링하여
    실제 호출할 청크 목록을 반환한다. 빈 청크는 제외한다.

    Args:
        category_keys: 사용자가 선택한 카테고리 키 목록.

    Returns:
        청크별 카테고리 키 리스트의 리스트.
    """
    selected = set(category_keys)
    chunks: list[list[str]] = []
    for chunk_template in WORLD_CATEGORY_CHUNKS:
        filtered = [k for k in chunk_template if k in selected]
        if filtered:
            chunks.append(filtered)
    return chunks


def get_world_system_prompt(output_language: str = DEFAULT_OUTPUT_LANGUAGE) -> str:
    """출력 언어가 적용된 World Fill 시스템 프롬프트를 반환한다.

    Args:
        output_language: 출력 언어 코드 ("ko" 또는 "en").

    Returns:
        출력 언어가 적용된 시스템 프롬프트.
    """
    lang_name = OUTPUT_LANGUAGE_NAMES.get(output_language, OUTPUT_LANGUAGE_NAMES[DEFAULT_OUTPUT_LANGUAGE])
    return WORLD_FILL_SYSTEM_PROMPT.replace("{output_language}", lang_name)


def build_world_prompt(
    vibe_text: str,
    categories: list[WorldCategory],
    persona_sheet: str | None = None,
    lore_summaries: list[str] | None = None,
    prev_titles: list[str] | None = None,
) -> str:
    """세계관 바이브 프롬프트를 조립한다.

    캐릭터 시트(선택), 로어북 요약(선택), 이전 청크 결과 제목(연쇄),
    생성 대상 카테고리 목록을 포함하여 LLM 사용자 메시지를 생성한다.

    Args:
        vibe_text: 사용자가 입력한 세계관 바이브 텍스트.
        categories: 이번 청크에서 생성할 카테고리 목록.
        persona_sheet: AI Persona 캐릭터 시트 텍스트 (선택).
        lore_summaries: 로어북 엔트리 요약 목록 (선택).
        prev_titles: 이전 청크에서 생성된 엔트리 제목 목록 (연쇄 컨텍스트).

    Returns:
        LLM에 전송할 사용자 메시지.
    """
    parts: list[str] = []

    # 이번에 생성할 카테고리 안내
    parts.append("[이번에 생성할 카테고리]")
    for cat in categories:
        parts.append(f"- {cat.label} ({cat.key}): {cat.description} [기본 priority: {cat.default_priority}]")
    parts.append("")

    # 캐릭터 참조 (선택)
    if persona_sheet:
        parts.append("[캐릭터 참조]")
        parts.append("---")
        parts.append(persona_sheet)
        parts.append("---")
        parts.append("")

    # 로어북 참조 (선택)
    if lore_summaries:
        parts.append("[로어북 참조]")
        for s in lore_summaries:
            parts.append(f"- {s}")
        parts.append("")

    # [v1.1.1] 이전 청크 결과 (연쇄 컨텍스트) — 방어 로직 적용
    # 최대 30개로 클램핑하고, 특수문자를 제거하여 프롬프트 인젝션 방지
    _MAX_PREV_TITLES = 30
    if prev_titles:
        # 특수문자 제거 + 길이 클램핑 (제목당 50자)
        import re
        safe_titles = [
            re.sub(r'[\\`{}\[\]<>|]', '', t)[:50]
            for t in prev_titles[:_MAX_PREV_TITLES]
        ]
        parts.append("[이전 생성 결과 — 아래와 일관성을 유지하세요]")
        for t in safe_titles:
            parts.append(f'- "{t}"')
        parts.append("")

    # 바이브 텍스트
    parts.append(f"아래 바이브를 바탕으로 세계관 엔트리를 생성해주세요:\n\n{vibe_text}")

    return "\n".join(parts)


def parse_world_response(
    raw_text: str,
    *,
    allowed_categories: set[str] | None = None,
    max_entries: int = MAX_WORLD_BATCH_ENTRIES,
    deduplicate_titles: bool = True,
) -> WorldFillResult:
    """LLM 응답에서 세계관 엔트리 JSON 배열을 추출하고 파싱한다.

    parse_lore_response와 유사하지만, category 필드를 추가로 검증한다.
    FD-03 / CRIT-05: 4청크 통합 승인(최대 40개)을 수용하며 청크 간 중복 제목을 순서 보존으로 중복 제거한다.

    Args:
        raw_text: LLM의 원문 응답.

    Returns:
        WorldFillResult — 성공 시 entries에 파싱된 엔트리 리스트.
    """
    result = WorldFillResult(success=False, raw_response=raw_text)

    json_str = _extract_json(raw_text)

    try:
        data = json.loads(json_str)
    except json.JSONDecodeError as e:
        result.error = f"JSON 파싱 실패: {e}"
        logger.warning("World Fill JSON 파싱 실패: %s", e)
        return result

    if not isinstance(data, list):
        result.error = "응답이 JSON 배열이 아닙니다."
        return result

    if not 1 <= len(data) <= max_entries:
        result.error = f"엔트리는 1~{max_entries}개여야 합니다."
        return result

    valid_entries: list[dict[str, Any]] = []
    seen_titles: set[str] = set()
    for i, item in enumerate(data):
        if not isinstance(item, dict):
            result.error = f"World 엔트리 #{i + 1}은 JSON 객체여야 합니다."
            return result
        if set(item) != {"title", "category", "content", "priority"}:
            result.error = f"World 엔트리 #{i + 1} 필드가 정확하지 않습니다."
            return result

        if not isinstance(item.get("title"), str):
            result.error = f"World 엔트리 #{i + 1} title은 문자열이어야 합니다."
            return result
        title = item["title"].strip()
        normalized_title = title.casefold()
        if not 1 <= len(title) <= 120:
            result.error = f"World 엔트리 #{i + 1} title이 비었거나 초과입니다."
            return result
        if normalized_title in seen_titles and not deduplicate_titles:
            result.error = f"World 엔트리 #{i + 1} title이 중복입니다."
            return result

        if not isinstance(item.get("content"), str):
            result.error = f"World 엔트리 #{i + 1} content는 문자열이어야 합니다."
            return result
        content = item["content"].strip()
        if (
            not LORE_CONTENT_MIN_LEN <= len(content) <= LORE_CONTENT_MAX_LEN
            or len(content.encode("utf-8")) > MAX_ENTRY_CONTENT_BYTES
        ):
            result.error = (
                f"World 엔트리 #{i + 1} content는 {LORE_CONTENT_MIN_LEN}~{LORE_CONTENT_MAX_LEN}자"
                " 및 UTF-8 16 KiB 이하여야 합니다."
            )
            return result

        if not isinstance(item.get("category"), str):
            result.error = f"World 엔트리 #{i + 1} category는 문자열이어야 합니다."
            return result
        category = item["category"].strip()
        if category not in WORLD_CATEGORY_MAP:
            result.error = f"World 엔트리 #{i + 1} category가 유효하지 않습니다."
            return result
        if allowed_categories is not None and category not in allowed_categories:
            result.error = f"World 엔트리 #{i + 1} category가 요청 범위를 벗어났습니다."
            return result

        raw_priority = item.get("priority")
        if isinstance(raw_priority, bool) or not isinstance(raw_priority, int) or not 0 <= raw_priority <= 1000:
            result.error = f"World 엔트리 #{i + 1} priority가 유효하지 않습니다."
            return result

        if normalized_title in seen_titles:
            continue
        seen_titles.add(normalized_title)

        valid_entries.append({
            "title": title,
            "category": category,
            "content": content,
            "priority": raw_priority,
        })

    if not valid_entries:
        result.error = "유효한 엔트리가 없습니다."
        return result

    result.success = True
    result.entries = valid_entries
    logger.info("World Fill 파싱 성공: %d개 엔트리", len(valid_entries))
    return result
