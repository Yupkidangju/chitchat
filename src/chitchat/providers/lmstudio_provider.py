# src/chitchat/providers/lmstudio_provider.py
# [v1.0.0] LM Studio Provider adapter
#
# httpx를 사용하여 로컬 LM Studio 서버에 접근한다.
# spec.md §10.3: token limit 미제공 시 기본값 context=8192, output=2048 적용.
# LM Studio는 API Key가 불필요하다 (secret_ref = None).
# ChatProvider Protocol의 4개 메서드를 구현한다.

from __future__ import annotations

import json
import logging
import time
from collections.abc import AsyncIterator
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit

import httpx

from chitchat.domain.provider_contracts import (
    ChatCompletionRequest,
    ChatStreamChunk,
    ModelCapability,
    ProviderHealth,
    ProviderKind,
    ProviderProfileData,
)
from chitchat.providers.base import (
    ProviderApiError,
    ProviderConnectionError,
    ProviderStreamError,
)
from chitchat.providers.capability_mapper import map_lmstudio_model
from chitchat.security.provider_urls import validate_provider_base_url

logger = logging.getLogger(__name__)

# LM Studio 기본 URL
_DEFAULT_BASE_URL = "http://localhost:1234/v1"


class LMStudioProvider:
    """LM Studio Provider adapter.

    httpx AsyncClient를 사용하여 로컬 LM Studio 서버와 통신한다.
    API Key가 불필요하며, base_url로 서버 주소를 변경할 수 있다.
    """

    provider_kind: ProviderKind = "lm_studio"

    def _get_base_url(self, profile: ProviderProfileData) -> str:
        """Provider 프로필에서 base_url을 결정한다."""
        return validate_provider_base_url("lm_studio", profile.base_url) or _DEFAULT_BASE_URL

    @staticmethod
    def _get_headers(api_key: str | None) -> dict[str, str]:
        """PROV-M02: 선택적 로컬 Bearer 토큰을 헤더에 포함한다."""
        headers = {"Content-Type": "application/json"}
        if api_key and api_key.strip():
            headers["Authorization"] = f"Bearer {api_key.strip()}"
        return headers

    @staticmethod
    def _get_api_v0_models_url(base_url: str) -> str:
        """LM Studio 네이티브 /api/v0/models 엔드포인트 URL을 계산한다."""
        parsed = urlsplit(base_url)
        return urlunsplit((parsed.scheme, parsed.netloc, "/api/v0/models", "", ""))

    async def validate_connection(
        self,
        profile: ProviderProfileData,
        api_key: str | None = None,
    ) -> ProviderHealth:
        """LM Studio 서버 연결 상태를 확인한다. (선택적 로컬 토큰 전달 지원)"""
        checked_at = datetime.now(timezone.utc).isoformat()
        base_url = self._get_base_url(profile)
        headers = self._get_headers(api_key)
        start = time.monotonic()

        try:
            async with httpx.AsyncClient(
                timeout=profile.timeout_seconds, follow_redirects=False, trust_env=False,
            ) as client:
                resp = await client.get(f"{base_url}/models", headers=headers)
                latency = int((time.monotonic() - start) * 1000)

                if resp.status_code == 200:
                    data = resp.json().get("data", [])
                    return ProviderHealth(
                        ok=True,
                        provider_kind="lm_studio",
                        checked_at_iso=checked_at,
                        message=f"연결 성공. {len(data)}개 모델 로딩됨.",
                        latency_ms=latency,
                    )
                else:
                    return ProviderHealth(
                        ok=False,
                        provider_kind="lm_studio",
                        checked_at_iso=checked_at,
                        message=f"HTTP {resp.status_code}: {resp.text[:200]}",
                        latency_ms=latency,
                    )
        except httpx.ConnectError:
            latency = int((time.monotonic() - start) * 1000)
            return ProviderHealth(
                ok=False,
                provider_kind="lm_studio",
                checked_at_iso=checked_at,
                message=f"LM Studio 서버에 연결할 수 없습니다: {base_url}. "
                        f"LM Studio가 실행 중인지 확인하세요.",
                latency_ms=latency,
            )
        except Exception as e:
            latency = int((time.monotonic() - start) * 1000)
            return ProviderHealth(
                ok=False,
                provider_kind="lm_studio",
                checked_at_iso=checked_at,
                message=f"연결 실패: {e}",
                latency_ms=latency,
            )

    async def list_models(
        self,
        profile: ProviderProfileData,
        api_key: str | None = None,
    ) -> list[ModelCapability]:
        """LM Studio에 로딩된 모델 목록을 조회한다. (PROV-M02: /api/v0/models 우선, /v1/models 폴백)"""
        base_url = self._get_base_url(profile)
        headers = self._get_headers(api_key)
        v0_url = self._get_api_v0_models_url(base_url)

        try:
            async with httpx.AsyncClient(
                timeout=profile.timeout_seconds, follow_redirects=False, trust_env=False,
            ) as client:
                data: list[dict[str, object]] | None = None
                try:
                    v0_resp = await client.get(v0_url, headers=headers)
                    if v0_resp.status_code == 200:
                        v0_json = v0_resp.json()
                        v0_data = v0_json.get("data") if isinstance(v0_json, dict) else None
                        if isinstance(v0_data, list):
                            # 임베딩 모델 제외
                            data = [
                                m for m in v0_data
                                if isinstance(m, dict) and str(m.get("type") or "").casefold() != "embeddings"
                            ]
                except httpx.ConnectError:
                    raise
                except Exception:
                    data = None

                if data is None:
                    resp = await client.get(f"{base_url}/models", headers=headers)
                    resp.raise_for_status()
                    v1_json = resp.json()
                    raw_v1 = v1_json.get("data", []) if isinstance(v1_json, dict) else []
                    data = [m for m in raw_v1 if isinstance(m, dict)]

            capabilities = [map_lmstudio_model(m) for m in data]
            logger.info("LM Studio 모델 %d개 조회 완료.", len(capabilities))
            return capabilities

        except httpx.ConnectError as e:
            raise ProviderConnectionError(
                f"LM Studio 서버에 연결할 수 없습니다: {base_url}",
                provider_kind="lm_studio",
            ) from e
        except httpx.HTTPStatusError as e:
            raise ProviderApiError(
                f"LM Studio 모델 목록 조회 실패: HTTP {e.response.status_code}",
                provider_kind="lm_studio",
                status_code=e.response.status_code,
            ) from e
        except Exception as e:
            raise ProviderApiError(
                f"LM Studio 모델 목록 조회 실패: {e}",
                provider_kind="lm_studio",
            ) from e

    async def get_model_capability(
        self,
        profile: ProviderProfileData,
        model_id: str,
        api_key: str | None = None,
    ) -> ModelCapability:
        """특정 LM Studio 모델의 capability를 반환한다."""
        models = await self.list_models(profile, api_key)
        for cap in models:
            if cap.model_id == model_id:
                return cap
        raise ProviderApiError(
            f"LM Studio에서 모델을 찾을 수 없습니다: {model_id}",
            provider_kind="lm_studio",
        )

    async def stream_chat(
        self,
        profile: ProviderProfileData,
        request: ChatCompletionRequest,
        api_key: str | None = None,
    ) -> AsyncIterator[ChatStreamChunk]:
        """LM Studio 스트리밍 채팅 응답을 반환한다.

        OpenAI-compatible API를 사용한다.
        LM Studio는 API Key가 필요 없으므로 Authorization 헤더를 생략한다.
        """
        base_url = self._get_base_url(profile)

        body: dict[str, object] = {
            "model": request.model_id,
            "messages": [
                {"role": m.role, "content": m.content}
                for m in request.messages
            ],
            "stream": request.stream,
        }

        # 생성 설정 추가
        settings = request.settings
        if settings.temperature is not None:
            body["temperature"] = settings.temperature
        if settings.top_p is not None:
            body["top_p"] = settings.top_p
        if settings.top_k is not None:
            body["top_k"] = settings.top_k
        if settings.max_output_tokens:
            body["max_tokens"] = settings.max_output_tokens
        if settings.presence_penalty is not None:
            body["presence_penalty"] = settings.presence_penalty
        if settings.frequency_penalty is not None:
            body["frequency_penalty"] = settings.frequency_penalty
        if settings.seed is not None:
            body["seed"] = settings.seed
        if settings.stop:
            body["stop"] = settings.stop
        if request.json_mode:
            body["response_format"] = {"type": "json_object"}

        headers = self._get_headers(api_key)
        try:
            async with httpx.AsyncClient(
                timeout=profile.timeout_seconds, follow_redirects=False, trust_env=False,
            ) as client:
                if not request.stream:
                    resp = await client.post(
                        f"{base_url}/chat/completions",
                        headers=headers,
                        json=body,
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    choices = data.get("choices") or []
                    content = ""
                    finish_reason = None
                    if choices:
                        msg = choices[0].get("message") or {}
                        content = msg.get("content") or ""
                        finish_reason = choices[0].get("finish_reason")
                    yield ChatStreamChunk(
                        delta=content,
                        finish_reason=finish_reason,
                        usage=data.get("usage"),
                        raw=data,
                    )
                    return

                async with client.stream(
                    "POST",
                    f"{base_url}/chat/completions",
                    headers=headers,
                    json=body,
                ) as resp:
                    resp.raise_for_status()
                    async for line in resp.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        data_str = line[5:].lstrip()
                        if data_str.strip() == "[DONE]":
                            break

                        try:
                            data = json.loads(data_str)
                        except json.JSONDecodeError:
                            continue

                        # PROV-H06: SSE 미드-스트림 error 객체 감지 시 즉시 예외 전파
                        err_obj = data.get("error")
                        if err_obj:
                            if isinstance(err_obj, dict):
                                raw_code = err_obj.get("code")
                                status_code = raw_code if isinstance(raw_code, int) else None
                                msg = str(err_obj.get("message") or err_obj)[:240]
                                raise ProviderApiError(
                                    f"LM Studio 스트리밍 오류: {msg}",
                                    provider_kind="lm_studio",
                                    status_code=status_code,
                                )
                            raise ProviderStreamError(
                                f"LM Studio 스트리밍 오류: {str(err_obj)[:240]}",
                                provider_kind="lm_studio",
                            )

                        choices = data.get("choices") or []
                        usage = data.get("usage")
                        # FD-12: choices가 빈 마지막 usage-only SSE 청크도 손실 없이 전달
                        if not choices:
                            if usage:
                                yield ChatStreamChunk(
                                    delta="",
                                    finish_reason=None,
                                    usage=usage,
                                    raw=data,
                                )
                            continue

                        choice = choices[0]
                        delta = choice.get("delta") or {}
                        content = delta.get("content", "")
                        finish_reason = choice.get("finish_reason")
                        if finish_reason == "error":
                            raise ProviderStreamError(
                                "LM Studio 스트리밍 도중 오류가 발생했습니다.",
                                provider_kind="lm_studio",
                            )

                        yield ChatStreamChunk(
                            delta=content or "",
                            finish_reason=finish_reason,
                            usage=usage,
                            raw=data,
                        )

        except (ProviderApiError, ProviderConnectionError, ProviderStreamError):
            raise
        except httpx.HTTPStatusError as e:
            # R2-H06: HTTP 상태코드와 안전하게 요약된 에러 메시지를 담은 ProviderApiError 전파
            summary = await _summarize_http_error(e.response)
            raise ProviderApiError(
                f"LM Studio 요청 실패: HTTP {e.response.status_code}"
                + (f" ({summary})" if summary else ""),
                provider_kind="lm_studio",
                status_code=e.response.status_code,
            ) from e
        except httpx.ConnectError as e:
            raise ProviderStreamError(
                f"LM Studio 서버에 연결할 수 없습니다: {base_url}",
                provider_kind="lm_studio",
            ) from e
        except Exception as e:
            raise ProviderStreamError(
                f"LM Studio 스트리밍 실패: {e}",
                provider_kind="lm_studio",
            ) from e


async def _summarize_http_error(response: httpx.Response) -> str:
    """HTTP 오류 응답 본문에서 안전한 에러 코드/메시지 요약(<=240자)을 추출한다."""
    raw_text = ""
    try:
        raw_bytes = await response.aread()
        raw_text = raw_bytes.decode("utf-8", errors="ignore")
    except Exception:
        try:
            raw_text = response.text or ""
        except Exception:
            raw_text = ""
    raw_text = raw_text.strip()
    if not raw_text:
        return ""
    try:
        parsed = json.loads(raw_text)
        if isinstance(parsed, dict):
            err_obj = parsed.get("error")
            if isinstance(err_obj, dict):
                parts = [str(err_obj.get(k)) for k in ("code", "message") if err_obj.get(k)]
                if parts:
                    return " ".join(parts).strip()[:240]
            elif isinstance(err_obj, str) and err_obj.strip():
                return err_obj.strip()[:240]
            msg = parsed.get("message")
            if isinstance(msg, str) and msg.strip():
                return msg.strip()[:240]
    except Exception:
        pass
    return " ".join(raw_text.split())[:240]
