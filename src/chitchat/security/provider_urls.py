"""Provider 종류별 base URL egress 정책."""

from __future__ import annotations

import ipaddress
from typing import cast
from urllib.parse import urlsplit, urlunsplit

from chitchat.domain.provider_contracts import ProviderKind

_OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
_LOOPBACK_NAMES = {"localhost", "localhost.localdomain"}


def _is_loopback_host(hostname: str) -> bool:
    lowered = hostname.rstrip(".").casefold()
    if lowered in _LOOPBACK_NAMES:
        return True
    try:
        return ipaddress.ip_address(lowered).is_loopback
    except ValueError:
        return False


def validate_provider_base_url(kind: ProviderKind | str, base_url: str | None) -> str | None:
    """Credential과 prompt가 전송될 endpoint를 kind별로 제한한다."""
    provider_kind = cast(ProviderKind, kind)
    if provider_kind == "gemini":
        if base_url not in (None, ""):
            raise ValueError("Gemini는 custom base URL을 허용하지 않습니다.")
        return None

    candidate = (base_url or "").strip().rstrip("/")
    if provider_kind == "openrouter":
        if candidate and candidate != _OPENROUTER_BASE_URL:
            raise ValueError("OpenRouter API Key는 공식 HTTPS endpoint로만 전송할 수 있습니다.")
        return _OPENROUTER_BASE_URL

    if provider_kind != "lm_studio":
        raise ValueError(f"지원하지 않는 Provider 종류입니다: {provider_kind}")
    candidate = candidate or "http://localhost:1234/v1"
    parsed = urlsplit(candidate)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("LM Studio endpoint는 loopback http(s) URL이어야 합니다.")
    if parsed.username or parsed.password or parsed.fragment or parsed.query:
        raise ValueError("LM Studio endpoint에 credential, query, fragment를 넣을 수 없습니다.")
    if not _is_loopback_host(parsed.hostname):
        raise ValueError("LM Studio endpoint는 loopback host만 허용합니다.")
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path.rstrip("/"), "", ""))
