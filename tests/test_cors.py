# tests/test_cors.py
# [v1.1.2] CORS allowlist 차단 및 허용 검증 격리 자동 테스트
#
# spec.md 및 designs.md에 따른 CORS 허용 Origin 제한 정책(SEC-F001)이
# 정상적으로 동작하는지 FastAPI TestClient를 활용하여 검증한다.
# 본 테스트는 DB 및 Secret 저장소 등 lifespan 로드로 인한 hang 현상을 방지하기 위해(DBG-F004)
# 실제 앱과 100% 동일한 CORS 미들웨어 설정을 복제한 Minimal Mock App을 사용해 격리된 환경에서 검증한다.

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client() -> TestClient:
    """실제 앱과 동일한 CORS 설정을 지닌 Minimal Mock FastAPI 클라이언트를 생성한다."""
    from chitchat.config.settings import AppSettings
    app = FastAPI()
    settings = AppSettings()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allow_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return TestClient(app)


class TestCorsAllowlist:
    """CORS 허용 및 차단 자동 회귀 테스트 스위트."""

    @pytest.mark.parametrize(
        "origin",
        [
            "http://127.0.0.1:8000",
            "http://localhost:8000",
            "http://127.0.0.1",
            "http://localhost",
        ],
    )
    def test_allowed_origins_are_accepted(self, client: TestClient, origin: str) -> None:
        """허용 리스트에 포함된 로컬 Origin은 CORS 요청 시 Access-Control-Allow-Origin 헤더가 반환되는지 검증한다."""
        # 1. 일반 GET 요청 시 CORS 검증
        headers = {"Origin": origin}
        response = client.get("/api/health", headers=headers)
        # CORS 미들웨어가 개입했으므로 정상 응답 시 Access-Control-Allow-Origin 헤더가 요청한 Origin과 일치해야 함
        assert response.headers.get("access-control-allow-origin") == origin

        # 2. Preflight OPTIONS 요청 시 CORS 검증
        preflight_headers = {
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "content-type",
        }
        preflight_response = client.options("/api/health", headers=preflight_headers)
        assert preflight_response.status_code == 200
        assert preflight_response.headers.get("access-control-allow-origin") == origin

    @pytest.mark.parametrize(
        "origin",
        [
            "http://evil.example.com",
            "http://malicious.com",
            "https://google.com",
            "http://localhost:8080",
        ],
    )
    def test_disallowed_origins_are_blocked(self, client: TestClient, origin: str) -> None:
        """비허용 외부 Origin에서 발신된 CORS 요청은 Access-Control-Allow-Origin 헤더가 응답에 포함되지 않음을 검증한다."""
        # 1. 일반 GET 요청 시 CORS 검증
        headers = {"Origin": origin}
        response = client.get("/api/health", headers=headers)
        # 허용되지 않은 Origin이므로 응답 헤더에 access-control-allow-origin이 없어야 함
        assert "access-control-allow-origin" not in response.headers

        # 2. Preflight OPTIONS 요청 시 CORS 검증
        preflight_headers = {
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "content-type",
        }
        preflight_response = client.options("/api/health", headers=preflight_headers)
        # Starlette CORS 미들웨어는 비허용 Origin의 Preflight 요청에 대해 CORS 헤더 없이 응답을 처리함
        assert "access-control-allow-origin" not in preflight_response.headers


class TestCorsBypassValidation:
    """CORS 환경변수 override 우회 방지 validator 검증."""

    def test_wildcard_origin_is_blocked(self) -> None:
        """CORS allowlist에 와일드카드('*')가 포함된 경우 AppSettings 로드가 실패하는지 검증한다."""
        from pydantic import ValidationError
        from chitchat.config.settings import AppSettings

        with pytest.raises(ValidationError) as exc_info:
            AppSettings(cors_allow_origins=["*"])
        assert "와일드카드" in str(exc_info.value)

    def test_null_origin_is_blocked(self) -> None:
        """CORS allowlist에 'null'이 포함된 경우 AppSettings 로드가 실패하는지 검증한다."""
        from pydantic import ValidationError
        from chitchat.config.settings import AppSettings

        with pytest.raises(ValidationError) as exc_info:
            AppSettings(cors_allow_origins=["null"])
        assert "null" in str(exc_info.value)

    def test_invalid_scheme_is_blocked(self) -> None:
        """CORS allowlist에 유효하지 않은 scheme(예: ftp)이 포함된 경우 AppSettings 로드가 실패하는지 검증한다."""
        from pydantic import ValidationError
        from chitchat.config.settings import AppSettings

        with pytest.raises(ValidationError) as exc_info:
            AppSettings(cors_allow_origins=["ftp://localhost"])
        assert "scheme" in str(exc_info.value)

    def test_external_host_is_blocked(self) -> None:
        """CORS allowlist에 외부 호스트(예: evil.com)가 포함된 경우 AppSettings 로드가 실패하는지 검증한다."""
        from pydantic import ValidationError
        from chitchat.config.settings import AppSettings

        with pytest.raises(ValidationError) as exc_info:
            AppSettings(cors_allow_origins=["http://evil.com"])
        assert "비-로컬 호스트" in str(exc_info.value)

    def test_non_default_port_syncs_local_cors_origins(self) -> None:
        """비기본 포트(예: 8001) 설정 시 로컬 Origin allowlist가 해당 포트에 맞게 동기화되는지 검증한다."""
        from chitchat.config.settings import AppSettings

        settings = AppSettings(port=8001)
        assert settings.port == 8001
        assert "http://127.0.0.1:8001" in settings.cors_allow_origins
        assert "http://localhost:8001" in settings.cors_allow_origins
        assert "http://localhost:8000" not in settings.cors_allow_origins

    def test_explicit_cors_origins_override_is_preserved_for_custom_port(self) -> None:
        """cors_allow_origins를 명시한 경우 비기본 포트 자동 동기화가 이를 덮어쓰지 않는지 검증한다."""
        from chitchat.config.settings import AppSettings

        settings = AppSettings(port=8001, cors_allow_origins=["http://localhost:8001"])
        assert settings.cors_allow_origins == ["http://localhost:8001"]
