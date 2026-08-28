"""로컬 WebSocket handshake와 frame rate 경계."""

from __future__ import annotations

import ipaddress
from collections import deque
from time import monotonic

MAX_WEBSOCKET_FRAME_BYTES = 32 * 1024
MAX_WEBSOCKET_FRAMES_PER_SECOND = 4


def validate_websocket_peer(
    *, origin: str | None, client_host: str | None, allowed_origins: set[str],
) -> None:
    if origin is None or origin not in allowed_origins:
        raise ValueError("허용되지 않은 WebSocket Origin입니다.")
    try:
        address = ipaddress.ip_address(client_host or "")
    except ValueError as exc:
        raise ValueError("WebSocket client가 loopback 주소가 아닙니다.") from exc
    if not address.is_loopback:
        raise ValueError("WebSocket client가 loopback 주소가 아닙니다.")


class FrameRateLimiter:
    """고정 1초 window의 작은 session-local burst limiter."""

    def __init__(self) -> None:
        self._received_at: deque[float] = deque()

    def check(self, frame: str) -> None:
        if len(frame.encode("utf-8")) > MAX_WEBSOCKET_FRAME_BYTES:
            raise ValueError("WebSocket frame이 32 KiB 상한을 초과했습니다.")
        now = monotonic()
        while self._received_at and now - self._received_at[0] >= 1.0:
            self._received_at.popleft()
        if len(self._received_at) >= MAX_WEBSOCKET_FRAMES_PER_SECOND:
            raise ValueError("WebSocket frame rate limit을 초과했습니다.")
        self._received_at.append(now)
