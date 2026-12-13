# tests/test_provider_lifecycle_p2.py
# P2 Provider / ModelCache / ModelProfile TTL / Alembic FK Index 회귀 테스트
# (PROV-H04, PROV-M07, Low)

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from google.genai import models as genai_models
from google.genai import types as genai_types

from chitchat.api.app import create_app
from chitchat.api.dependencies import (
    get_profile_service,
    get_provider_service,
    get_repos,
)
from chitchat.db.migrations import run_migrations
from chitchat.db.models import Base, ModelCacheRow
from chitchat.db.repositories import RepositoryRegistry
from chitchat.domain.provider_contracts import (
    ChatCompletionMessage,
    ChatCompletionRequest,
    ModelGenerationSettings,
    ProviderProfileData,
)
from chitchat.providers.lmstudio_provider import LMStudioProvider
from chitchat.providers.registry import ProviderRegistry
from chitchat.secrets.key_store import KeyStore
from chitchat.services.profile_service import ProfileService
from chitchat.services.provider_service import ProviderService
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


def _make_real_genai_model(payload: dict) -> genai_types.Model:
    """google-genai SDK 실제 역직렬화 경로로 types.Model 인스턴스를 생성한다."""
    return genai_types.Model._from_response(
        response=genai_models._Model_from_mldev(payload),
        kwargs={},
    )


def _create_isolated_client(tmp_path: Path) -> tuple[TestClient, RepositoryRegistry]:
    """격리된 임시 SQLite DB + KeyStore로 FastAPI TestClient를 생성한다."""
    db_path = tmp_path / "p2_api.sqlite3"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    sf = sessionmaker(bind=engine, expire_on_commit=False)
    repos = RepositoryRegistry(sf)
    ks = KeyStore(app_data_dir=tmp_path)
    prov_svc = ProviderService(repos, ProviderRegistry(), ks)
    prof_svc = ProfileService(repos)
    app = create_app()
    app.dependency_overrides[get_repos] = lambda: repos
    app.dependency_overrides[get_provider_service] = lambda: prov_svc
    app.dependency_overrides[get_profile_service] = lambda: prof_svc
    return TestClient(app), repos


def test_p2_model_cache_and_provider_response_metadata(tmp_path: Path) -> None:
    """PROV-H04 / PROV-M06: ProviderResponse 캐시 통계 및 ModelCacheResponse 확장 메타데이터 검증."""
    client, repos = _create_isolated_client(tmp_path)
    with client:
        create_res = client.post(
            "/api/providers",
            json={
                "name": "Gemini P2",
                "provider_kind": "gemini",
                "api_key": "AIza-test-key",
            },
        )
        assert create_res.status_code == 201, create_res.text
        created = create_res.json()
        prov_id = created["id"]
        assert created["cached_model_count"] == 0
        assert created["cache_fetched_at"] is None

        # 초기 목록 조회에서도 캐시 0건/None 확인
        list_res0 = client.get("/api/providers")
        assert list_res0.status_code == 200
        p0 = next(p for p in list_res0.json() if p["id"] == prov_id)
        assert p0["cached_model_count"] == 0
        assert p0["cache_fetched_at"] is None

        now = datetime.now(timezone.utc)
        fresh_iso = now.isoformat()
        expired_iso = (now - timedelta(hours=25)).isoformat()

        repos.model_cache.replace_for_provider(
            prov_id,
            [
                ModelCacheRow(
                    id="mc_p2_think",
                    provider_profile_id=prov_id,
                    model_id="gemini-2.5-pro",
                    display_name="Gemini 2.5 Pro",
                    context_window_tokens=1048576,
                    max_output_tokens=65536,
                    supported_parameters_json=json.dumps(["max_output_tokens", "temperature", "top_p"]),
                    supports_streaming=1,
                    supports_system_prompt=1,
                    supports_json_mode=1,
                    raw_json=json.dumps({"thinking": True}),
                    fetched_at=fresh_iso,
                ),
                ModelCacheRow(
                    id="mc_p2_old",
                    provider_profile_id=prov_id,
                    model_id="gemini-2.0-flash",
                    display_name="Gemini 2.0 Flash",
                    context_window_tokens=1048576,
                    max_output_tokens=8192,
                    supported_parameters_json=json.dumps(["max_output_tokens", "temperature"]),
                    supports_streaming=1,
                    supports_system_prompt=1,
                    supports_json_mode=1,
                    raw_json=json.dumps({"thinking": False}),
                    fetched_at=expired_iso,
                ),
            ],
        )

        # GET /api/providers에 cached_model_count 및 최신 cache_fetched_at 반영
        list_res = client.get("/api/providers")
        assert list_res.status_code == 200
        p1 = next(p for p in list_res.json() if p["id"] == prov_id)
        assert p1["cached_model_count"] == 2
        assert p1["cache_fetched_at"] == fresh_iso

        # GET /api/providers/{id}/models 확장 필드 검증
        models_res = client.get(f"/api/providers/{prov_id}/models")
        assert models_res.status_code == 200
        by_id = {m["model_id"]: m for m in models_res.json()}

        pro = by_id["gemini-2.5-pro"]
        assert pro["fetched_at"] == fresh_iso
        assert pro["is_expired"] is False
        assert pro["supported_parameters"] == ["max_output_tokens", "temperature", "top_p"]
        assert pro["supports_json_mode"] is True
        assert pro["is_thinking"] is True

        flash = by_id["gemini-2.0-flash"]
        assert flash["fetched_at"] == expired_iso
        assert flash["is_expired"] is True
        assert flash["supported_parameters"] == ["max_output_tokens", "temperature"]
        assert flash["supports_json_mode"] is True
        assert flash["is_thinking"] is False

        # POST /api/providers/{id}/fetch-models도 실제 google.genai.types.Model로 확장 필드 반환
        real_models = [
            _make_real_genai_model({
                "name": "models/gemini-2.5-pro",
                "displayName": "Gemini 2.5 Pro",
                "inputTokenLimit": 1048576,
                "outputTokenLimit": 65536,
                "supportedGenerationMethods": ["generateContent"],
                "thinking": True,
            }),
            _make_real_genai_model({
                "name": "models/gemini-2.0-flash",
                "displayName": "Gemini 2.0 Flash",
                "inputTokenLimit": 1048576,
                "outputTokenLimit": 8192,
                "supportedGenerationMethods": ["generateContent"],
                "thinking": False,
            }),
        ]

        class _FakeAsyncPager:
            def __init__(self, items: list[genai_types.Model]) -> None:
                self._items = items

            def __aiter__(self):
                async def _gen():
                    for item in self._items:
                        yield item

                return _gen()

        async def _fake_list():
            return _FakeAsyncPager(real_models)

        async def _fake_aclose():
            return None

        fake_client = MagicMock()
        fake_client.aio = SimpleNamespace(
            models=SimpleNamespace(list=_fake_list),
            aclose=_fake_aclose,
        )

        with patch("chitchat.providers.gemini_provider.GeminiProvider._create_client", return_value=fake_client):
            fetch_res = client.post(f"/api/providers/{prov_id}/fetch-models")
        assert fetch_res.status_code == 200, fetch_res.text
        fetched_by_id = {m["model_id"]: m for m in fetch_res.json()}
        assert fetched_by_id["gemini-2.5-pro"]["is_expired"] is False
        assert fetched_by_id["gemini-2.5-pro"]["is_thinking"] is True
        assert fetched_by_id["gemini-2.5-pro"]["supports_json_mode"] is True
        assert fetched_by_id["gemini-2.5-pro"]["fetched_at"] is not None
        assert "temperature" in fetched_by_id["gemini-2.5-pro"]["supported_parameters"]
        assert fetched_by_id["gemini-2.0-flash"]["is_thinking"] is False


def test_p2_put_model_profile_ttl_relaxation_and_strict_bounds(tmp_path: Path) -> None:
    """PROV-H04: POST 신규 생성은 24h TTL 유지, PUT 동일 모델 파라미터 수정은 허용하되 능력 검증 유지."""
    client, repos = _create_isolated_client(tmp_path)
    with client:
        prov_res = client.post(
            "/api/providers",
            json={
                "name": "Gemini TTL",
                "provider_kind": "gemini",
                "api_key": "AIza-ttl-key",
            },
        )
        assert prov_res.status_code == 201
        prov_id = prov_res.json()["id"]

        now = datetime.now(timezone.utc)
        fresh_iso = now.isoformat()
        expired_iso = (now - timedelta(hours=30)).isoformat()

        repos.model_cache.replace_for_provider(
            prov_id,
            [
                ModelCacheRow(
                    id="mc_ttl_fresh",
                    provider_profile_id=prov_id,
                    model_id="gemini-2.5-flash",
                    display_name="Gemini 2.5 Flash",
                    context_window_tokens=1048576,
                    max_output_tokens=4096,
                    supported_parameters_json=json.dumps(["max_output_tokens", "temperature", "top_p"]),
                    supports_streaming=1,
                    supports_system_prompt=1,
                    supports_json_mode=1,
                    raw_json="{}",
                    fetched_at=fresh_iso,
                ),
                ModelCacheRow(
                    id="mc_ttl_expired",
                    provider_profile_id=prov_id,
                    model_id="gemini-2.5-pro",
                    display_name="Gemini 2.5 Pro",
                    context_window_tokens=1048576,
                    max_output_tokens=8192,
                    supported_parameters_json=json.dumps(["max_output_tokens", "temperature", "top_p"]),
                    supports_streaming=1,
                    supports_system_prompt=1,
                    supports_json_mode=1,
                    raw_json="{}",
                    fetched_at=expired_iso,
                ),
            ],
        )

        # 1) POST 신규 생성 시 만료된 모델 캐시는 여전히 422 차단
        post_expired = client.post(
            "/api/model-profiles",
            json={
                "name": "Expired New",
                "provider_profile_id": prov_id,
                "model_id": "gemini-2.5-pro",
                "settings_json": json.dumps({"temperature": 0.7, "max_output_tokens": 1024}),
            },
        )
        assert post_expired.status_code == 422
        assert "만료" in post_expired.text

        # 2) 신선한 모델로 프로필 생성 후 캐시를 30시간 전(만료)으로 변경
        post_ok = client.post(
            "/api/model-profiles",
            json={
                "name": "Flash Profile",
                "provider_profile_id": prov_id,
                "model_id": "gemini-2.5-flash",
                "settings_json": json.dumps({"temperature": 0.7, "max_output_tokens": 1024}),
            },
        )
        assert post_ok.status_code == 201, post_ok.text
        mp_id = post_ok.json()["id"]

        expired_flash = repos.model_cache.get_by_provider_model(prov_id, "gemini-2.5-flash")
        assert expired_flash is not None
        expired_flash.fetched_at = expired_iso
        repos.model_cache.upsert(expired_flash)

        # 3) PUT 동일 (provider_profile_id, model_id) 파라미터 수정은 만료 상태에서도 200 허용
        put_same = client.put(
            f"/api/model-profiles/{mp_id}",
            json={
                "name": "Flash Profile Tuned",
                "provider_profile_id": prov_id,
                "model_id": "gemini-2.5-flash",
                "settings_json": json.dumps({"temperature": 0.5, "max_output_tokens": 2048}),
            },
        )
        assert put_same.status_code == 200, put_same.text
        assert put_same.json()["name"] == "Flash Profile Tuned"

        # 4) PUT 동일 모델이라도 미지원 파라미터 또는 max_output_tokens 초과는 422 차단 유지
        put_bad_param = client.put(
            f"/api/model-profiles/{mp_id}",
            json={
                "name": "Flash Profile Bad Param",
                "provider_profile_id": prov_id,
                "model_id": "gemini-2.5-flash",
                "settings_json": json.dumps({"presence_penalty": 0.5, "max_output_tokens": 1024}),
            },
        )
        assert put_bad_param.status_code == 422

        put_bad_tokens = client.put(
            f"/api/model-profiles/{mp_id}",
            json={
                "name": "Flash Profile Too Many Tokens",
                "provider_profile_id": prov_id,
                "model_id": "gemini-2.5-flash",
                "settings_json": json.dumps({"temperature": 0.5, "max_output_tokens": 99999}),
            },
        )
        assert put_bad_tokens.status_code == 422

        # 5) PUT에서 다른 만료 모델로 교체 시도 시 여전히 422 차단
        put_switch_expired = client.put(
            f"/api/model-profiles/{mp_id}",
            json={
                "name": "Switched Expired",
                "provider_profile_id": prov_id,
                "model_id": "gemini-2.5-pro",
                "settings_json": json.dumps({"temperature": 0.5, "max_output_tokens": 1024}),
            },
        )
        assert put_switch_expired.status_code == 422
        assert "만료" in put_switch_expired.text


def test_p2_provider_base_url_change_invalidates_stale_cache(tmp_path: Path) -> None:
    """PROV-M07: 공급자 base_url 변경 시 기존 model_cache 정리, 미변경 시 보존."""
    client, repos = _create_isolated_client(tmp_path)
    with client:
        create_res = client.post(
            "/api/providers",
            json={
                "name": "LM Studio Local",
                "provider_kind": "lm_studio",
                "base_url": "http://localhost:1234/v1",
            },
        )
        assert create_res.status_code == 201
        prov_id = create_res.json()["id"]

        now_iso = datetime.now(timezone.utc).isoformat()
        repos.model_cache.replace_for_provider(
            prov_id,
            [
                ModelCacheRow(
                    id="mc_lm_1",
                    provider_profile_id=prov_id,
                    model_id="qwen-2.5-7b",
                    display_name="Qwen 2.5 7B",
                    context_window_tokens=8192,
                    max_output_tokens=2048,
                    supported_parameters_json=json.dumps(["temperature", "max_output_tokens"]),
                    supports_streaming=1,
                    supports_system_prompt=1,
                    supports_json_mode=1,
                    raw_json="{}",
                    fetched_at=now_iso,
                ),
            ],
        )

        # 동일 base_url로 이름만 수정하면 캐시 보존
        same_url_res = client.put(
            f"/api/providers/{prov_id}",
            json={
                "name": "LM Studio Renamed",
                "provider_kind": "lm_studio",
                "base_url": "http://localhost:1234/v1",
                "timeout_seconds": 90,
            },
        )
        assert same_url_res.status_code == 200
        assert same_url_res.json()["cached_model_count"] == 1
        assert len(client.get(f"/api/providers/{prov_id}/models").json()) == 1

        # base_url 변경 시 구 엔드포인트 캐시 정리
        changed_url_res = client.put(
            f"/api/providers/{prov_id}",
            json={
                "name": "LM Studio Port 1235",
                "provider_kind": "lm_studio",
                "base_url": "http://localhost:1235/v1",
                "timeout_seconds": 90,
            },
        )
        assert changed_url_res.status_code == 200
        assert changed_url_res.json()["cached_model_count"] == 0
        assert changed_url_res.json()["cache_fetched_at"] is None
        assert client.get(f"/api/providers/{prov_id}/models").json() == []


@pytest.mark.asyncio
async def test_p2_lmstudio_forwards_top_k_and_seed() -> None:
    """Low: LMStudioProvider가 top_k와 seed를 요청 JSON에 전달한다."""
    captured: dict = {}

    class _FakeResp:
        status_code = 200

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {
                "choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 5, "completion_tokens": 2},
            }

    class _FakeAsyncClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, headers=None, json=None):
            captured["url"] = url
            captured["json"] = json
            return _FakeResp()

    provider = LMStudioProvider()
    profile = ProviderProfileData(
        id="prov_lm",
        name="LM Studio",
        provider_kind="lm_studio",
        base_url="http://localhost:1234/v1",
        timeout_seconds=30,
    )
    req = ChatCompletionRequest(
        provider_profile_id="prov_lm",
        model_id="qwen-2.5",
        messages=[ChatCompletionMessage(role="user", content="hi")],
        settings=ModelGenerationSettings(temperature=0.6, top_k=40, seed=42, max_output_tokens=256),
        stream=False,
    )

    with patch("chitchat.providers.lmstudio_provider.httpx.AsyncClient", _FakeAsyncClient):
        chunks = [c async for c in provider.stream_chat(profile, req)]

    assert chunks and chunks[0].delta == "ok"
    assert captured["json"]["top_k"] == 40
    assert captured["json"]["seed"] == 42


def test_p2_alembic_fk_indexes_fresh_and_legacy_upgrade(tmp_path: Path) -> None:
    """PROV-M07: 신규/레거시 DB Alembic upgrade head 시 model_profiles/chat_profiles FK 인덱스 생성 및 downgrade 검증."""
    # 1) Fresh DB
    fresh_db = tmp_path / "fresh_p2.sqlite3"
    run_migrations(fresh_db)

    with sqlite3.connect(str(fresh_db)) as conn:
        indexes = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")
        }
        fk_errors = conn.execute("PRAGMA foreign_key_check").fetchall()
    assert "ix_model_profiles_provider_profile" in indexes
    assert "ix_chat_profiles_model_profile" in indexes
    assert fk_errors == []

    # 2) Legacy DB at f94c1a7b3e20 -> upgrade head -> downgrade f94c1a7b3e20 -> re-upgrade head
    legacy_db = tmp_path / "legacy_p2.sqlite3"
    alembic_dir = Path(__file__).resolve().parent.parent / "alembic"
    cfg = Config()
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{legacy_db}")
    cfg.set_main_option("script_location", str(alembic_dir))

    command.upgrade(cfg, "f94c1a7b3e20")
    with sqlite3.connect(str(legacy_db)) as conn:
        before_indexes = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")
        }
    assert "ix_model_profiles_provider_profile" not in before_indexes
    assert "ix_chat_profiles_model_profile" not in before_indexes

    command.upgrade(cfg, "head")
    with sqlite3.connect(str(legacy_db)) as conn:
        after_indexes = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")
        }
        fk_errors = conn.execute("PRAGMA foreign_key_check").fetchall()
    assert "ix_model_profiles_provider_profile" in after_indexes
    assert "ix_chat_profiles_model_profile" in after_indexes
    assert fk_errors == []

    command.downgrade(cfg, "f94c1a7b3e20")
    with sqlite3.connect(str(legacy_db)) as conn:
        down_indexes = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")
        }
    assert "ix_model_profiles_provider_profile" not in down_indexes
    assert "ix_chat_profiles_model_profile" not in down_indexes

    command.upgrade(cfg, "head")
    with sqlite3.connect(str(legacy_db)) as conn:
        reup_indexes = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")
        }
    assert "ix_model_profiles_provider_profile" in reup_indexes
    assert "ix_chat_profiles_model_profile" in reup_indexes
