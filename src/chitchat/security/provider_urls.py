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
    """Credential과 prompt가 전송될 endpoint를 kind별로 제한한다. (PROV-M01 정규화 포함)"""
    provider_kind = cast(ProviderKind, kind)
    candidate = (base_url or "").strip().rstrip("/")
    if provider_kind == "gemini":
        if not candidate:
            return None
        parsed_g = urlsplit(candidate)
        # PROV-M01: 공식 Gemini API 호스트(https://generativelanguage.googleapis.com...) 입력은 안전하게 None으로 정규화
        if (
            parsed_g.scheme.casefold() == "https"
            and (parsed_g.hostname or "").casefold() == "generativelanguage.googleapis.com"
            and not parsed_g.username
            and not parsed_g.password
            and not parsed_g.query
            and not parsed_g.fragment
        ):
            return None
        raise ValueError("Gemini는 custom base URL을 허용하지 않습니다.")

    if provider_kind == "openrouter":
        if not candidate:
            return _OPENROUTER_BASE_URL
        parsed_or = urlsplit(candidate)
        netloc_or = (parsed_or.hostname or "").casefold()
        if parsed_or.port:
            netloc_or = f"{netloc_or}:{parsed_or.port}"
        normalized_or = urlunsplit((
            parsed_or.scheme.casefold(),
            netloc_or,
            parsed_or.path.rstrip("/"),
            parsed_or.query,
            parsed_or.fragment,
        ))
        if (
            parsed_or.username
            or parsed_or.password
            or parsed_or.query
            or parsed_or.fragment
            or normalized_or != _OPENROUTER_BASE_URL
        ):
            raise ValueError("OpenRouter API Key는 공식 HTTPS endpoint로만 전송할 수 있습니다.")
        return _OPENROUTER_BASE_URL

    if provider_kind != "lm_studio":
        raise ValueError(f"지원하지 않는 Provider 종류입니다: {provider_kind}")
    candidate = candidate or "http://localhost:1234/v1"
    parsed = urlsplit(candidate)
    if parsed.scheme.casefold() not in {"http", "https"} or not parsed.hostname:
        raise ValueError("LM Studio endpoint는 loopback http(s) URL이어야 합니다.")
    if parsed.username or parsed.password or parsed.fragment or parsed.query:
        raise ValueError("LM Studio endpoint에 credential, query, fragment를 넣을 수 없습니다.")
    if not _is_loopback_host(parsed.hostname):
        raise ValueError("LM Studio endpoint는 loopback host만 허용합니다.")
    # PROV-M01: 경로가 비어 있으면 /v1을 자동 보정
    path = parsed.path.rstrip("/") or "/v1"
    return urlunsplit((parsed.scheme.casefold(), parsed.netloc, path, "", ""))
