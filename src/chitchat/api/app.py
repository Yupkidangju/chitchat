# src/chitchat/api/app.py
# [v1.0.0] FastAPI 앱 인스턴스 및 라이프사이클
#
# PySide6 QApplication을 대체하는 FastAPI 서버 진입점.
# CORS 설정, 라이프사이클 이벤트, 라우터 등록, 정적 파일 서빙을 담당한다.

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path
import typing
from typing import AsyncGenerator

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError

from chitchat.config.user_preferences import UserPreferences
from chitchat.config.settings import AppSettings
from chitchat.config.paths import ensure_app_dirs
from chitchat.db.engine import create_db_engine, create_session_factory
from chitchat.db.migrations import run_migrations
from chitchat.i18n.translator import Translator
from chitchat import __version__

logger = logging.getLogger(__name__)

# [v1.1.1] 앱 데이터 디렉토리 — AppSettings에서 OS별 경로를 가져온다.
# spec.md §3.3: Linux → ${XDG_DATA_HOME}/chitchat/, Windows → %APPDATA%/chitchat/
_settings = AppSettings()
APP_DATA_DIR = _settings.app_data_dir

# [v1.1.1] 기존 경로 호환 — ~/.chitchat에서 마이그레이션
_LEGACY_DATA_DIR = Path.home() / ".chitchat"


def _migrate_legacy_data(new_dir: Path) -> None:
    """기존 ~/.chitchat/chitchat.db가 존재하면 새 경로로 복사한다.

    [v1.1.1] 경로 전환 시 데이터 유실을 방지한다.
    기존 파일명(chitchat.db)을 새 파일명(chitchat.sqlite3)으로 매핑한다.
    새 경로에 이미 DB가 존재하면 마이그레이션을 건너뛴다.
    """
    import shutil
    legacy_db = _LEGACY_DATA_DIR / "chitchat.db"
    new_db = _settings.db_path  # chitchat.sqlite3

    if legacy_db.exists() and not new_db.exists():
        new_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(legacy_db, new_db)
        logger.info(
            "기존 DB 마이그레이션 완료: %s → %s",
            legacy_db, new_db,
        )
        # 설정 파일도 복사
        legacy_settings = _LEGACY_DATA_DIR / "settings.json"
        new_settings = new_dir / "settings.json"
        if legacy_settings.exists() and not new_settings.exists():
            shutil.copy2(legacy_settings, new_settings)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """FastAPI 라이프사이클 관리.

    시작 시 DB 엔진 생성, 마이그레이션, 서비스 레지스트리 초기화를 수행한다.
    종료 시 DB 커넥션을 정리한다.
    """
    # [v1.1.1] 앱 데이터 디렉토리 보장 + 기존 경로 마이그레이션
    ensure_app_dirs(APP_DATA_DIR)
    _migrate_legacy_data(APP_DATA_DIR)

    # DB 마이그레이션 후 엔진 생성
    # [v1.0.0] run_migrations는 SQLite 잠금 데드락 방지를 위해 db_path를 직접 받는다.
    # 마이그레이션 완료 후 engine과 session_factory를 생성한다.
    db_path = _settings.db_path
    run_migrations(db_path)
    engine = create_db_engine(db_path)
    session_factory = create_session_factory(engine)

    # 사용자 설정 로드 및 i18n 초기화
    prefs = UserPreferences.instance()
    prefs.load(APP_DATA_DIR)
    translator = Translator.instance()
    translator.set_locale(prefs.ui_locale)

    # [v1.0.0] 서비스 레지스트리 초기화
    from chitchat.db.repositories import RepositoryRegistry
    from chitchat.providers.registry import ProviderRegistry
    from chitchat.secrets.key_store import KeyStore
    from chitchat.services.chat_service import ChatService
    from chitchat.services.dynamic_state_engine import DynamicStateEngine
    from chitchat.services.prompt_service import PromptService
    from chitchat.services.provider_service import ProviderService
    from chitchat.services.vibe_fill_service import VibeFillService
    from chitchat.services.profile_service import ProfileService

    repos = RepositoryRegistry(session_factory)
    key_store = KeyStore(APP_DATA_DIR)
    provider_registry = ProviderRegistry()
    provider_service = ProviderService(repos, provider_registry, key_store)
    prompt_service = PromptService(repos)
    dynamic_state_engine = DynamicStateEngine()
    # [v1.2.0] ChatService에 PostTurnAnalyzer 및 DynamicStateEngine 주입
    from chitchat.services.post_turn_analyzer import PostTurnAnalyzer
    post_turn_analyzer = PostTurnAnalyzer(
        repos, provider_registry, key_store, dynamic_state_engine
    )
    chat_service = ChatService(
        repos, provider_registry, key_store, prompt_service, dynamic_state_engine, post_turn_analyzer
    )
    # FD-09 / MED-03: 서버 비정상 종료로 streaming 상태에 고착된 세션을 기동 시 stopped로 일괄 복구
    recovered_count = chat_service.recover_stuck_streaming_sessions()
    if recovered_count:
        logger.warning("기동 시 streaming 고착 세션 %d건을 stopped로 복구했습니다.", recovered_count)
    vibe_fill_service = VibeFillService(repos, provider_registry, key_store)
    profile_service = ProfileService(repos)

    # 앱 상태에 공유 객체 저장 (라우터에서 접근)
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.app_data_dir = APP_DATA_DIR
    app.state.user_preferences = prefs
    app.state.repos = repos
    app.state.provider_service = provider_service
    app.state.chat_service = chat_service
    app.state.vibe_fill_service = vibe_fill_service
    app.state.dynamic_state_engine = dynamic_state_engine
    app.state.profile_service = profile_service

    logger.info("chitchat v%s 서버 시작 — DB: %s", __version__, db_path)

    yield

    # 종료 정리
    engine.dispose()
    logger.info("chitchat 서버 종료")


def create_app() -> FastAPI:
    """FastAPI 앱 인스턴스를 생성하고 라우터를 등록한다."""
    app = FastAPI(
        title="chitchat",
        version=__version__,
        description="VibeSmith-powered dynamic persona AI roleplay chat platform",
        lifespan=lifespan,
    )

    def _safe_validation_message(err: dict[str, typing.Any]) -> str:
        err_type = str(err.get("type", ""))
        raw_msg = str(err.get("msg", ""))
        if err_type == "missing":
            return "필수 입력 항목입니다."
        if err_type == "string_too_short":
            return "입력 길이가 최소 기준보다 짧습니다."
        if err_type == "string_too_long":
            return "입력 길이가 최대 허용치를 초과했습니다."
        if err_type in {"too_short", "list_too_short"}:
            return "항목 개수가 최소 기준보다 적습니다."
        if err_type in {"too_long", "list_too_long"}:
            return "항목 개수가 최대 허용치를 초과했습니다."
        if err_type in {"greater_than_equal", "less_than_equal", "greater_than", "less_than"}:
            return "허용된 숫자 범위를 벗어났습니다."
        if err_type == "value_error" and raw_msg.startswith("Value error, "):
            return raw_msg[len("Value error, "):][:200]
        return "입력 형식이 올바르지 않습니다."

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        _request: Request, exc: RequestValidationError,
    ) -> JSONResponse:
        # FD-06 / HIGH-10: 안전한 field 경로와 한국어 사유 메시지를 구조화 반환
        details = [
            {
                "field": ".".join(str(part) for part in err.get("loc", ())),
                "message": _safe_validation_message(err),
            }
            for err in exc.errors()[:20]
        ]
        summary_msg = details[0]["message"] if details else "요청 값이 유효하지 않습니다."
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": summary_msg,
                    "details": details,
                }
            },
        )

    @app.exception_handler(ValueError)
    async def value_error_handler(_request: Request, exc: ValueError) -> JSONResponse:
        # FD-06 / R2-M06: 도메인 ValueError만 안전 반환하고 JSONDecodeError/UnicodeError/내부 파서 원문은 마스킹
        import json as _json
        import re as _re

        msg = str(exc).strip()
        is_internal_value_err = isinstance(exc, (_json.JSONDecodeError, UnicodeError)) or bool(
            _re.search(
                r"(invalid literal for|could not convert|values to unpack|invalid isoformat|expecting value|traceback|file \"|/[a-zA-Z0-9_.-]+/)",
                msg,
                _re.IGNORECASE,
            )
        )
        safe_msg = (
            "요청 값이 유효하지 않습니다."
            if is_internal_value_err or not msg or "\n" in msg
            else msg[:300]
        )
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "VALIDATION_ERROR", "message": safe_msg}},
        )

    @app.exception_handler(LookupError)
    async def lookup_error_handler(_request: Request, _exc: LookupError) -> JSONResponse:
        # FD-06 / HIGH-10: LookupError / KeyError -> 404 (내부 키 미노출)
        return JSONResponse(
            status_code=404,
            content={"error": {"code": "NOT_FOUND", "message": "요청한 리소스를 찾을 수 없습니다."}},
        )

    @app.exception_handler(IntegrityError)
    async def integrity_error_handler(_request: Request, _exc: IntegrityError) -> JSONResponse:
        # FD-06 / HIGH-10: SQLAlchemy IntegrityError -> 409 (SQL 원문 미노출)
        return JSONResponse(
            status_code=409,
            content={
                "error": {
                    "code": "CONFLICT",
                    "message": "데이터 무결성 제약 또는 참조 충돌이 발생했습니다.",
                }
            },
        )

    @app.exception_handler(HTTPException)
    async def http_error_handler(_request: Request, exc: HTTPException) -> JSONResponse:
        code = {
            404: "NOT_FOUND", 409: "CONFLICT", 413: "PAYLOAD_TOO_LARGE",
            422: "VALIDATION_ERROR",
        }.get(exc.status_code, "REQUEST_ERROR")
        message = exc.detail if isinstance(exc.detail, str) else "요청을 처리할 수 없습니다."
        return JSONResponse(status_code=exc.status_code, content={"error": {"code": code, "message": message}})

    @app.exception_handler(Exception)
    async def internal_error_handler(_request: Request, exc: Exception) -> JSONResponse:
        logger.error("처리되지 않은 API 오류: %s", type(exc).__name__)
        return JSONResponse(
            status_code=500,
            content={"error": {"code": "INTERNAL_ERROR", "message": "내부 오류가 발생했습니다."}},
        )

    # CORS 설정 (로컬 개발용)
    # [v1.1.2] 보안 결함 수정 (SEC-F001): 무인증 로컬 API의 외부 CSRF 공격 표면을 차단하기 위해 CORS 허용 Origin을 자체 로컬 Origin으로 제한함
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_settings.cors_allow_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    from starlette.middleware.base import BaseHTTPMiddleware
    from starlette.responses import Response

    class SecurityHeadersMiddleware(BaseHTTPMiddleware):
        async def dispatch(
            self, request: Request, call_next: typing.Callable[..., typing.Awaitable[Response]]
        ) -> Response:
            response: Response = await call_next(request)
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; connect-src 'self' ws://127.0.0.1:* ws://localhost:*; "
                "img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; "
                "object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
            )
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["Referrer-Policy"] = "no-referrer"
            return response

    app.add_middleware(SecurityHeadersMiddleware)

    # [v1.1.1] 개발 환경에서 정적 파일 캐시 방지 미들웨어
    # 브라우저가 오래된 JS/CSS를 캐시하여 변경이 반영되지 않는 문제를 방지한다.
    import sys
    if not getattr(sys, "frozen", False):
        class NoCacheMiddleware(BaseHTTPMiddleware):
            """정적 파일(JS/CSS)에 Cache-Control: no-store 헤더를 추가한다."""
            async def dispatch(
                self, request: Request, call_next: typing.Callable[..., typing.Awaitable[Response]]
            ) -> Response:
                response: Response = await call_next(request)
                path = request.url.path
                if path.endswith(('.js', '.css', '.html')):
                    response.headers["Cache-Control"] = "no-store, must-revalidate"
                return response

        app.add_middleware(NoCacheMiddleware)

    # API 라우터 등록
    from chitchat.api.routes import (  # noqa: E402
        chat,
        health,
        personas,
        profiles,
        providers,
        settings,
    )

    app.include_router(health.router, prefix="/api", tags=["health"])
    app.include_router(providers.router, prefix="/api", tags=["providers"])
    app.include_router(personas.router, prefix="/api", tags=["personas"])
    app.include_router(profiles.router, prefix="/api", tags=["profiles"])
    app.include_router(chat.router, prefix="/api", tags=["chat"])
    app.include_router(settings.router, prefix="/api", tags=["settings"])

    # 프론트엔드 정적 파일 서빙
    # [v1.0.0] PyInstaller 번들 환경에서는 sys._MEIPASS 기준으로 frontend를 찾는다.
    import sys
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        # PyInstaller 번들 환경 — _MEIPASS/frontend 경로 사용
        frontend_dir = Path(sys._MEIPASS) / "frontend"
    else:
        # 개발 환경 — 프로젝트 루트/frontend 경로 사용
        frontend_dir = Path(__file__).parent.parent.parent.parent / "frontend"
    if frontend_dir.exists():
        app.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")
        logger.info("프론트엔드 정적 파일 마운트: %s", frontend_dir)

    return app
