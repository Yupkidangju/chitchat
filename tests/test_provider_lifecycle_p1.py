"""P1 프로바이더 · 모델 조회 · API 런타임 완결성 회귀 테스트.

대상 결함: PROV-C03, PROV-C04, PROV-H05, PROV-H06, PROV-H07, PROV-H08(WS 세분화), PROV-H09(Provider.enabled), PROV-M02~M05.
중요: Gemini 테스트는 실제 google.genai.types 객체만 사용한다.
"""

from __future__ import annotations

import json
import types
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from chitchat.api.app import create_app
from chitchat.api.dependencies import get_provider_service, get_repos
from chitchat.api.routes.chat import _stream_ai_response
from chitchat.config.user_preferences import UserPreferences
from chitchat.db.models import (
    AIPersonaRow,
    Base,
    ChatProfileRow,
    ModelCacheRow,
    ModelProfileRow,
    ProviderProfileRow,
    UserPersonaRow,
)
from chitchat.db.repositories import RepositoryRegistry
from chitchat.domain.provider_contracts import (
    ChatCompletionMessage,
    ChatCompletionRequest,
    ChatStreamChunk,
    ModelGenerationSettings,
    ProviderProfileData,
)
from chitchat.providers.base import ProviderApiError, ProviderConnectionError, ProviderStreamError
from chitchat.providers.capability_mapper import map_gemini_model
from chitchat.providers.gemini_provider import GeminiProvider
from chitchat.providers.lmstudio_provider import LMStudioProvider
from chitchat.providers.openrouter_provider import OpenRouterProvider
from chitchat.providers.registry import ProviderRegistry
from chitchat.secrets.key_store import KeyStore
from chitchat.services.chat_service import ChatService
from chitchat.services.dynamic_state_engine import DynamicStateEngine
from chitchat.services.post_turn_analyzer import PostTurnAnalyzer
from chitchat.services.prompt_service import PromptService
from chitchat.services.provider_service import ProviderService
from chitchat.services.vibe_fill_service import VibeFillService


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
# PROV-C03, PROV-C04, PROV-H05: Gemini native aio, HttpOptions(timeout=ms),
# aclose(), ThinkingConfig, thoughts_token_count, penalty 제거, APIError.code 보존
# ============================================================


@pytest.mark.asyncio
async def test_prov_c03_c04_h05_gemini_native_aio_http_options_thinking_config_and_api_error() -> None:
    """GeminiProvider는 native client.aio + HttpOptions(ms) + aclose() + ThinkingConfig + penalty 제외 + APIError.code를 준수한다."""
    # 1. _GEMINI_DEFAULT_PARAMS에 presence_penalty / frequency_penalty 미포함 검증
    cap = map_gemini_model({
        "name": "models/gemini-2.5-flash",
        "supported_actions": ["generateContent"],
    })
    assert "presence_penalty" not in cap.supported_parameters
    assert "frequency_penalty" not in cap.supported_parameters
    assert {"temperature", "top_p", "top_k", "max_output_tokens", "seed", "stop"} == cap.supported_parameters

    # 2. _create_client가 HttpOptions(timeout=timeout_seconds*1000)로 Client를 생성하는지 확인
    captured_client_kwargs: list[dict[str, Any]] = []

    class _FakeAioClient:
        def __init__(self, **kwargs: Any) -> None:
            captured_client_kwargs.append(kwargs)
            self.aclosed = False
            self.closed = False
            self.captured_configs: list[genai_types.GenerateContentConfig] = []
            self.aio = self._make_aio()

        def close(self) -> None:
            self.closed = True

        def _make_aio(self) -> Any:
            outer = self

            async def _aclose() -> None:
                outer.aclosed = True

            async def _list() -> Any:
                m = genai_types.Model.model_validate({
                    "name": "models/gemini-2.5-flash",
                    "display_name": "Gemini 2.5 Flash",
                    "input_token_limit": 1048576,
                    "output_token_limit": 65536,
                    "supported_actions": ["generateContent"],
                    "thinking": True,
                })

                async def _gen():
                    yield m

                return _gen()

            async def _stream(*, model: str, contents: Any, config: genai_types.GenerateContentConfig) -> Any:
                outer.captured_configs.append(config)

                async def _gen():
                    yield genai_types.GenerateContentResponse(
                        candidates=[
                            genai_types.Candidate(
                                content=genai_types.Content(
                                    role="model",
                                    parts=[genai_types.Part(text="분석 결과")],
                                ),
                                finish_reason=genai_types.FinishReason.STOP,
                            )
                        ],
                        usage_metadata=genai_types.GenerateContentResponseUsageMetadata(
                            prompt_token_count=100,
                            candidates_token_count=40,
                            thoughts_token_count=25,
                            total_token_count=165,
                        ),
                    )

                return _gen()

            return types.SimpleNamespace(
                aclose=_aclose,
                models=types.SimpleNamespace(
                    list=_list,
                    generate_content_stream=_stream,
                ),
            )

    created_clients: list[_FakeAioClient] = []

    def _factory(**kwargs: Any) -> _FakeAioClient:
        c = _FakeAioClient(**kwargs)
        created_clients.append(c)
        return c

    provider = GeminiProvider()
    profile = ProviderProfileData(id="pg", name="Gem", provider_kind="gemini", timeout_seconds=45)

    with patch("chitchat.providers.gemini_provider.genai.Client", side_effect=_factory):
        listed = await provider.list_models(profile, api_key="AIza-test")
        assert [c.model_id for c in listed] == ["gemini-2.5-flash"]
        assert created_clients[-1].aclosed is True
        http_opts = captured_client_kwargs[-1].get("http_options")
        assert isinstance(http_opts, genai_types.HttpOptions)
        assert http_opts.timeout == 45_000

        req = ChatCompletionRequest(
            provider_profile_id="pg",
            model_id="gemini-2.5-flash",
            messages=[ChatCompletionMessage(role="user", content="안녕")],
            settings=ModelGenerationSettings(
                temperature=0.2,
                max_output_tokens=2048,
                presence_penalty=0.5,   # Gemini로 전달되면 안 됨
                frequency_penalty=0.5,  # Gemini로 전달되면 안 됨
            ),
            thinking_budget=0,
        )
        chunks = [c async for c in provider.stream_chat(profile, req, api_key="AIza-test")]
        assert created_clients[-1].aclosed is True
        assert len(chunks) == 1
        assert chunks[0].delta == "분석 결과"
        assert chunks[0].usage is not None
        assert chunks[0].usage.get("thoughts_token_count") == 25

        sent_cfg = created_clients[-1].captured_configs[0]
        assert sent_cfg.presence_penalty is None
        assert sent_cfg.frequency_penalty is None
        assert sent_cfg.thinking_config is not None
        assert sent_cfg.thinking_config.thinking_budget == 0

    # 3. stream_chat 중 genai.errors.APIError(400) -> ProviderApiError(status_code=400) 변환 + aclose 보장
    err_client = _FakeAioClient()

    async def _raise_api_err(**_kw: Any) -> Any:
        raise genai_errors.APIError(400, {"error": {"message": "maximum context length exceeded"}})

    err_client.aio.models.generate_content_stream = _raise_api_err
    with patch.object(provider, "_create_client", return_value=err_client):
        with pytest.raises(ProviderApiError) as api_exc:
            async for _ in provider.stream_chat(profile, req, api_key="AIza-test"):
                pass
    assert api_exc.value.status_code == 400
    assert err_client.aclosed is True

    # 4. PostTurnAnalyzer: Gemini 2.5 Flash -> thinking_budget=0, Gemini Thinking(2.5 Pro) -> max_output_tokens >= 4096
    repos = _repos()
    now = datetime.now(timezone.utc).isoformat()
    repos.providers.upsert(ProviderProfileRow(
        id="prov_g", name="Gem", provider_kind="gemini", secret_ref="chitchat:prov_g", enabled=1, timeout_seconds=30,
    ))
    repos.model_cache.upsert(ModelCacheRow(
        id="mc_pro", provider_profile_id="prov_g", model_id="gemini-2.5-pro",
        display_name="Gemini 2.5 Pro", context_window_tokens=1048576, max_output_tokens=65536,
        supported_parameters_json='["temperature", "max_output_tokens"]',
        supports_streaming=1, supports_system_prompt=1, supports_json_mode=1,
        raw_json=json.dumps({"thinking": True}), fetched_at=now,
    ))
    repos.model_profiles.upsert(ModelProfileRow(
        id="mp_pro", name="Pro", provider_profile_id="prov_g", model_id="gemini-2.5-pro", settings_json="{}",
    ))
    repos.user_personas.upsert(UserPersonaRow(id="up_1", name="U", description="D", enabled=1))
    repos.ai_personas.upsert(AIPersonaRow(
        id="ai_1", name="세라", role_name="사서", personality="차분", speaking_style="존댓말", enabled=1,
    ))
    repos.chat_profiles.upsert(ChatProfileRow(
        id="cp_1", name="CP", model_profile_id="mp_pro", ai_persona_ids_json='["ai_1"]',
        lorebook_ids_json="[]", worldbook_ids_json="[]", prompt_order_json="[]", system_base="sys",
    ))

    captured_pta_reqs: list[ChatCompletionRequest] = []

    class _CapPtaAdapter:
        async def stream_chat(self, _p: object, request: ChatCompletionRequest, _k: object):
            captured_pta_reqs.append(request)
            yield ChatStreamChunk(delta=json.dumps({
                "summary": "요약", "outcome": "dialogue",
                "player_commitments": [], "npc_actions": [],
                "established_facts": [], "unresolved_hooks": [],
                "scene_patch": None, "character_updates": [],
            }), finish_reason="stop")

    ks = MagicMock(spec=KeyStore)
    ks.get_key.return_value = "AIza-key"
    dse = DynamicStateEngine()
    chat = ChatService(repos, _StaticRegistry(_CapPtaAdapter()), ks, PromptService(repos), dse)  # type: ignore[arg-type]
    session = chat.create_session("Thinking 분석", "cp_1", "up_1")
    u = chat.save_user_message(session.id, "안녕")
    a = chat.save_assistant_message(session.id, "반가워요")
    pta = PostTurnAnalyzer(repos, _StaticRegistry(_CapPtaAdapter()), ks, dse)
    await pta.analyze_turn(session.id, u.id, a.id, u.content, a.content, 1)
    assert len(captured_pta_reqs) == 1
    assert captured_pta_reqs[0].settings.max_output_tokens >= 4096


# ============================================================
# PROV-H06, PROV-M02: OpenRouter 비채팅 필터 + SSE 미드스트림 에러 + 무공백 data:{...},
#                     LM Studio /api/v0/models(loaded_context_length, embeddings 제외) + 로컬 Bearer 토큰
# ============================================================


@pytest.mark.asyncio
async def test_prov_h06_m02_openrouter_filter_midstream_error_and_lmstudio_v0_bearer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """OpenRouter 비채팅 제외·SSE 에러·무공백 data:, LM Studio /api/v0/models·embeddings 제외·Bearer 토큰 전달."""
    # 1. OpenRouter list_models: output_modalities에 "text" 없는 모델 제외
    class _FakeResp:
        def __init__(self, status_code: int = 200, payload: Any = None, lines: list[str] | None = None) -> None:
            self.status_code = status_code
            self._payload = payload
            self._lines = lines or []

        def raise_for_status(self) -> None:
            if self.status_code >= 400:
                raise httpx.HTTPStatusError("err", request=httpx.Request("GET", "http://x"), response=self)  # type: ignore[arg-type]

        def json(self) -> Any:
            return self._payload

        async def aiter_lines(self):
            for ln in self._lines:
                yield ln

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_a):
            return False

    seen_requests: list[tuple[str, str, dict[str, str]]] = []
    mode = {"case": "or_list"}

    class _RouterFakeClient:
        def __init__(self, **_kw: Any) -> None:
            pass

        async def get(self, url: str, headers: dict[str, str] | None = None):
            seen_requests.append(("GET", url, dict(headers or {})))
            if mode["case"] == "or_list":
                return _FakeResp(200, {
                    "data": [
                        {"id": "vendor/chat-model", "name": "Chat", "context_length": 128000,
                         "architecture": {"output_modalities": ["text"]}, "supported_parameters": ["temperature"]},
                        {"id": "vendor/image-only", "name": "ImgOnly", "context_length": 4096,
                         "architecture": {"output_modalities": ["image"]}, "supported_parameters": []},
                    ]
                })
            if mode["case"] == "lm_v0":
                if url.endswith("/api/v0/models"):
                    return _FakeResp(200, {
                        "data": [
                            {"id": "qwen2.5-14b", "type": "llm", "loaded_context_length": 32768},
                            {"id": "nomic-embed-text", "type": "embeddings", "max_context_length": 2048},
                        ]
                    })
                return _FakeResp(404, {})
            return _FakeResp(200, {"data": []})

        def stream(self, method: str, url: str, headers: dict[str, str] | None = None, json: Any = None):  # noqa: A002
            seen_requests.append((method, url, dict(headers or {})))
            if mode["case"] == "or_midstream_err":
                return _FakeResp(200, lines=[
                    'data:{"choices":[{"delta":{"content":"부분"},"finish_reason":null}]}',
                    'data:{"error":{"code":429,"message":"Provider rate limited mid-stream"}}',
                ])
            if mode["case"] == "lm_finish_err":
                return _FakeResp(200, lines=[
                    'data:{"choices":[{"delta":{"content":"조각"},"finish_reason":"error"}]}',
                ])
            return _FakeResp(200, lines=["data:[DONE]"])

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_a):
            return False

    monkeypatch.setattr(httpx, "AsyncClient", _RouterFakeClient)

    or_profile = ProviderProfileData(
        id="p_or", name="OR", provider_kind="openrouter", base_url="https://openrouter.ai/api/v1",
    )
    or_caps = await OpenRouterProvider().list_models(or_profile, api_key="sk-or-test")
    assert [c.model_id for c in or_caps] == ["vendor/chat-model"]

    # 2. OpenRouter SSE 무공백 data:{...} + 미드스트림 error 객체 -> ProviderApiError(429)
    mode["case"] = "or_midstream_err"
    req = ChatCompletionRequest(
        provider_profile_id="p_or", model_id="vendor/chat-model",
        settings=ModelGenerationSettings(temperature=0.5),
        messages=[ChatCompletionMessage(role="user", content="hi")],
    )
    with pytest.raises(ProviderApiError) as mid_exc:
        async for _ in OpenRouterProvider().stream_chat(or_profile, req, api_key="sk-or-test"):
            pass
    assert mid_exc.value.status_code == 429

    # 3. LM Studio /api/v0/models 우선 조회 (loaded_context_length=32768, embeddings 제외) + Bearer 토큰 전달
    mode["case"] = "lm_v0"
    lm_profile = ProviderProfileData(
        id="p_lm", name="LM", provider_kind="lm_studio", base_url="http://localhost:1234/v1",
    )
    lm_caps = await LMStudioProvider().list_models(lm_profile, api_key="local-secret-token")
    assert [c.model_id for c in lm_caps] == ["qwen2.5-14b"]
    assert lm_caps[0].context_window_tokens == 32768
    v0_call = next(r for r in seen_requests if r[1].endswith("/api/v0/models"))
    assert v0_call[2].get("Authorization") == "Bearer local-secret-token"

    # 4. LM Studio SSE finish_reason == "error" -> ProviderStreamError
    mode["case"] = "lm_finish_err"
    with pytest.raises(ProviderStreamError):
        async for _ in LMStudioProvider().stream_chat(lm_profile, req, api_key="local-secret-token"):
            pass


# ============================================================
# PROV-H07, PROV-H08, PROV-H09, PROV-M03~M05:
# VibeFill capability/json_mode/enabled/실제사유, ChatService WS 세분화 + empty params 차단,
# Provider.enabled 토글/차단, delete_provider DB-first + default_provider_id 정리
# ============================================================


@pytest.mark.asyncio
async def test_prov_h07_h08_h09_m03_m05_vibefill_ws_errors_enabled_and_delete_cleanup(
    tmp_path: Path,
) -> None:
    """VibeFill capability/json_mode/사유 전달, WS 세분화 에러 + empty params, Provider.enabled, delete_provider 정리."""
    repos = _repos()
    ks = KeyStore(app_data_dir=tmp_path)
    now = datetime.now(timezone.utc).isoformat()

    # 1. Provider.enabled API 생성/수정 및 비활성 공급자 test/fetch 차단
    prov_svc = ProviderService(repos, ProviderRegistry(), ks)
    app = create_app()
    app.dependency_overrides[get_repos] = lambda: repos
    app.dependency_overrides[get_provider_service] = lambda: prov_svc
    client = TestClient(app, raise_server_exceptions=False)

    created = client.post("/api/providers", json={
        "name": "DisabledOR",
        "provider_kind": "openrouter",
        "api_key": "sk-or-valid",
        "enabled": False,
    })
    assert created.status_code == 201
    prov_id = created.json()["id"]
    assert created.json()["enabled"] is False

    test_res = client.post(f"/api/providers/{prov_id}/test")
    assert test_res.status_code == 200
    assert test_res.json()["ok"] is False
    assert "비활성" in test_res.json()["message"]

    fetch_res = client.post(f"/api/providers/{prov_id}/fetch-models")
    assert fetch_res.status_code == 422
    assert "비활성" in fetch_res.json()["error"]["message"]

    # LM Studio 선택적 로컬 토큰 저장 확인
    lm_created = client.post("/api/providers", json={
        "name": "LocalAuthLM",
        "provider_kind": "lm_studio",
        "base_url": "http://localhost:1234",
        "api_key": "lm-local-token",
    })
    assert lm_created.status_code == 201
    assert lm_created.json()["has_api_key"] is True
    assert ks.get_key(lm_created.json()["id"], "lm_studio") == "lm-local-token"

    # 2. VibeFillService: 비활성 공급자 차단 -> 활성화 후 model_cache 클램핑 + json_mode=True + 실제 API 오류 사유 전달
    repos.model_cache.upsert(ModelCacheRow(
        id="mc_vf", provider_profile_id=prov_id, model_id="or-small",
        display_name="OR Small", context_window_tokens=8192, max_output_tokens=1024,
        supported_parameters_json="[]",  # 빈 배열 -> optional temperature 제거되어야 함!
        supports_streaming=1, supports_system_prompt=1, supports_json_mode=1,
        raw_json="{}", fetched_at=now,
    ))

    vf_captured: list[ChatCompletionRequest] = []

    class _VfFailAdapter:
        async def stream_chat(self, _p: object, req: ChatCompletionRequest, _k: object):
            vf_captured.append(req)
            raise ProviderApiError("OpenRouter 요청 실패: HTTP 402 (Insufficient credits)", provider_kind="openrouter", status_code=402)
            yield ChatStreamChunk(delta="")  # pragma: no cover

    vf_svc = VibeFillService(repos, _StaticRegistry(_VfFailAdapter()), ks)  # type: ignore[arg-type]
    # 비활성 상태에서 차단
    res_disabled = await vf_svc.generate_persona("신비로운 사서", prov_id, "or-small")
    assert res_disabled.success is False
    assert "비활성" in (res_disabled.error or "")

    # 활성화 후 호출 -> max_output_tokens=1024 클램핑, json_mode=True, temperature=None, 실제 402 사유 전달
    client.put(f"/api/providers/{prov_id}", json={
        "name": "DisabledOR",
        "provider_kind": "openrouter",
        "enabled": True,
    })
    res_402 = await vf_svc.generate_persona("신비로운 사서", prov_id, "or-small")
    assert res_402.success is False
    assert "402" in (res_402.error or "") or "Insufficient credits" in (res_402.error or "")
    assert len(vf_captured) == 1
    assert vf_captured[0].settings.max_output_tokens == 1024
    assert vf_captured[0].settings.temperature is None
    assert vf_captured[0].json_mode is True

    # 3. ChatService + WS _stream_ai_response 세분화 에러 매핑 & empty supported_parameters_json=[] 차단
    repos.model_profiles.upsert(ModelProfileRow(
        id="mp_ws", name="WSModel", provider_profile_id=prov_id, model_id="or-small",
        settings_json='{"temperature": 0.9, "max_output_tokens": 512}',
    ))
    repos.user_personas.upsert(UserPersonaRow(id="up_ws", name="U", description="D", enabled=1))
    repos.ai_personas.upsert(AIPersonaRow(
        id="ai_ws", name="세라", role_name="사서", personality="차분", speaking_style="존댓말", enabled=1,
    ))
    repos.chat_profiles.upsert(ChatProfileRow(
        id="cp_ws", name="CP", model_profile_id="mp_ws", ai_persona_ids_json='["ai_ws"]',
        lorebook_ids_json="[]", worldbook_ids_json="[]", prompt_order_json="[]", system_base="sys",
    ))

    ws_reqs: list[ChatCompletionRequest] = []
    err_mode = {"exc": ProviderApiError("Invalid key", provider_kind="openrouter", status_code=401)}

    class _ErrAdapter:
        async def stream_chat(self, _p: object, req: ChatCompletionRequest, _k: object):
            ws_reqs.append(req)
            raise err_mode["exc"]
            yield ChatStreamChunk(delta="")  # pragma: no cover

    class _FakeWS:
        def __init__(self) -> None:
            self.sent: list[dict[str, Any]] = []

        async def send_json(self, payload: dict[str, Any]) -> None:
            self.sent.append(payload)

    chat_svc = ChatService(repos, _StaticRegistry(_ErrAdapter()), ks, PromptService(repos), DynamicStateEngine())  # type: ignore[arg-type]
    session = chat_svc.create_session("WS 에러 세분화", "cp_ws", "up_ws")

    for exc_obj, expected_code in [
        (ProviderApiError("Invalid key", provider_kind="openrouter", status_code=401), "PROVIDER_AUTH_FAILED"),
        (ProviderApiError("No credits", provider_kind="openrouter", status_code=402), "PROVIDER_PAYMENT_REQUIRED"),
        (ProviderApiError("Model missing", provider_kind="openrouter", status_code=404), "PROVIDER_MODEL_NOT_FOUND"),
        (ProviderApiError("Rate limit", provider_kind="openrouter", status_code=429), "PROVIDER_RATE_LIMITED"),
        (ProviderApiError("Bad param", provider_kind="openrouter", status_code=400), "PROVIDER_BAD_REQUEST"),
        (ProviderConnectionError("Cannot connect", provider_kind="openrouter"), "PROVIDER_CONNECTION_FAILED"),
    ]:
        err_mode["exc"] = exc_obj
        ws = _FakeWS()
        await _stream_ai_response(ws, chat_svc, session.id, "테스트")  # type: ignore[arg-type]
        err_frames = [m for m in ws.sent if m.get("type") == "error"]
        assert len(err_frames) == 1
        assert err_frames[0]["code"] == expected_code

    # supported_parameters_json == "[]" 일 때 temperature가 실제로 제거되었는지 확인 (PROV-M03)
    assert ws_reqs[0].settings.temperature is None

    # 4. PROV-M05: delete_provider() 실행 시 UserPreferences.default_provider_id 고아 정리
    UserPreferences.reset()
    prefs = UserPreferences.instance()
    prefs.load(tmp_path)
    lm_id = lm_created.json()["id"]
    prefs.default_provider_id = lm_id
    prefs.save(tmp_path)
    try:
        assert prov_svc.delete_provider(lm_id) is True
        assert UserPreferences.instance().default_provider_id == ""
        assert ks.get_key(lm_id, "lm_studio") is None
    finally:
        UserPreferences.reset()


@pytest.mark.asyncio
async def test_lmstudio_passes_trust_env_false_bypassing_http_proxy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """LM Studio loopback 호출은 시스템 HTTP_PROXY를 무시하도록 trust_env=False를 전달한다."""
    monkeypatch.setenv("HTTP_PROXY", "http://10.255.255.1:9999")
    monkeypatch.setenv("HTTPS_PROXY", "http://10.255.255.1:9999")

    seen_kwargs: list[dict[str, Any]] = []

    class _FakeResp:
        status_code = 200
        text = "ok"

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return {
                "data": [{"id": "local-qwen", "type": "llm", "loaded_context_length": 4096}],
                "choices": [{"message": {"content": "hello"}, "finish_reason": "stop"}],
            }

    class _FakeAsyncClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            seen_kwargs.append(dict(kwargs))

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
            return False

        async def get(self, url: str, headers: Any = None) -> _FakeResp:
            return _FakeResp()

        async def post(self, url: str, headers: Any = None, json: Any = None) -> _FakeResp:
            return _FakeResp()

    provider = LMStudioProvider()
    profile = ProviderProfileData(
        id="prov_lm_proxy",
        name="LM Studio",
        provider_kind="lm_studio",
        base_url="http://localhost:1234/v1",
        timeout_seconds=15,
    )
    req = ChatCompletionRequest(
        provider_profile_id="prov_lm_proxy",
        model_id="local-qwen",
        messages=[ChatCompletionMessage(role="user", content="ping")],
        settings=ModelGenerationSettings(max_output_tokens=64),
        stream=False,
    )

    with patch("chitchat.providers.lmstudio_provider.httpx.AsyncClient", _FakeAsyncClient):
        health = await provider.validate_connection(profile)
        models = await provider.list_models(profile)
        chunks = [c async for c in provider.stream_chat(profile, req)]

    assert health.ok is True
    assert len(models) == 1
    assert chunks and chunks[0].delta == "hello"
    assert len(seen_kwargs) == 3
    for kw in seen_kwargs:
        assert kw.get("trust_env") is False
        assert kw.get("follow_redirects") is False

