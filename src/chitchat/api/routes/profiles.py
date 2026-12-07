# src/chitchat/api/routes/profiles.py
# [v1.0.0] ModelProfile, ChatProfile, Lorebook, Worldbook CRUD REST API
#
# ProfileService의 CRUD 메서드를 REST 엔드포인트로 노출한다.
# Provider/Persona와 함께 채팅 세션 생성 워크플로우를 완성하는 핵심 라우트.

from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from chitchat.api.dependencies import get_profile_service, get_vibe_fill_service
from chitchat.services.profile_service import ProfileService
from pydantic import BaseModel, Field, field_validator, model_validator
from chitchat.domain.profiles import (
    LORE_CONTENT_MAX_LEN,
    LORE_CONTENT_MIN_LEN,
    LORE_KEY_MAX_LEN,
    LORE_KEYS_MAX_COUNT,
    LORE_KEYS_MIN_COUNT,
    normalize_lore_activation_keys,
    validate_lore_content,
)
from chitchat.domain.provider_contracts import ModelGenerationSettings
from chitchat.domain.prompt_order import normalize_prompt_order
from chitchat.domain.vibe_fill import (
    MAX_WORLD_BATCH_ENTRIES,
    parse_lore_response,
    parse_world_response,
)
from chitchat.services.vibe_fill_service import VibeReferenceValidationError

logger = logging.getLogger(__name__)

router = APIRouter()


# --- 요청/응답 스키마 ---

# ModelProfile
class ModelProfileCreateRequest(BaseModel):
    """ModelProfile 생성/수정 요청."""
    name: str = Field(min_length=1, max_length=80)
    provider_profile_id: str
    model_id: str
    settings_json: str = Field(default="{}")

    @field_validator("settings_json")
    @classmethod
    def validate_settings_json(cls, v: str) -> str:
        # [v1.1.2] settings_json 검증 로직 추가 (DBG-F001):
        # JSON 유효성 검사 및 ModelGenerationSettings 스키마 검증
        try:
            data = json.loads(v)
        except json.JSONDecodeError as e:
            raise ValueError(f"유효하지 않은 JSON 형식입니다: {e}")

        try:
            ModelGenerationSettings.model_validate(data)
        except Exception as e:
            raise ValueError(f"모델 설정 필드 또는 값 검증 실패: {e}")

        return v


class ModelProfileResponse(BaseModel):
    """ModelProfile 응답."""
    id: str
    name: str
    provider_profile_id: str
    model_id: str
    settings_json: str
    created_at: str
    updated_at: str


# ChatProfile
class ChatProfileCreateRequest(BaseModel):
    """ChatProfile 생성/수정 요청. (FD-09: lorebook_ids/worldbook_ids 중복 차단 및 상한 10개 통일)"""
    name: str = Field(min_length=1, max_length=80)
    model_profile_id: str
    ai_persona_ids: list[str] = Field(default_factory=list, min_length=1, max_length=5)
    lorebook_ids: list[str] = Field(default_factory=list, max_length=10)
    worldbook_ids: list[str] = Field(default_factory=list, max_length=10)
    prompt_order_json: str = Field(default="[]")
    system_base: str = Field(default="", max_length=16_384)

    @field_validator("lorebook_ids", "worldbook_ids")
    @classmethod
    def validate_unique_book_ids(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("중복된 북 ID를 포함할 수 없습니다.")
        return value

    @field_validator("prompt_order_json")
    @classmethod
    def validate_prompt_order_json(cls, value: str) -> str:
        try:
            raw = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError("prompt_order_json은 유효한 JSON이어야 합니다.") from exc
        return json.dumps(normalize_prompt_order(raw), ensure_ascii=False)


class ChatProfileResponse(BaseModel):
    """ChatProfile 응답."""
    id: str
    name: str
    model_profile_id: str
    ai_persona_ids: list[str]
    lorebook_ids: list[str]
    worldbook_ids: list[str]
    prompt_order_json: str
    system_base: str
    created_at: str
    updated_at: str


# Lorebook / Worldbook
class BookCreateRequest(BaseModel):
    """Lorebook/Worldbook 생성 요청."""
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=4_000)


class BookResponse(BaseModel):
    """Lorebook/Worldbook 응답."""
    id: str
    name: str
    description: str


# LoreEntry
class LoreEntryCreateRequest(BaseModel):
    """LoreEntry 생성 요청. (FD-03 / CRIT-04: 읽기 LoreEntryData와 단일 진실원 제약 공유)"""
    title: str = Field(min_length=1, max_length=120)
    activation_keys: list[str] = Field(
        default_factory=list,
        min_length=LORE_KEYS_MIN_COUNT,
        max_length=LORE_KEYS_MAX_COUNT,
    )
    content: str = Field(min_length=LORE_CONTENT_MIN_LEN, max_length=LORE_CONTENT_MAX_LEN)
    priority: int = Field(default=100, ge=0, le=1000)
    enabled: bool = True

    @model_validator(mode="after")
    def validate_bytes(self) -> "LoreEntryCreateRequest":
        validate_lore_content(self.content)
        self.activation_keys = normalize_lore_activation_keys(
            self.activation_keys, max_key_len=LORE_KEY_MAX_LEN,
        )
        return self


class LoreEntryResponse(BaseModel):
    """LoreEntry 응답."""
    id: str
    lorebook_id: str
    title: str
    activation_keys: list[str]
    content: str
    priority: int
    enabled: bool


# WorldEntry
class WorldEntryCreateRequest(BaseModel):
    """WorldEntry 생성 요청. (FD-03 / HIGH-11: category 연결)"""
    title: str = Field(min_length=1, max_length=120)
    category: str = Field(default="", max_length=64)
    content: str = Field(default="", max_length=16_384)
    priority: int = Field(default=100, ge=0, le=1000)
    enabled: bool = True

    @field_validator("category", mode="before")
    @classmethod
    def normalize_category(cls, value: object) -> str:
        if value is None:
            return ""
        return str(value).strip()

    @model_validator(mode="after")
    def validate_bytes(self) -> "WorldEntryCreateRequest":
        if len(self.content.encode("utf-8")) > 16 * 1024:
            raise ValueError("content는 UTF-8 16 KiB를 초과할 수 없습니다.")
        return self


class WorldEntryUpdateRequest(BaseModel):
    """WorldEntry 수정 요청. category 미전달 시 기존 값을 보존한다."""
    title: str = Field(min_length=1, max_length=120)
    category: str | None = Field(default=None, max_length=64)
    content: str = Field(default="", max_length=16_384)
    priority: int = Field(default=100, ge=0, le=1000)
    enabled: bool = True

    @field_validator("category", mode="before")
    @classmethod
    def normalize_category(cls, value: object) -> str | None:
        if value is None:
            return None
        return str(value).strip()

    @model_validator(mode="after")
    def validate_bytes(self) -> "WorldEntryUpdateRequest":
        if len(self.content.encode("utf-8")) > 16 * 1024:
            raise ValueError("content는 UTF-8 16 KiB를 초과할 수 없습니다.")
        return self


class WorldEntryResponse(BaseModel):
    """WorldEntry 응답."""
    id: str
    worldbook_id: str
    title: str
    category: str = ""
    content: str
    priority: int
    enabled: bool



# ━━━ UserPersona ━━━

class UserPersonaCreateRequest(BaseModel):
    """UserPersona 생성/수정 요청. (FD-09: enabled 노출)"""
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=4_000)
    speaking_style: str = Field(default="", max_length=2_000)
    boundaries: str = Field(default="", max_length=4_000)
    enabled: bool = True

    @model_validator(mode="after")
    def validate_bytes(self) -> "UserPersonaCreateRequest":
        total = sum(len(value.encode("utf-8")) for value in (
            self.name, self.description, self.speaking_style, self.boundaries,
        ))
        if total > 16 * 1024:
            raise ValueError("UserPersona payload는 UTF-8 16 KiB를 초과할 수 없습니다.")
        return self


class UserPersonaResponse(BaseModel):
    """UserPersona 응답."""
    id: str
    name: str
    description: str
    speaking_style: str
    boundaries: str
    enabled: bool


@router.get("/user-personas")
async def list_user_personas(
    svc: ProfileService = Depends(get_profile_service),
) -> list[UserPersonaResponse]:
    """모든 UserPersona를 반환한다."""
    rows = svc.get_all_user_personas()
    return [
        UserPersonaResponse(
            id=r.id, name=r.name, description=r.description,
            speaking_style=r.speaking_style, boundaries=r.boundaries,
            enabled=bool(r.enabled),
        )
        for r in rows
    ]


@router.post("/user-personas", status_code=201)
async def create_user_persona(
    body: UserPersonaCreateRequest,
    svc: ProfileService = Depends(get_profile_service),
) -> UserPersonaResponse:
    """새 UserPersona를 생성한다."""
    row = svc.save_user_persona(
        name=body.name, description=body.description,
        speaking_style=body.speaking_style, boundaries=body.boundaries,
        enabled=body.enabled,
    )
    return UserPersonaResponse(
        id=row.id, name=row.name, description=row.description,
        speaking_style=row.speaking_style, boundaries=row.boundaries,
        enabled=bool(row.enabled),
    )


@router.put("/user-personas/{persona_id}")
async def update_user_persona(
    persona_id: str, body: UserPersonaCreateRequest,
    svc: ProfileService = Depends(get_profile_service),
) -> UserPersonaResponse:
    if svc.get_user_persona(persona_id) is None:
        raise HTTPException(status_code=404, detail="UserPersona를 찾을 수 없습니다")
    row = svc.save_user_persona(
        name=body.name, description=body.description,
        speaking_style=body.speaking_style, boundaries=body.boundaries,
        enabled=body.enabled,
        existing_id=persona_id,
    )
    return UserPersonaResponse(
        id=row.id, name=row.name, description=row.description,
        speaking_style=row.speaking_style, boundaries=row.boundaries,
        enabled=bool(row.enabled),
    )


@router.delete("/user-personas/{persona_id}")
async def delete_user_persona(persona_id: str,
    svc: ProfileService = Depends(get_profile_service),
) -> dict[str, bool]:
    """[v1.0.0] UserPersona를 삭제한다. 참조 중이면 409 반환."""
    try:
        ok = svc.delete_user_persona(persona_id)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    if not ok:
        raise HTTPException(status_code=404, detail="UserPersona를 찾을 수 없습니다")
    return {"deleted": True}


# ━━━ ModelProfile ━━━

@router.get("/model-profiles")
async def list_model_profiles(
    svc: ProfileService = Depends(get_profile_service),
) -> list[ModelProfileResponse]:
    """모든 ModelProfile을 반환한다."""
    rows = svc.get_all_model_profiles()
    return [
        ModelProfileResponse(
            id=r.id, name=r.name,
            provider_profile_id=r.provider_profile_id,
            model_id=r.model_id,
            settings_json=r.settings_json,
            created_at=r.created_at, updated_at=r.updated_at,
        )
        for r in rows
    ]


@router.post("/model-profiles", status_code=201)
async def create_model_profile(
    body: ModelProfileCreateRequest,
    svc: ProfileService = Depends(get_profile_service),
) -> ModelProfileResponse:
    """새 ModelProfile을 생성한다."""
    row = svc.save_model_profile(
        name=body.name,
        provider_profile_id=body.provider_profile_id,
        model_id=body.model_id,
        settings_json=body.settings_json,
    )
    return ModelProfileResponse(
        id=row.id, name=row.name,
        provider_profile_id=row.provider_profile_id,
        model_id=row.model_id,
        settings_json=row.settings_json,
        created_at=row.created_at, updated_at=row.updated_at,
    )


@router.put("/model-profiles/{profile_id}")
async def update_model_profile(
    profile_id: str, body: ModelProfileCreateRequest,
    svc: ProfileService = Depends(get_profile_service),
) -> ModelProfileResponse:
    """ModelProfile을 수정한다."""
    existing = svc.get_model_profile(profile_id)
    if not existing:
        raise HTTPException(status_code=404, detail="ModelProfile을 찾을 수 없습니다")
    row = svc.save_model_profile(
        name=body.name,
        provider_profile_id=body.provider_profile_id,
        model_id=body.model_id,
        settings_json=body.settings_json,
        existing_id=profile_id,
    )
    return ModelProfileResponse(
        id=row.id, name=row.name,
        provider_profile_id=row.provider_profile_id,
        model_id=row.model_id,
        settings_json=row.settings_json,
        created_at=row.created_at, updated_at=row.updated_at,
    )


@router.delete("/model-profiles/{profile_id}")
async def delete_model_profile(
    profile_id: str,
    svc: ProfileService = Depends(get_profile_service),
) -> dict[str, bool]:
    """[v1.0.0] ModelProfile을 삭제한다. 참조 중이면 409 반환."""
    try:
        ok = svc.delete_model_profile(profile_id)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    if not ok:
        raise HTTPException(status_code=404, detail="ModelProfile을 찾을 수 없습니다")
    return {"deleted": True}


# ━━━ ChatProfile ━━━

@router.get("/chat-profiles")
async def list_chat_profiles(
    svc: ProfileService = Depends(get_profile_service),
) -> list[ChatProfileResponse]:
    """모든 ChatProfile을 반환한다."""
    rows = svc.get_all_chat_profiles()
    return [
        ChatProfileResponse(
            id=r.id, name=r.name,
            model_profile_id=r.model_profile_id,
            ai_persona_ids=json.loads(r.ai_persona_ids_json),
            lorebook_ids=json.loads(r.lorebook_ids_json),
            worldbook_ids=json.loads(r.worldbook_ids_json),
            prompt_order_json=r.prompt_order_json,
            system_base=r.system_base,
            created_at=r.created_at, updated_at=r.updated_at,
        )
        for r in rows
    ]


@router.post("/chat-profiles", status_code=201)
async def create_chat_profile(
    body: ChatProfileCreateRequest,
    svc: ProfileService = Depends(get_profile_service),
) -> ChatProfileResponse:
    """새 ChatProfile을 생성한다."""
    row = svc.save_chat_profile(
        name=body.name,
        model_profile_id=body.model_profile_id,
        ai_persona_ids=body.ai_persona_ids,
        lorebook_ids=body.lorebook_ids,
        worldbook_ids=body.worldbook_ids,
        prompt_order_json=body.prompt_order_json,
        system_base=body.system_base,
    )
    return ChatProfileResponse(
        id=row.id, name=row.name,
        model_profile_id=row.model_profile_id,
        ai_persona_ids=json.loads(row.ai_persona_ids_json),
        lorebook_ids=json.loads(row.lorebook_ids_json),
        worldbook_ids=json.loads(row.worldbook_ids_json),
        prompt_order_json=row.prompt_order_json,
        system_base=row.system_base,
        created_at=row.created_at, updated_at=row.updated_at,
    )


@router.put("/chat-profiles/{profile_id}")
async def update_chat_profile(
    profile_id: str, body: ChatProfileCreateRequest,
    svc: ProfileService = Depends(get_profile_service),
) -> ChatProfileResponse:
    """ChatProfile을 수정한다."""
    existing = svc.get_chat_profile(profile_id)
    if not existing:
        raise HTTPException(status_code=404, detail="ChatProfile을 찾을 수 없습니다")
    row = svc.save_chat_profile(
        name=body.name,
        model_profile_id=body.model_profile_id,
        ai_persona_ids=body.ai_persona_ids,
        lorebook_ids=body.lorebook_ids,
        worldbook_ids=body.worldbook_ids,
        prompt_order_json=body.prompt_order_json,
        system_base=body.system_base,
        existing_id=profile_id,
    )
    return ChatProfileResponse(
        id=row.id, name=row.name,
        model_profile_id=row.model_profile_id,
        ai_persona_ids=json.loads(row.ai_persona_ids_json),
        lorebook_ids=json.loads(row.lorebook_ids_json),
        worldbook_ids=json.loads(row.worldbook_ids_json),
        prompt_order_json=row.prompt_order_json,
        system_base=row.system_base,
        created_at=row.created_at, updated_at=row.updated_at,
    )


@router.delete("/chat-profiles/{profile_id}")
async def delete_chat_profile(
    profile_id: str,
    svc: ProfileService = Depends(get_profile_service),
) -> dict[str, bool]:
    """[v1.0.0] ChatProfile을 삭제한다. 참조 중이면 409 반환."""
    try:
        ok = svc.delete_chat_profile(profile_id)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    if not ok:
        raise HTTPException(status_code=404, detail="ChatProfile을 찾을 수 없습니다")
    return {"deleted": True}


# ━━━ Lorebook ━━━

@router.get("/lorebooks")
async def list_lorebooks(
    svc: ProfileService = Depends(get_profile_service),
) -> list[BookResponse]:
    """모든 Lorebook을 반환한다."""
    rows = svc.get_all_lorebooks()
    return [
        BookResponse(id=r.id, name=r.name, description=r.description)
        for r in rows
    ]


@router.post("/lorebooks", status_code=201)
async def create_lorebook(
    body: BookCreateRequest,
    svc: ProfileService = Depends(get_profile_service),
) -> BookResponse:
    """새 Lorebook을 생성한다."""
    row = svc.save_lorebook(name=body.name, description=body.description)
    return BookResponse(id=row.id, name=row.name, description=row.description)


@router.put("/lorebooks/{lorebook_id}")
async def update_lorebook(
    lorebook_id: str, body: BookCreateRequest,
    svc: ProfileService = Depends(get_profile_service),
) -> BookResponse:
    """FD-09: Lorebook 메타데이터(이름/설명)를 수정한다."""
    if svc.get_lorebook(lorebook_id) is None:
        raise HTTPException(status_code=404, detail="Lorebook을 찾을 수 없습니다")
    row = svc.save_lorebook(
        name=body.name, description=body.description, existing_id=lorebook_id,
    )
    return BookResponse(id=row.id, name=row.name, description=row.description)


@router.delete("/lorebooks/{lorebook_id}")
async def delete_lorebook(lorebook_id: str,
    svc: ProfileService = Depends(get_profile_service),
) -> dict[str, bool]:
    """[v1.0.0] Lorebook을 삭제한다. 참조 중이면 409 반환."""
    try:
        ok = svc.delete_lorebook(lorebook_id)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    if not ok:
        raise HTTPException(status_code=404, detail="Lorebook을 찾을 수 없습니다")
    return {"deleted": True}


@router.get("/lorebooks/{lorebook_id}/entries")
async def list_lore_entries(lorebook_id: str,
    svc: ProfileService = Depends(get_profile_service),
) -> list[LoreEntryResponse]:
    """Lorebook의 LoreEntry 목록을 반환한다."""
    rows = svc.get_lore_entries(lorebook_id)
    return [
        LoreEntryResponse(
            id=r.id, lorebook_id=r.lorebook_id, title=r.title,
            activation_keys=json.loads(r.activation_keys_json),
            content=r.content, priority=r.priority,
            enabled=bool(r.enabled),
        )
        for r in rows
    ]


@router.post("/lorebooks/{lorebook_id}/entries", status_code=201)
async def create_lore_entry(
    lorebook_id: str, body: LoreEntryCreateRequest,
    svc: ProfileService = Depends(get_profile_service),
) -> LoreEntryResponse:
    """LoreEntry를 추가한다."""
    row = svc.save_lore_entry(
        lorebook_id=lorebook_id,
        title=body.title,
        activation_keys=body.activation_keys,
        content=body.content,
        priority=body.priority,
        enabled=body.enabled,
    )
    return LoreEntryResponse(
        id=row.id, lorebook_id=row.lorebook_id, title=row.title,
        activation_keys=json.loads(row.activation_keys_json),
        content=row.content, priority=row.priority,
        enabled=bool(row.enabled),
    )


@router.delete("/lore-entries/{entry_id}")
async def delete_lore_entry(entry_id: str,
    svc: ProfileService = Depends(get_profile_service),
) -> dict[str, bool]:
    """LoreEntry를 삭제한다."""
    ok = svc.delete_lore_entry(entry_id)
    if not ok:
        raise HTTPException(status_code=404, detail="LoreEntry를 찾을 수 없습니다")
    return {"deleted": True}


@router.get("/lorebooks/entries/{entry_id}")
async def get_lore_entry(entry_id: str,
    svc: ProfileService = Depends(get_profile_service),
) -> LoreEntryResponse:
    """[v1.1.2] 개별 LoreEntry를 반환한다.

    이벤트 위임에서 entry ID로 편집 모달 데이터를 가져올 때 사용한다.
    """
    row = svc._repos.lore_entries.get_by_id(entry_id)
    if not row:
        raise HTTPException(status_code=404, detail="LoreEntry를 찾을 수 없습니다")
    return LoreEntryResponse(
        id=row.id, lorebook_id=row.lorebook_id, title=row.title,
        activation_keys=json.loads(row.activation_keys_json),
        content=row.content, priority=row.priority,
        enabled=bool(row.enabled),
    )


# ━━━ Worldbook ━━━

@router.get("/worldbooks")
async def list_worldbooks(
    svc: ProfileService = Depends(get_profile_service),
) -> list[BookResponse]:
    """모든 Worldbook을 반환한다."""
    rows = svc.get_all_worldbooks()
    return [
        BookResponse(id=r.id, name=r.name, description=r.description)
        for r in rows
    ]


@router.post("/worldbooks", status_code=201)
async def create_worldbook(
    body: BookCreateRequest,
    svc: ProfileService = Depends(get_profile_service),
) -> BookResponse:
    """새 Worldbook을 생성한다."""
    row = svc.save_worldbook(name=body.name, description=body.description)
    return BookResponse(id=row.id, name=row.name, description=row.description)


@router.put("/worldbooks/{worldbook_id}")
async def update_worldbook(
    worldbook_id: str, body: BookCreateRequest,
    svc: ProfileService = Depends(get_profile_service),
) -> BookResponse:
    """FD-09: Worldbook 메타데이터(이름/설명)를 수정한다."""
    if svc.get_worldbook(worldbook_id) is None:
        raise HTTPException(status_code=404, detail="Worldbook을 찾을 수 없습니다")
    row = svc.save_worldbook(
        name=body.name, description=body.description, existing_id=worldbook_id,
    )
    return BookResponse(id=row.id, name=row.name, description=row.description)


@router.delete("/worldbooks/{worldbook_id}")
async def delete_worldbook(worldbook_id: str,
    svc: ProfileService = Depends(get_profile_service),
) -> dict[str, bool]:
    """[v1.0.0] Worldbook을 삭제한다. 참조 중이면 409 반환."""
    try:
        ok = svc.delete_worldbook(worldbook_id)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    if not ok:
        raise HTTPException(status_code=404, detail="Worldbook을 찾을 수 없습니다")
    return {"deleted": True}


@router.get("/worldbooks/{worldbook_id}/entries")
async def list_world_entries(worldbook_id: str,
    svc: ProfileService = Depends(get_profile_service),
) -> list[WorldEntryResponse]:
    """Worldbook의 WorldEntry 목록을 반환한다."""
    rows = svc.get_world_entries(worldbook_id)
    return [
        WorldEntryResponse(
            id=r.id, worldbook_id=r.worldbook_id, title=r.title,
            category=r.category, content=r.content, priority=r.priority,
            enabled=bool(r.enabled),
        )
        for r in rows
    ]


@router.post("/worldbooks/{worldbook_id}/entries", status_code=201)
async def create_world_entry(
    worldbook_id: str, body: WorldEntryCreateRequest,
    svc: ProfileService = Depends(get_profile_service),
) -> WorldEntryResponse:
    """WorldEntry를 추가한다."""
    row = svc.save_world_entry(
        worldbook_id=worldbook_id,
        title=body.title,
        content=body.content,
        category=body.category,
        priority=body.priority,
        enabled=body.enabled,
    )
    return WorldEntryResponse(
        id=row.id, worldbook_id=row.worldbook_id, title=row.title,
        category=row.category, content=row.content, priority=row.priority,
        enabled=bool(row.enabled),
    )


@router.delete("/world-entries/{entry_id}")
async def delete_world_entry(entry_id: str,
    svc: ProfileService = Depends(get_profile_service),
) -> dict[str, bool]:
    """WorldEntry를 삭제한다."""
    ok = svc.delete_world_entry(entry_id)
    if not ok:
        raise HTTPException(status_code=404, detail="WorldEntry를 찾을 수 없습니다")
    return {"deleted": True}


@router.get("/worldbooks/entries/{entry_id}")
async def get_world_entry(entry_id: str,
    svc: ProfileService = Depends(get_profile_service),
) -> WorldEntryResponse:
    """[v1.1.2] 개별 WorldEntry를 반환한다.

    이벤트 위임에서 entry ID로 편집 모달 데이터를 가져올 때 사용한다.
    """
    row = svc._repos.world_entries.get_by_id(entry_id)
    if not row:
        raise HTTPException(status_code=404, detail="WorldEntry를 찾을 수 없습니다")
    return WorldEntryResponse(
        id=row.id, worldbook_id=row.worldbook_id, title=row.title,
        category=row.category, content=row.content, priority=row.priority,
        enabled=bool(row.enabled),
    )


# ━━━ LoreEntry / WorldEntry PUT (수동 편집) ━━━


@router.put("/lore-entries/{entry_id}")
async def update_lore_entry(
    entry_id: str, body: LoreEntryCreateRequest,
    svc: ProfileService = Depends(get_profile_service),
) -> LoreEntryResponse:
    """[v1.1.0] LoreEntry를 수정한다.

    기존 entry_id를 유지하면서 내용을 갱신한다.
    """
    # 기존 엔트리가 존재하는지 확인
    existing = svc._repos.lore_entries.get_by_id(entry_id)
    if not existing:
        raise HTTPException(status_code=404, detail="LoreEntry를 찾을 수 없습니다")

    row = svc.save_lore_entry(
        lorebook_id=existing.lorebook_id,
        title=body.title,
        activation_keys=body.activation_keys,
        content=body.content,
        priority=body.priority,
        enabled=body.enabled,
        existing_id=entry_id,
    )
    return LoreEntryResponse(
        id=row.id, lorebook_id=row.lorebook_id, title=row.title,
        activation_keys=json.loads(row.activation_keys_json),
        content=row.content, priority=row.priority,
        enabled=bool(row.enabled),
    )


@router.put("/world-entries/{entry_id}")
async def update_world_entry(
    entry_id: str, body: WorldEntryUpdateRequest,
    svc: ProfileService = Depends(get_profile_service),
) -> WorldEntryResponse:
    """[v1.1.0] WorldEntry를 수정한다.

    기존 entry_id를 유지하면서 내용을 갱신한다.
    """
    existing = svc._repos.world_entries.get_by_id(entry_id)
    if not existing:
        raise HTTPException(status_code=404, detail="WorldEntry를 찾을 수 없습니다")

    row = svc.save_world_entry(
        worldbook_id=existing.worldbook_id,
        title=body.title,
        content=body.content,
        category=body.category if body.category is not None else existing.category,
        priority=body.priority,
        enabled=body.enabled,
        existing_id=entry_id,
    )
    return WorldEntryResponse(
        id=row.id, worldbook_id=row.worldbook_id, title=row.title,
        category=row.category, content=row.content, priority=row.priority,
        enabled=bool(row.enabled),
    )


# ━━━ Lorebook / Worldbook Vibe Fill (AI 자동 생성) ━━━


class LoreVibeFillRequest(BaseModel):
    """[v1.1.0] 로어북 Vibe Fill 요청 — 캐릭터 참조 + 바이브로 엔트리 AI 생성."""
    vibe_text: str = Field(min_length=2, max_length=2000)
    persona_ids: list[str] = Field(default_factory=list, max_length=5)
    provider_profile_id: str
    model_id: str
    output_language: str | None = Field(default=None, pattern="^(ko|en)$")


class WorldVibeFillRequest(BaseModel):
    """[v1.1.0] 월드북 Vibe Fill 요청 — 캐릭터/로어북 참조 + 바이브로 엔트리 AI 생성."""
    vibe_text: str = Field(min_length=2, max_length=2000)
    persona_ids: list[str] = Field(default_factory=list, max_length=5)
    lorebook_ids: list[str] = Field(default_factory=list, max_length=5)
    category_keys: list[str] = Field(default_factory=list, max_length=10)
    provider_profile_id: str
    model_id: str
    output_language: str | None = Field(default=None, pattern="^(ko|en)$")


class VibeDraftResponse(BaseModel):
    status: str
    entries: list[dict[str, Any]]
    error: str | None = None


class LoreBatchSaveRequest(BaseModel):
    request_id: str = Field(min_length=8, max_length=80)
    entries: list[dict[str, Any]] = Field(min_length=1, max_length=10)

    @model_validator(mode="after")
    def validate_entries(self) -> "LoreBatchSaveRequest":
        parsed = parse_lore_response(json.dumps(self.entries, ensure_ascii=False))
        if not parsed.success:
            raise ValueError(parsed.error)
        self.entries = parsed.entries
        return self


class WorldBatchSaveRequest(BaseModel):
    request_id: str = Field(min_length=8, max_length=80)
    entries: list[dict[str, Any]] = Field(min_length=1, max_length=MAX_WORLD_BATCH_ENTRIES)

    @model_validator(mode="after")
    def validate_entries(self) -> "WorldBatchSaveRequest":
        parsed = parse_world_response(json.dumps(self.entries, ensure_ascii=False))
        if not parsed.success:
            raise ValueError(parsed.error)
        self.entries = parsed.entries
        return self


@router.post("/lorebooks/{lorebook_id}/vibe-fill")
async def lore_vibe_fill(
    lorebook_id: str, body: LoreVibeFillRequest,
    svc: ProfileService = Depends(get_profile_service),
    vibe_svc: Any = Depends(get_vibe_fill_service),
) -> VibeDraftResponse:
    """AI가 생성한 strict Lore draft를 저장 없이 반환한다."""

    # 대상 로어북 존재 확인
    lb = svc.get_lorebook(lorebook_id)
    if not lb:
        raise HTTPException(status_code=404, detail="Lorebook을 찾을 수 없습니다")

    # AI 생성
    try:
        result = await vibe_svc.generate_lore_entries(
            vibe_text=body.vibe_text,
            lorebook_id=lorebook_id,
            provider_profile_id=body.provider_profile_id,
            model_id=body.model_id,
            persona_ids=body.persona_ids or None,
            output_language=body.output_language,
        )
    except VibeReferenceValidationError as exc:
        logger.info("Lore Vibe 참조 검증 실패: %s", type(exc).__name__)
        raise HTTPException(
            status_code=422, detail="선택한 참조가 유효하지 않습니다.",
        ) from exc

    if not result.success:
        raise HTTPException(status_code=422, detail=f"로어 엔트리 생성 실패: {result.error}")

    return VibeDraftResponse(status="complete", entries=result.entries)


@router.post("/lorebooks/{lorebook_id}/vibe-fill/approve")
async def approve_lore_vibe_fill(
    lorebook_id: str, body: LoreBatchSaveRequest,
    svc: ProfileService = Depends(get_profile_service),
) -> list[LoreEntryResponse]:
    rows = svc.save_lore_entries_batch(lorebook_id, body.entries, body.request_id)
    return [LoreEntryResponse(
        id=row.id, lorebook_id=row.lorebook_id, title=row.title,
        activation_keys=json.loads(row.activation_keys_json), content=row.content,
        priority=row.priority, enabled=bool(row.enabled),
    ) for row in rows]


@router.post("/worldbooks/{worldbook_id}/vibe-fill")
async def world_vibe_fill(
    worldbook_id: str, body: WorldVibeFillRequest,
    svc: ProfileService = Depends(get_profile_service),
    vibe_svc: Any = Depends(get_vibe_fill_service),
) -> VibeDraftResponse:
    """AI가 생성한 complete strict World draft를 저장 없이 반환한다."""

    # 대상 월드북 존재 확인
    wb = svc.get_worldbook(worldbook_id)
    if not wb:
        raise HTTPException(status_code=404, detail="Worldbook을 찾을 수 없습니다")

    # 카테고리가 비어있으면 전체 카테고리 사용
    from chitchat.domain.vibe_fill import WORLD_CATEGORIES
    category_keys = body.category_keys or [c.key for c in WORLD_CATEGORIES]

    # AI 생성
    try:
        result = await vibe_svc.generate_world_entries(
            vibe_text=body.vibe_text,
            worldbook_id=worldbook_id,
            provider_profile_id=body.provider_profile_id,
            model_id=body.model_id,
            category_keys=category_keys,
            persona_ids=body.persona_ids or None,
            lorebook_ids=body.lorebook_ids or None,
            output_language=body.output_language,
        )
    except VibeReferenceValidationError as exc:
        logger.info("World Vibe 참조 검증 실패: %s", type(exc).__name__)
        raise HTTPException(
            status_code=422, detail="선택한 참조가 유효하지 않습니다.",
        ) from exc

    if not result.success:
        raise HTTPException(status_code=422, detail=f"월드 엔트리 생성 실패: {result.error}")

    return VibeDraftResponse(status="complete", entries=result.entries)


@router.post("/worldbooks/{worldbook_id}/vibe-fill/approve")
async def approve_world_vibe_fill(
    worldbook_id: str, body: WorldBatchSaveRequest,
    svc: ProfileService = Depends(get_profile_service),
) -> list[WorldEntryResponse]:
    rows = svc.save_world_entries_batch(worldbook_id, body.entries, body.request_id)
    return [WorldEntryResponse(
        id=row.id, worldbook_id=row.worldbook_id, title=row.title,
        category=row.category, content=row.content, priority=row.priority,
        enabled=bool(row.enabled),
    ) for row in rows]
