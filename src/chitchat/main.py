# src/chitchat/main.py
# [v1.0.0] FastAPI 서버 엔트리포인트
#
# [v0.3.0 → v1.0.0 변경사항]
# - PySide6 QApplication 엔트리포인트 제거
# - FastAPI + Uvicorn 서버로 전환
# - 삭제 사유: 데스크톱 앱에서 웹 앱으로 아키텍처 전환
# - 삭제 버전: v1.0.0
# [v1.0.0] PyInstaller 패키징 지원 추가
# - multiprocessing.freeze_support() 호출 (Windows 무한 프로세스 방지)
# - 서버 시작 후 브라우저 자동 오픈

from __future__ import annotations

import argparse
import io
import multiprocessing
import os
import socket
import sys
import threading
import webbrowser

import uvicorn


def _is_port_available(port: int, host: str = "127.0.0.1") -> bool:
    """대상 호스트/포트에 실제 바인딩 가능한지 확인한다."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.2)
        if probe.connect_ex((host, port)) == 0:
            return False
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind((host, port))
            return True
        except OSError:
            return False


def _find_available_port(start_port: int = 8001, end_port: int = 8099) -> int | None:
    """사용 가능한 첫 번째 로컬 포트를 찾는다."""
    for candidate in range(start_port, end_port + 1):
        if _is_port_available(candidate):
            return candidate
    return None


_EXPLICIT_PORT = False
_PORT_FALLBACK_FROM: int | None = None
_OPEN_BROWSER = True


def _configure_startup_options() -> None:
    """직접 실행(__main__) 시 CLI 인자(--port, --no-browser) 및 기본 포트 충돌 폴백을 해석한다."""
    global _EXPLICIT_PORT, _PORT_FALLBACK_FROM, _OPEN_BROWSER

    parser = argparse.ArgumentParser(description="chitchat 로컬 AI 채팅 서버")
    parser.add_argument("--port", type=int, default=None, help="서버 바인딩 포트 (기본값: 8000)")
    parser.add_argument("--no-browser", action="store_true", help="시작 시 브라우저 자동 열기 생략")
    args = parser.parse_args()

    if args.no_browser:
        _OPEN_BROWSER = False

    if args.port is not None:
        if not (1 <= args.port <= 65535):
            print(f"\n  ✗ 유효하지 않은 포트 번호입니다: {args.port} (1~65535)\n", file=sys.stderr)
            sys.exit(2)
        os.environ["CHITCHAT_PORT"] = str(args.port)
        _EXPLICIT_PORT = True
        return

    env_port = os.environ.get("CHITCHAT_PORT", "").strip()
    if env_port:
        _EXPLICIT_PORT = True
        return

    if not _is_port_available(8000):
        fallback = _find_available_port(8001, 8099)
        if fallback is not None:
            os.environ["CHITCHAT_PORT"] = str(fallback)
            _PORT_FALLBACK_FROM = 8000


def _configure_windows_console() -> None:
    """Windows cmd/PowerShell 환경에서 VT100 ANSI 색상과 UTF-8 콘솔 출력을 활성화한다."""
    if os.name == "nt":
        os.system("")
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="replace")


if __name__ == "__main__":
    # [v1.0.0] PyInstaller 패키징 시 Windows에서 무한 프로세스 생성 방지
    multiprocessing.freeze_support()
    _configure_windows_console()
    # app.py가 모듈 임포트 시 AppSettings()를 평가하므로 그 전에 CHITCHAT_PORT를 확정한다.
    _configure_startup_options()

from chitchat.api.app import APP_DATA_DIR, create_app  # noqa: E402
from chitchat.config.settings import AppSettings  # noqa: E402
from chitchat.logging_config import setup_logging  # noqa: E402

# 로깅 초기화
APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
(APP_DATA_DIR / "logs").mkdir(parents=True, exist_ok=True)
setup_logging(APP_DATA_DIR)

# FastAPI 앱 생성
app = create_app()


def _open_browser(port: int) -> None:
    """서버 시작 후 브라우저를 자동으로 열어준다.

    1초 대기 후 브라우저를 열어 Uvicorn 시작 시간을 확보한다.
    """
    import time
    time.sleep(1.0)
    webbrowser.open(f"http://localhost:{port}")


def main() -> None:
    """chitchat 서버를 시작한다.

    기본 포트 8000(또는 CHITCHAT_PORT / --port)에서 localhost에 바인딩한다.
    브라우저에서 http://localhost:{port} 으로 접속하여 사용한다.
    """
    from chitchat import __version__

    port = AppSettings().port
    if _EXPLICIT_PORT and not _is_port_available(port):
        print(
            f"\n  ✗ 포트 {port}이(가) 이미 다른 프로세스에서 사용 중입니다."
            f"\n    다른 포트로 실행하려면 --port 8001 또는 CHITCHAT_PORT=8001 을 사용하세요.\n",
            file=sys.stderr,
        )
        sys.exit(3)

    if _PORT_FALLBACK_FROM is not None:
        print(f"\n  △ 포트 {_PORT_FALLBACK_FROM}이(가) 이미 사용 중이어서 포트 {port}번으로 시작합니다.")

    print(f"\n  [chitchat] v{__version__} — http://localhost:{port}\n")

    # 브라우저 자동 오픈 (별도 스레드로 Uvicorn 시작 차단 방지)
    if _OPEN_BROWSER:
        threading.Thread(target=_open_browser, args=(port,), daemon=True).start()

    uvicorn.run(
        app,
        host="127.0.0.1",
        port=port,
        reload=False,
        log_level="info",
        ws_max_size=32 * 1024,
        ws_ping_interval=20.0,
        ws_ping_timeout=20.0,
    )


if __name__ == "__main__":
    main()
