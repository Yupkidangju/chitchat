# src/chitchat/api/routes/personas.py
# [v1.0.0] VibeSmith 페르소나 CRUD + Vibe Fill REST API
#
# [v1.0.0 Phase 6 변경사항]
# - Vibe Fill 스텁 → VibeFillService 실제 AI 생성 연결
# - 생성 결과를 PersonaCardRepository에 자동 저장
# - Provider/Model 선택을 요청에 포함

from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator

from chitchat.api.dependencies import get_profile_service, get_repos, get_vibe_fill_service
from chitchat.db.repositories import RepositoryRegistry
from chitchat.services.profile_service import ProfileService

logger = logging.getLogger(__name__)

router = APIRouter()


def _json_text(value: object) -> str:
    if value in (None, "", [], {}):
        return ""
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False)


def _source_data(row: Any) -> dict[str, Any]:
    try:
        data = json.loads(row.source_persona_json or "{}")
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, TypeError):
        return {}


def _persona_metadata(row: Any) -> tuple[str, str, str, str, str]:
    data = _source_data(row)
    summary = data.get("generation_summary", {})
    core = data.get("core_dynamic", {})
    return (
        row.age,
        row.gender,
        row.role_name,
        _json_text(summary.get("core_tension") or core.get("core_tension")),
        _json_text(summary.get("realism_level") or "grounded"),
    )


# --- 요청/응답 스키마 ---

class VibeFillRequest(BaseModel):
    """Vibe Fill 요청 — 바이브 텍스트로 9섹션 페르소나를 자동 생성한다."""
    vibe_text: str = Field(min_length=2, max_length=2000, description="캐릭터 바이브 텍스트")
    provider_profile_id: str = Field(description="사용할 Provider 프로필 ID")
    model_id: str = Field(description="사용할 모델 ID")
    output_language: str = Field(default="ko", description="출력 언어 (ko, en)")


class PersonaListItem(BaseModel):
    """페르소나 목록 아이템."""
    id: str
    name: str
    age: str
    gender: str
    occupation: str
    core_tension: str
    realism_level: str
    enabled: bool


class PersonaSummaryResponse(BaseModel):
    """페르소나 요약 응답 (Vibe Fill 결과 미리보기)."""
    id: str
    name: str
    age: str
    gender: str
    occupation: str
    core_tension: str
    interpretation: str
    realism_level: str


class PersonaDetailResponse(BaseModel):
    """페르소나 상세 응답 — 전체 persona_json 포함."""
    id: str
    name: str
    age: str
    gender: str
    occupation: str
    core_tension: str
    realism_level: str
    enabled: bool
    persona_json: dict[str, Any]
    created_at: str
    updated_at: str


# --- 엔드포인트 ---

@router.get("/personas")
async def list_personas(
    repos: RepositoryRegistry = Depends(get_repos),
) -> list[PersonaListItem]:
    """모든 페르소나 카드 목록을 반환한다."""
    rows = repos.ai_personas.get_all()
    result: list[PersonaListItem] = []
    for row in rows:
        age, gender, occupation, core_tension, realism_level = _persona_metadata(row)
        result.append(PersonaListItem(
            id=row.id, name=row.name, age=age, gender=gender,
            occupation=occupation, core_tension=core_tension,
            realism_level=realism_level, enabled=bool(row.enabled),
        ))
    return result


@router.get("/personas/{persona_id}")
async def get_persona(
    persona_id: str,
    repos: RepositoryRegistry = Depends(get_repos),
) -> PersonaDetailResponse:
    """페르소나 카드 상세를 반환한다."""
    row = repos.ai_personas.get_by_id(persona_id)
    if not row:
        raise HTTPException(status_code=404, detail="페르소나를 찾을 수 없습니다")

    persona_data = _source_data(row)
    age, gender, occupation, core_tension, realism_level = _persona_metadata(row)

    return PersonaDetailResponse(
        id=row.id,
        name=row.name,
        age=age,
        gender=gender,
        occupation=occupation,
        core_tension=core_tension,
        realism_level=realism_level,
        enabled=bool(row.enabled),
        persona_json=persona_data,
        created_at="",
        updated_at="",
    )


@router.post("/personas/vibe-fill")
async def vibe_fill(
    body: VibeFillRequest,
    vibe_fill_service: Any = Depends(get_vibe_fill_service),
    profile_service: ProfileService = Depends(get_profile_service),
) -> PersonaSummaryResponse:
    """바이브 텍스트로 9섹션 페르소나를 자동 생성한다.

    [v1.0.0 Phase 6] VibeFillService를 호출하여 실제 AI가 캐릭터를 생성하고,
    결과를 canonical AIPersona에 저장하고 9섹션 원문 JSON을 함께 보존한다.
    """

    # AI를 호출하여 페르소나 생성
    result = await vibe_fill_service.generate_persona(
        vibe_text=body.vibe_text,
        provider_profile_id=body.provider_profile_id,
        model_id=body.model_id,
    )

    if not result.success:
        raise HTTPException(status_code=422, detail=f"페르소나 생성 실패: {result.error}")

    # 생성된 데이터에서 메타데이터 추출
    data = result.persona_data
    gen_summary = data.get("generation_summary", {})
    fixed_canon = data.get("fixed_canon", {})
    identity = fixed_canon.get("identity", {})

    name = identity.get("name", "이름 없음")
    age = identity.get("age", "")
    gender = identity.get("gender", "")
    occupation = identity.get("occupation", "")
    core_tension = gen_summary.get("core_tension", "")
    interpretation = gen_summary.get("interpretation", "")
    realism_level = gen_summary.get("realism_level", "grounded")

    fixed_appearance = fixed_canon.get("appearance", {})
    fixed_living = fixed_canon.get("living", {})
    fixed_skills = fixed_canon.get("skills", {})
    core_dynamic = data.get("core_dynamic", {})
    social_model = data.get("social_model", {})
    habits = data.get("habits", {})
    row = profile_service.save_ai_persona(
        name=name,
        role_name=str(occupation or name),
        personality=_json_text(core_dynamic) or str(core_tension or "캐릭터 설정"),
        speaking_style=_json_text(habits.get("speech")) or _json_text(fixed_appearance.get("voice")) or "자연스러운 말투",
        goals=_json_text(core_dynamic.get("core_wants")),
        restrictions=_json_text(data.get("response_rules")),
        age=str(age),
        gender=str(gender),
        appearance=_json_text(fixed_appearance),
        backstory=_json_text(fixed_living),
        relationships=_json_text(social_model),
        skills=_json_text(fixed_skills.get("main_skills") or fixed_skills),
        interests=_json_text(fixed_skills.get("hobbies")),
        weaknesses=_json_text(core_dynamic.get("core_fears") or fixed_skills.get("weak_areas")),
        source_persona_json=json.dumps(data, ensure_ascii=False),
    )
    logger.info("canonical AIPersona 저장: %s (%s)", name, row.id)

    return PersonaSummaryResponse(
        id=row.id,
        name=name,
        age=str(age),
        gender=str(gender),
        occupation=str(occupation),
        core_tension=str(core_tension),
        interpretation=str(interpretation),
        realism_level=str(realism_level),
    )


@router.delete("/personas/{persona_id}")
async def delete_persona(
    persona_id: str,
    profile_service: ProfileService = Depends(get_profile_service),
) -> dict[str, bool]:
    """페르소나를 삭제한다."""
    try:
        ok = profile_service.delete_ai_persona(persona_id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if not ok:
        raise HTTPException(status_code=404, detail="페르소나를 찾을 수 없습니다")
    return {"deleted": True}


# ━━━ 페르소나 수동 편집 ━━━

class PersonaUpdateRequest(BaseModel):
    """[v1.1.0] 페르소나 수정 요청 — 이름, persona_json, 활성 상태를 수정한다."""
    name: str = Field(min_length=1, max_length=80)
    persona_json: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True

    @model_validator(mode="after")
    def validate_source_size(self) -> "PersonaUpdateRequest":
        size = len(json.dumps(self.persona_json, ensure_ascii=False).encode("utf-8"))
        if size > 256 * 1024:
            raise ValueError("persona_json은 UTF-8 256 KiB를 초과할 수 없습니다.")
        return self


@router.put("/personas/{persona_id}")
async def update_persona(
    persona_id: str, body: PersonaUpdateRequest,
    repos: RepositoryRegistry = Depends(get_repos),
    profile_service: ProfileService = Depends(get_profile_service),
) -> PersonaDetailResponse:
    """[v1.1.0] canonical AIPersona와 원문 페르소나 JSON을 수정한다.

    name, persona_json, enabled 필드를 갱신한다.
    persona_json 내부의 generation_summary, fixed_canon 등 메타데이터도 함께 갱신한다.
    """
    existing = repos.ai_personas.get_by_id(persona_id)
    if not existing:
        raise HTTPException(status_code=404, detail="페르소나를 찾을 수 없습니다")

    # persona_json에서 메타데이터 추출
    data = body.persona_json
    gen_summary = data.get("generation_summary", {})
    fixed_canon = data.get("fixed_canon", {})
    identity = fixed_canon.get("identity", {})
    fixed_appearance = fixed_canon.get("appearance", {})
    fixed_living = fixed_canon.get("living", {})
    fixed_skills = fixed_canon.get("skills", {})
    core_dynamic = data.get("core_dynamic", {})
    social_model = data.get("social_model", {})
    habits = data.get("habits", {})

    saved = profile_service.save_ai_persona(
        name=body.name,
        role_name=str(identity.get("occupation", existing.role_name)),
        personality=_json_text(core_dynamic) or existing.personality,
        speaking_style=(
            _json_text(habits.get("speech"))
            or _json_text(fixed_appearance.get("voice"))
            or existing.speaking_style
        ),
        goals=_json_text(core_dynamic.get("core_wants")) or existing.goals,
        restrictions=_json_text(data.get("response_rules")) or existing.restrictions,
        enabled=body.enabled,
        existing_id=existing.id,
        age=str(identity.get("age", existing.age)),
        gender=str(identity.get("gender", existing.gender)),
        appearance=_json_text(fixed_appearance) or existing.appearance,
        backstory=_json_text(fixed_living) or existing.backstory,
        relationships=_json_text(social_model) or existing.relationships,
        skills=_json_text(fixed_skills.get("main_skills") or fixed_skills) or existing.skills,
        interests=_json_text(fixed_skills.get("hobbies")) or existing.interests,
        weaknesses=(
            _json_text(core_dynamic.get("core_fears") or fixed_skills.get("weak_areas"))
            or existing.weaknesses
        ),
        source_persona_json=json.dumps(data, ensure_ascii=False),
    )
    logger.info("페르소나 수정: %s (%s)", saved.name, saved.id)

    try:
        persona_data = json.loads(saved.source_persona_json)
    except (json.JSONDecodeError, TypeError):
        persona_data = {}

    return PersonaDetailResponse(
        id=saved.id,
        name=saved.name,
        age=saved.age,
        gender=saved.gender,
        occupation=saved.role_name,
        core_tension=str(gen_summary.get("core_tension", "")),
        realism_level=str(gen_summary.get("realism_level", "grounded")),
        enabled=bool(saved.enabled),
        persona_json=persona_data,
        created_at="",
        updated_at="",
    )
