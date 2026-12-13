# src/chitchat/api/routes/providers.py
# [v1.0.0] Provider CRUD + 연결 테스트 + 모델 가져오기 REST API
#
# 기존 ProviderService를 REST endpoint로 노출한다.
# PySide6 UI → FastAPI REST API 전환의 핵심 라우트.

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from chitchat.api.dependencies import get_provider_service
from chitchat.domain.provider_contracts import ProviderKind
from chitchat.providers.base import ProviderApiError, ProviderConnectionError
from chitchat.secrets.key_store import KeyStoreError
from chitchat.services.provider_service import ProviderService

logger = logging.getLogger(__name__)

router = APIRouter()


# --- 요청/응답 스키마 ---

class ProviderCreateRequest(BaseModel):
    """Provider 생성/수정 요청. (PROV-H09: enabled 제어 포함)"""
    name: str = Field(min_length=1, max_length=80)
    provider_kind: ProviderKind
    api_key: str | None = None
    base_url: str | None = None
    timeout_seconds: int = Field(default=60, ge=5, le=300)
    enabled: bool = True


class ProviderResponse(BaseModel):
    """Provider 응답. (PROV-M06: 캐시 모델 수/최근 갱신 시각 포함)"""
    id: str
    name: str
    provider_kind: str
    base_url: str | None
    enabled: bool
    timeout_seconds: int
    has_api_key: bool
    cached_model_count: int = 0
    cache_fetched_at: str | None = None


class ModelCacheResponse(BaseModel):
    """모델 캐시 응답. (PROV-H04: 만료 여부·지원 파라미터·JSON·Thinking 메타 노출)"""
    model_id: str
    display_name: str
    context_window_tokens: int | None
    max_output_tokens: int | None
    supports_streaming: bool
    supports_system_prompt: bool
    supports_json_mode: bool = False
    supported_parameters: list[str] = Field(default_factory=list)
    fetched_at: str | None = None
    is_expired: bool = False
    is_thinking: bool = False


_MODEL_CACHE_TTL_SECONDS = 86400


def _compute_is_expired(fetched_at: str | None) -> bool:
    """모델 캐시가 24시간 TTL을 초과했는지 판정한다."""
    if not fetched_at:
        return True
    try:
        dt = datetime.fromisoformat(fetched_at.replace("Z", "+00:00"))
    except ValueError:
        return True
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - dt.astimezone(timezone.utc)).total_seconds() > _MODEL_CACHE_TTL_SECONDS


def _parse_supported_parameters(raw_json: str | None) -> list[str]:
    """supported_parameters_json 문자열을 안전한 문자열 리스트로 파싱한다."""
    if not raw_json:
        return []
    try:
        parsed = json.loads(raw_json)
    except (json.JSONDecodeError, TypeError):
        return []
    if not isinstance(parsed, list):
        return []
    return [str(p) for p in parsed if isinstance(p, str)]


def _parse_raw_dict(raw_json: str | None) -> dict[str, Any]:
    """raw_json 문자열을 안전한 딕셔너리로 파싱한다."""
    if not raw_json:
        return {}
    try:
        parsed = json.loads(raw_json)
    except (json.JSONDecodeError, TypeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _compute_is_thinking(model_id: str, raw: dict[str, Any] | None) -> bool:
    """PROV-H04: 모델이 Thinking/Reasoning 모델인지 판정한다."""
    if isinstance(raw, dict) and raw.get("thinking") is True:
        return True
    mid = model_id.casefold()
    if mid.startswith("models/"):
        mid = mid[len("models/"):]
    if mid.startswith(("gemini-2.5", "gemini-3")):
        return True
    return any(tag in mid for tag in ("/o1", "/o3", "/o4", "deepseek-r1", "qwq", "thinking"))


def _build_provider_response(
    row: Any,
    cache_stats: dict[str, tuple[int, str | None]],
) -> ProviderResponse:
    """ProviderProfileRow와 캐시 통계를 ProviderResponse로 조립한다."""
    count, fetched_at = cache_stats.get(row.id, (0, None))
    return ProviderResponse(
        id=row.id,
        name=row.name,
        provider_kind=row.provider_kind,
        base_url=row.base_url,
        enabled=bool(row.enabled),
        timeout_seconds=row.timeout_seconds,
        has_api_key=row.secret_ref is not None,
        cached_model_count=count,
        cache_fetched_at=fetched_at,
    )


# --- 엔드포인트 ---

@router.get("/providers")
async def list_providers(
    svc: ProviderService = Depends(get_provider_service),
) -> list[ProviderResponse]:
    """모든 Provider 프로필을 반환한다."""
    rows = svc.get_all_providers()
    stats = svc.get_provider_cache_stats()
    return [_build_provider_response(r, stats) for r in rows]


@router.post("/providers", status_code=201)
async def create_provider(
    body: ProviderCreateRequest,
    svc: ProviderService = Depends(get_provider_service),
) -> ProviderResponse:
    """새 Provider를 생성한다."""
    try:
        row = svc.save_provider(
            name=body.name,
            provider_kind=body.provider_kind,
            api_key=body.api_key,
            base_url=body.base_url,
            timeout_seconds=body.timeout_seconds,
            enabled=body.enabled,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except KeyStoreError as e:
        # [v1.1.3] 로컬 암호화 저장소 실패 시 명시적 안내
        raise HTTPException(
            status_code=422,
            detail=f"API Key 저장 실패: {e}. 앱 데이터 디렉토리의 secrets 폴더 권한과 파일 상태를 확인해주세요.",
        ) from e
    stats = svc.get_provider_cache_stats()
    return _build_provider_response(row, stats)


@router.put("/providers/{provider_id}")
async def update_provider(
    provider_id: str, body: ProviderCreateRequest,
    svc: ProviderService = Depends(get_provider_service),
) -> ProviderResponse:
    """프로바이더를 수정한다."""
    existing = svc.get_provider(provider_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Provider를 찾을 수 없습니다")
    try:
        row = svc.save_provider(
            name=body.name,
            provider_kind=body.provider_kind,
            api_key=body.api_key,
            base_url=body.base_url,
            timeout_seconds=body.timeout_seconds,
            existing_id=provider_id,
            enabled=body.enabled,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except KeyStoreError as e:
        # [v1.1.3] 로컬 암호화 저장소 실패 시 명시적 안내
        raise HTTPException(
            status_code=422,
            detail=f"API Key 저장 실패: {e}. 앱 데이터 디렉토리의 secrets 폴더 권한과 파일 상태를 확인해주세요.",
        ) from e
    stats = svc.get_provider_cache_stats()
    return _build_provider_response(row, stats)


@router.delete("/providers/{provider_id}")
async def delete_provider(
    provider_id: str,
    svc: ProviderService = Depends(get_provider_service),
) -> dict[str, bool]:
    """[v1.0.0] Provider를 삭제한다. 참조 중이면 409 반환."""
    try:
        ok = svc.delete_provider(provider_id)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    if not ok:
        raise HTTPException(status_code=404, detail="Provider를 찾을 수 없습니다")
    return {"deleted": True}


@router.post("/providers/{provider_id}/test")
async def test_connection(
    provider_id: str,
    svc: ProviderService = Depends(get_provider_service),
) -> dict[str, Any]:
    """Provider 연결을 테스트한다."""
    try:
        health = await svc.test_connection(provider_id)
    except KeyStoreError as e:
        raise HTTPException(
            status_code=422,
            detail=f"API Key 조회 실패: {e}. 앱 데이터 디렉토리의 secrets 폴더 권한과 파일 상태를 확인해주세요.",
        ) from e
    return {
        "ok": health.ok,
        "message": health.message,
        "provider_kind": health.provider_kind,
        "checked_at": health.checked_at_iso,
    }


_EMPTY_MODELS_GUIDANCE: dict[str, str] = {
    "gemini": "사용 가능한 Gemini 채팅 모델이 0건입니다. API Key 권한과 지역/프로젝트 제한을 확인하세요.",
    "openrouter": "가져온 OpenRouter 모델이 0건입니다. API Key와 네트워크 상태를 확인하세요.",
    "lm_studio": "LM Studio에서 로드된 모델이 0건입니다. LM Studio 앱에서 모델을 먼저 로드한 뒤 다시 시도하세요.",
}


@router.post("/providers/{provider_id}/fetch-models")
async def fetch_models(
    provider_id: str,
    response: Response,
    svc: ProviderService = Depends(get_provider_service),
) -> list[ModelCacheResponse]:
    """Provider의 모델 목록을 가져와 캐시에 저장한다. (PROV-C02: 정확한 HTTP 상태 매핑 + 0건 경고 헤더)"""
    try:
        caps = await svc.fetch_models(provider_id)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except KeyStoreError as e:
        raise HTTPException(
            status_code=422,
            detail=f"API Key 조회 실패: {e}. 앱 데이터 디렉토리의 secrets 폴더 권한과 파일 상태를 확인해주세요.",
        ) from e
    except ProviderConnectionError as e:
        status_code = 401 if "API Key" in str(e) else 502
        raise HTTPException(status_code=status_code, detail=str(e)) from e
    except ProviderApiError as e:
        mapped_status = e.status_code if e.status_code in {400, 401, 402, 403, 404, 429} else 502
        raise HTTPException(status_code=mapped_status, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e

    if not caps:
        provider = svc.get_provider(provider_id)
        kind = provider.provider_kind if provider else ""
        warning_msg = _EMPTY_MODELS_GUIDANCE.get(
            kind, "가져온 모델이 0건입니다. 공급자 설정과 연결 상태를 확인하세요.",
        )
        # HTTP 헤더는 latin-1 제약이 있으므로 URL-percent 인코딩된 UTF-8 + ASCII 경고 코드로 전달
        response.headers["X-Chitchat-Warning-Code"] = "NO_MODELS_FOUND"
        response.headers["X-Chitchat-Warning"] = quote(warning_msg, safe="")

    cached_rows = svc.get_cached_models(provider_id)
    cached_by_id = {r.model_id: r for r in cached_rows} if isinstance(cached_rows, list) else {}
    fallback_now = datetime.now(timezone.utc).isoformat()
    return [
        ModelCacheResponse(
            model_id=c.model_id,
            display_name=c.display_name,
            context_window_tokens=c.context_window_tokens,
            max_output_tokens=c.max_output_tokens,
            supports_streaming=c.supports_streaming,
            supports_system_prompt=c.supports_system_prompt,
            supports_json_mode=bool(c.supports_json_mode),
            supported_parameters=sorted(c.supported_parameters),
            fetched_at=(
                cached_by_id[c.model_id].fetched_at
                if c.model_id in cached_by_id
                else fallback_now
            ),
            is_expired=False,
            is_thinking=_compute_is_thinking(
                c.model_id, c.raw if isinstance(c.raw, dict) else None,
            ),
        )
        for c in caps
    ]


@router.get("/providers/{provider_id}/models")
async def get_cached_models(
    provider_id: str,
    svc: ProviderService = Depends(get_provider_service),
) -> list[ModelCacheResponse]:
    """캐시된 모델 목록을 반환한다."""
    rows = svc.get_cached_models(provider_id)
    return [
        ModelCacheResponse(
            model_id=r.model_id,
            display_name=r.display_name,
            context_window_tokens=r.context_window_tokens,
            max_output_tokens=r.max_output_tokens,
            supports_streaming=bool(r.supports_streaming),
            supports_system_prompt=bool(r.supports_system_prompt),
            supports_json_mode=bool(r.supports_json_mode),
            supported_parameters=_parse_supported_parameters(r.supported_parameters_json),
            fetched_at=r.fetched_at,
            is_expired=_compute_is_expired(r.fetched_at),
            is_thinking=_compute_is_thinking(r.model_id, _parse_raw_dict(r.raw_json)),
        )
        for r in rows
    ]
