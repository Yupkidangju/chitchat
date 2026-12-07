# src/chitchat/config/settings.py
# [v1.0.0] 앱 설정 관리 (pydantic-settings 기반)
#
# 환경변수와 .env 파일에서 설정을 로딩한다.
# 모든 설정은 AppSettings 인스턴스를 통해 접근한다.

from __future__ import annotations

from pathlib import Path

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from chitchat.config.paths import get_app_data_dir, get_db_path


class AppSettings(BaseSettings):
    """앱 전역 설정.

    환경변수 접두사 CHITCHAT_를 사용한다.
    예: CHITCHAT_LOG_LEVEL=DEBUG

    app_data_dir: 앱 데이터 디렉토리 (OS별 자동 결정, 환경변수로 오버라이드 가능)
    log_level: 로깅 레벨 (기본: INFO)
    default_timeout_seconds: Provider 기본 타임아웃 (기본: 60초)
    """
    model_config = SettingsConfigDict(
        env_prefix="CHITCHAT_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_data_dir: Path = Field(default_factory=get_app_data_dir)
    port: int = Field(default=8000, ge=1, le=65535)
    log_level: str = Field(default="INFO")
    default_timeout_seconds: int = Field(default=60, ge=5, le=300)
    cors_allow_origins: list[str] = Field(
        default=[
            "http://127.0.0.1:8000",
            "http://localhost:8000",
            "http://127.0.0.1",
            "http://localhost",
        ]
    )

    @model_validator(mode="after")
    def sync_port_cors_origins(self) -> AppSettings:
        """비기본 포트 실행 시 CORS/WebSocket 로컬 Origin allowlist를 실행 포트에 맞춘다."""
        if "cors_allow_origins" not in self.model_fields_set and self.port != 8000:
            self.cors_allow_origins = [
                f"http://127.0.0.1:{self.port}",
                f"http://localhost:{self.port}",
                "http://127.0.0.1",
                "http://localhost",
            ]
        return self

    @field_validator("cors_allow_origins")
    @classmethod
    def validate_cors_origins(cls, v: list[str]) -> list[str]:
        """CORS 허용 오리진이 안전한 로컬 오리진인지 검증한다.

        와일드카드('*'), 'null', 외부 호스트 도메인을 거부하여 보안 우회를 방지한다.
        """
        from urllib.parse import urlparse
        for origin in v:
            if origin == "*":
                raise ValueError("CORS allowlist에 와일드카드('*')는 허용되지 않습니다. (보안 정책 실패)")
            if origin == "null":
                raise ValueError("CORS allowlist에 'null'은 허용되지 않습니다. (보안 정책 실패)")

            parsed = urlparse(origin)
            if not parsed.scheme or parsed.scheme not in ("http", "https"):
                raise ValueError(f"CORS allowlist 항목의 scheme이 올바르지 않습니다: {origin}")

            hostname = parsed.hostname
            if not hostname or hostname not in ("localhost", "127.0.0.1"):
                raise ValueError(
                    f"CORS allowlist에 비-로컬 호스트는 허용되지 않습니다: {origin}. "
                    "오직 'localhost' 및 '127.0.0.1' 기반 로컬 Origin만 허용됩니다."
                )
        return v

    @property
    def db_path(self) -> Path:
        """SQLite DB 파일 경로를 반환한다."""
        return get_db_path(self.app_data_dir)

    @property
    def db_url(self) -> str:
        """SQLAlchemy용 SQLite URL을 반환한다."""
        return f"sqlite:///{self.db_path}"
