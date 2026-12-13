"""P0 프로바이더 · 모델 조회 · API 라이프사이클 회귀 테스트.

대상 결함: PROV-C01, PROV-C02, PROV-C05, PROV-H01, PROV-H02, PROV-H03, PROV-H08(API Key), PROV-M01, PROV-M05(임시파일 정리).
중요: Gemini 모델 목록 테스트는 가짜 MagicMock.supported_generation_methods 대신
실제 google.genai.types.Model.model_validate(...) / _Model_from_mldev(...) 인스턴스만 사용한다.
"""

from __future__ import annotations

import builtins
import io
import os
import sys
import types
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from google.genai import errors as genai_errors
from google.genai import models as genai_models
from google.genai import types as genai_types
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from chitchat.api.app import create_app
from chitchat.api.dependencies import get_provider_service, get_repos
from chitchat.db.models import Base, ProviderProfileRow
from chitchat.db.repositories import RepositoryRegistry
from chitchat.domain.provider_contracts import ModelCapability, ProviderProfileData
from chitchat.providers.base import ProviderApiError, ProviderConnectionError
from chitchat.providers.capability_mapper import (
    map_gemini_model,
    map_openrouter_model,
)
from chitchat.providers.gemini_provider import GeminiProvider
from chitchat.providers.registry import ProviderRegistry
from chitchat.secrets.key_store import KeyStore, KeyStoreError
from chitchat.security.provider_urls import validate_provider_base_url
from chitchat.services.provider_service import ProviderService


def _repos() -> RepositoryRegistry:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_fk(connection: object, _record: object) -> None:
        cursor = connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    return RepositoryRegistry(sessionmaker(bind=engine, expire_on_commit=False))


class _StaticRegistry:
    def __init__(self, adapter: object) -> None:
        self._adapter = adapter

    def get(self, _kind: str) -> object:
        return self._adapter


# ============================================================
# PROV-C01 & PROV-H02: 실제 google.genai.types.Model 기반 Gemini list_models + mapper 정규화
# ============================================================


@pytest.mark.asyncio
async def test_prov_c01_h02_gemini_real_sdk_types_model_list_and_capability_mapping() -> None:
    """실제 google.genai.types.Model(supported_actions)으로 채팅 모델만 추출되고 thinking/json_mode/비채팅 필터가 동작한다."""
    # 1. 실제 SDK _Model_from_mldev + types.Model._from_response + types.Model.model_validate 사용 (supported_generation_methods 속성 없음!)
    m_25_flash = genai_types.Model._from_response(
        response=genai_models._Model_from_mldev({
            "name": "models/gemini-2.5-flash",
            "displayName": "Gemini 2.5 Flash",
            "description": "Fast thinking model",
            "inputTokenLimit": 1048576,
            "outputTokenLimit": 65536,
            "supportedGenerationMethods": ["generateContent", "countTokens"],
            "thinking": True,
            "maxTemperature": 2.0,
        }),
        kwargs={},
    )
    m_3_preview = genai_types.Model.model_validate({
        "name": "models/gemini-3-flash-preview",
        "display_name": None,  # None이어도 model_id로 안전 정규화되어야 함
        "input_token_limit": 0,  # <= 0은 None으로 안전 정규화되어야 함
        "output_token_limit": 65536,
        "supported_actions": ["generateContent"],
        "thinking": True,
    })
    m_latest = genai_types.Model.model_validate({
        "name": "models/gemini-flash-latest",
        "display_name": "Gemini Flash Latest",
        "input_token_limit": 1048576,
        "output_token_limit": 65536,
        "supported_actions": ["generateContent"],
    })
    # 비채팅 모델들은 필터링 제외되어야 함
    m_image = genai_types.Model.model_validate({
        "name": "models/gemini-2.5-flash-image-preview",
        "display_name": "Gemini Image",
        "supported_actions": ["generateContent"],
    })
    m_tts = genai_types.Model.model_validate({
        "name": "models/gemini-2.5-flash-preview-tts",
        "display_name": "Gemini TTS",
        "supported_actions": ["generateContent"],
    })
    m_embed = genai_types.Model.model_validate({
        "name": "models/text-embedding-004",
        "display_name": "Embedding",
        "supported_actions": ["embedContent"],
    })
    m_aqa = genai_types.Model.model_validate({
        "name": "models/aqa",
        "display_name": "AQA",
        "supported_actions": ["generateContent", "generateAnswer"],
    })

    # 실제 SDK Model 객체에는 supported_generation_methods 속성이 없음을 검증
    assert hasattr(m_25_flash, "supported_actions")
    assert not hasattr(m_25_flash, "supported_generation_methods")

    class _FakeModelsAPI:
        def __init__(self) -> None:
            self.get_called_with: list[str] = []

        def list(self) -> list[genai_types.Model]:
            return [m_25_flash, m_3_preview, m_latest, m_image, m_tts, m_embed, m_aqa]

        def get(self, *, model: str) -> genai_types.Model:
            self.get_called_with.append(model)
            return m_25_flash

    fake_models_api = _FakeModelsAPI()
    fake_client = types.SimpleNamespace(models=fake_models_api)

    provider = GeminiProvider()
    profile = ProviderProfileData(id="prov_g", name="Gemini", provider_kind="gemini")
    with patch.object(provider, "_create_client", return_value=fake_client):
        caps = await provider.list_models(profile, api_key="AIza-test-key")
        cap_single = await provider.get_model_capability(profile, "models/gemini-2.5-flash", api_key="AIza-test-key")

    ids = [c.model_id for c in caps]
    assert ids == ["gemini-2.5-flash", "gemini-3-flash-preview", "gemini-flash-latest"]

    by_id = {c.model_id: c for c in caps}
    assert by_id["gemini-2.5-flash"].supports_json_mode is True
    assert by_id["gemini-2.5-flash"].raw.get("thinking") is True
    assert by_id["gemini-2.5-flash"].raw.get("max_temperature") == 2.0
    assert by_id["gemini-3-flash-preview"].display_name == "gemini-3-flash-preview"
    assert by_id["gemini-3-flash-preview"].context_window_tokens is None
    assert by_id["gemini-3-flash-preview"].supports_json_mode is True
    assert by_id["gemini-flash-latest"].supports_json_mode is True

    # get_model_capability에서 models/models/... 이중 접두사가 생기지 않아야 함
    assert fake_models_api.get_called_with == ["models/gemini-2.5-flash"]
    assert cap_single.model_id == "gemini-2.5-flash"

    # OpenRouter display_name=None, context_length=0, top_provider.context_length 폴백 검증
    or_cap = map_openrouter_model({
        "id": "vendor/zero-ctx",
        "name": None,
        "context_length": 0,
        "top_provider": {"context_length": 32768, "max_completion_tokens": 0},
        "supported_parameters": None,
    })
    assert or_cap.display_name == "vendor/zero-ctx"
    assert or_cap.context_window_tokens == 32768
    assert or_cap.max_output_tokens is None

    # map_gemini_model 직접 호출 시 supported_actions 우선 인식
    direct_gem = map_gemini_model({
        "name": "models/gemini-3-pro-preview",
        "display_name": None,
        "input_token_limit": -1,
        "output_token_limit": 0,
        "supported_actions": ["generateContent"],
    })
    assert direct_gem.display_name == "gemini-3-pro-preview"
    assert direct_gem.context_window_tokens is None
    assert direct_gem.max_output_tokens is None
    assert direct_gem.supports_json_mode is True


# ============================================================
# PROV-C02, PROV-H03: fetch_models 단일 호출, 정확한 HTTP 에러 매핑, 0건 경고 헤더, 배치 중복 dedup
# ============================================================


@pytest.mark.asyncio
async def test_prov_c02_h03_fetch_models_single_call_error_mapping_zero_warning_and_batch_dedup() -> None:
    """fetch_models는 validate_connection 이중 호출 없이 list_models 1회만 호출하고 HTTP 에러·0건 경고·중복 ID를 정확히 처리한다."""
    repos = _repos()
    repos.providers.upsert(ProviderProfileRow(
        id="prov_g", name="Gem", provider_kind="gemini",
        base_url=None, secret_ref="chitchat:prov_g", enabled=1, timeout_seconds=30,
    ))
    repos.providers.upsert(ProviderProfileRow(
        id="prov_lm", name="LM", provider_kind="lm_studio",
        base_url="http://localhost:1234/v1", secret_ref=None, enabled=1, timeout_seconds=30,
    ))

    key_store = MagicMock(spec=KeyStore)
    key_store.get_key.return_value = "AIza-valid"

    class _TrackingAdapter:
        def __init__(self) -> None:
            self.validate_calls = 0
            self.list_calls = 0
            self.mode = "dup"

        async def validate_connection(self, *_a: Any, **_kw: Any) -> Any:
            self.validate_calls += 1
            raise AssertionError("fetch_models는 validate_connection을 중복 호출하면 안 됩니다!")

        async def list_models(self, profile: ProviderProfileData, _key: str | None) -> list[ModelCapability]:
            self.list_calls += 1
            if self.mode == "401":
                raise ProviderApiError("API key not valid", provider_kind=profile.provider_kind, status_code=401)
            if self.mode == "429":
                raise ProviderApiError("Rate limit exceeded", provider_kind=profile.provider_kind, status_code=429)
            if self.mode == "conn":
                raise ProviderConnectionError("LM Studio 서버에 연결할 수 없습니다", provider_kind=profile.provider_kind)
            if self.mode == "empty":
                return []
            # 배치 내 동일 model_id 중복 반환 -> 409 IntegrityError 없이 dedup 업서트되어야 함
            return [
                ModelCapability(
                    provider_kind=profile.provider_kind, model_id="dup-model", display_name="Old Name",
                    context_window_tokens=8192, max_output_tokens=2048,
                    supported_parameters={"temperature"}, supports_streaming=True,
                    supports_system_prompt=True, supports_json_mode=True, raw={},
                ),
                ModelCapability(
                    provider_kind=profile.provider_kind, model_id="dup-model", display_name="Latest Name",
                    context_window_tokens=16384, max_output_tokens=4096,
                    supported_parameters={"temperature"}, supports_streaming=True,
                    supports_system_prompt=True, supports_json_mode=True, raw={},
                ),
            ]

    adapter = _TrackingAdapter()
    prov_svc = ProviderService(repos, _StaticRegistry(adapter), key_store)  # type: ignore[arg-type]

    app = create_app()
    app.dependency_overrides[get_repos] = lambda: repos
    app.dependency_overrides[get_provider_service] = lambda: prov_svc
    client = TestClient(app, raise_server_exceptions=False)

    # 1. 배치 내 중복 model_id -> 200 성공, validate_connection 0회, list_models 1회
    r_dup = client.post("/api/providers/prov_g/fetch-models")
    assert r_dup.status_code == 200
    assert adapter.validate_calls == 0
    assert adapter.list_calls == 1
    assert len(repos.model_cache.get_by_provider("prov_g")) == 1
    assert repos.model_cache.get_by_provider("prov_g")[0].display_name == "Latest Name"

    # 2. ProviderApiError(401) -> HTTP 401 + 실제 사유 전달
    adapter.mode = "401"
    r_401 = client.post("/api/providers/prov_g/fetch-models")
    assert r_401.status_code == 401
    assert "API key not valid" in r_401.json()["error"]["message"]

    # 3. ProviderApiError(429) -> HTTP 429
    adapter.mode = "429"
    r_429 = client.post("/api/providers/prov_g/fetch-models")
    assert r_429.status_code == 429

    # 4. ProviderConnectionError -> HTTP 502 (500 누출 금지)
    adapter.mode = "conn"
    r_conn = client.post("/api/providers/prov_lm/fetch-models")
    assert r_conn.status_code == 502
    assert "연결할 수 없습니다" in r_conn.json()["error"]["message"]

    # 5. 0건 모델 반환 -> 200 [] 호환 유지 + X-Chitchat-Warning 헤더로 안내 제공
    adapter.mode = "empty"
    r_empty = client.post("/api/providers/prov_lm/fetch-models")
    assert r_empty.status_code == 200
    assert r_empty.json() == []
    assert r_empty.headers.get("X-Chitchat-Warning-Code") == "NO_MODELS_FOUND"
    assert r_empty.headers.get("X-Chitchat-Warning")

    # 6. 없는 provider_id -> HTTP 404
    r_404 = client.post("/api/providers/prov_missing/fetch-models")
    assert r_404.status_code == 404

    # 7. GeminiProvider.list_models가 genai.errors.APIError(401)의 status_code=401을 보존하는지 확인
    gem_prov = GeminiProvider()
    err_client = types.SimpleNamespace(
        models=types.SimpleNamespace(
            list=lambda: (_ for _ in ()).throw(
                genai_errors.APIError(401, {"error": {"message": "API key not valid"}})
            )
        )
    )
    with patch.object(gem_prov, "_create_client", return_value=err_client):
        with pytest.raises(ProviderApiError) as exc_info:
            await gem_prov.list_models(
                ProviderProfileData(id="prov_g", name="Gem", provider_kind="gemini"),
                api_key="bad-key",
            )
    assert exc_info.value.status_code == 401


# ============================================================
# PROV-H01, PROV-H08(API Key), PROV-M01: KeyStore 손상 복구, API Key strip/필수 검증, URL 정규화
# ============================================================


def test_prov_h01_h08_m01_keystore_corruption_recovery_api_key_validation_and_url_normalization(
    tmp_path: Path,
) -> None:
    """손상 KeyStore 수정/삭제 복구, API Key strip/필수 검증, Gemini/OpenRouter/LM Studio URL 정규화."""
    # 1. PROV-M01: provider_urls 정규화
    assert validate_provider_base_url("gemini", "   ") is None
    assert validate_provider_base_url("gemini", "https://generativelanguage.googleapis.com") is None
    assert validate_provider_base_url("gemini", "https://generativelanguage.googleapis.com/v1beta") is None
    with pytest.raises(ValueError):
        validate_provider_base_url("gemini", "https://evil.example.com")

    assert validate_provider_base_url("openrouter", "HTTPS://OpenRouter.AI/api/v1/") == "https://openrouter.ai/api/v1"
    assert validate_provider_base_url("lm_studio", "http://127.0.0.1:1234") == "http://127.0.0.1:1234/v1"
    assert validate_provider_base_url("lm_studio", "http://localhost:1234/") == "http://localhost:1234/v1"
    assert validate_provider_base_url("lm_studio", "http://localhost:1234/v1") == "http://localhost:1234/v1"

    # 2. PROV-H08: Gemini/OpenRouter 신규 생성 시 빈/공백 API Key 422 거부 + 앞뒤 공백 strip 저장
    repos = _repos()
    ks = KeyStore(app_data_dir=tmp_path)
    svc = ProviderService(repos, ProviderRegistry(), ks)

    with pytest.raises(ValueError, match="API Key"):
        svc.save_provider(name="GemNoKey", provider_kind="gemini", api_key=None)
    with pytest.raises(ValueError, match="API Key"):
        svc.save_provider(name="ORBlankKey", provider_kind="openrouter", api_key="   \n  ")

    saved = svc.save_provider(name="GemTrim", provider_kind="gemini", api_key="  AIza-clean-key\n ")
    assert ks.get_key(saved.id, "gemini") == "AIza-clean-key"

    # 3. PROV-H01: KeyStore 손상(local_secret.key 변조 -> InvalidToken/KeyStoreError) 상태에서도
    #    새 API Key 재입력으로 복구 성공하고, 다른 손상 공급자는 삭제도 데드락 없이 성공해야 함!
    saved2 = svc.save_provider(name="GemCorruptDel", provider_kind="gemini", api_key="AIza-old-2")
    # local_secret.key를 다른 유효 Fernet 키로 교체해 기존 암호문 복호화 시 KeyStoreError 유발
    from cryptography.fernet import Fernet
    (tmp_path / "secrets" / "local_secret.key").write_bytes(Fernet.generate_key() + b"\n")
    with pytest.raises(KeyStoreError):
        ks.get_key(saved.id, "gemini")

    # 손상 상태에서 새 키 재입력 -> 데드락 없이 덮어쓰기 복구 성공!
    recovered = svc.save_provider(
        name="GemTrim", provider_kind="gemini", api_key="AIza-recovered-key", existing_id=saved.id,
    )
    assert ks.get_key(recovered.id, "gemini") == "AIza-recovered-key"

    # 손상 상태에서 삭제 -> 데드락 없이 DB + secret 정리 성공!
    assert svc.delete_provider(saved2.id) is True
    assert svc.get_provider(saved2.id) is None


# ============================================================
# PROV-C05 & PROV-M05: Windows msvcrt.locking 비절단/seek(0) 락 + 임시 파일 정리
# ============================================================


def test_prov_c05_m05_windows_msvcrt_lock_and_temp_file_cleanup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Windows _lock()은 파일을 'w'로 절단하지 않고 seek(0) 바이트 0을 잠금/해제하며 예외 시 임시 파일을 정리한다."""
    ks = KeyStore(app_data_dir=tmp_path)
    lock_path = tmp_path / "secrets" / "secret_store.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path.write_bytes(b"L")

    open_modes: list[str] = []
    lock_events: list[tuple[int, int, int]] = []  # (mode, nbytes, file_pos)
    active_lock_file: dict[str, io.BufferedRandom | None] = {"f": None}

    real_open = builtins.open

    lock_path_str = str(lock_path)

    def _spy_open(file: Any, mode: str = "r", *args: Any, **kwargs: Any) -> Any:
        if str(file) == lock_path_str:
            open_modes.append(mode)
            assert "w" not in mode, f"Windows lock 파일은 절대 'w'로 절단하면 안 됩니다: {mode}"
            f = real_open(file, mode, *args, **kwargs)
            active_lock_file["f"] = f
            return f
        return real_open(file, mode, *args, **kwargs)

    fake_msvcrt = types.ModuleType("msvcrt")
    fake_msvcrt.LK_NBLCK = 2  # type: ignore[attr-defined]
    fake_msvcrt.LK_UNLCK = 0  # type: ignore[attr-defined]

    attempts = {"n": 0}

    def _fake_locking(_fd: int, mode: int, nbytes: int) -> None:
        f = active_lock_file["f"]
        assert f is not None
        pos = f.tell()
        lock_events.append((mode, nbytes, pos))
        # 첫 번째 잠금 시도는 경쟁(OSError) 시뮬레이션 -> 두 번째 시도에도 seek(0) 위치여야 함!
        if mode == 2 and attempts["n"] == 0:
            attempts["n"] += 1
            raise OSError("locked by another process")

    fake_msvcrt.locking = _fake_locking  # type: ignore[attr-defined]

    monkeypatch.setattr(os, "name", "nt")
    monkeypatch.setitem(sys.modules, "msvcrt", fake_msvcrt)
    monkeypatch.setattr(builtins, "open", _spy_open)

    with ks._lock():
        pass

    assert open_modes == ["r+b"]
    # 1차 실패(pos=0), 2차 성공(pos=0), finally 언락(pos=0) — 모두 정확히 offset 0, 1바이트!
    assert lock_events == [(2, 1, 0), (2, 1, 0), (0, 1, 0)]
    # 파일 크기도 1바이트 유지 (루프마다 'L' 추가 팽창 금지)
    assert lock_path.stat().st_size == 1

    # PROV-M05: _write_store 중 replace 실패 시 임시 파일이 남지 않고 정리되어야 함
    monkeypatch.undo()
    ks2 = KeyStore(app_data_dir=tmp_path / "cleanup_case")
    real_replace = Path.replace

    def _fail_replace(self: Path, target: Path) -> Path:
        if self.name.startswith(".secret_store.json."):
            raise OSError("disk full simulated")
        return real_replace(self, target)

    monkeypatch.setattr(Path, "replace", _fail_replace)
    with pytest.raises(KeyStoreError):
        ks2.set_key("prov_tmp", "gemini", "secret-val")
    leftover = [p.name for p in (tmp_path / "cleanup_case" / "secrets").glob(".secret_store.json.*")]
    assert leftover == []
