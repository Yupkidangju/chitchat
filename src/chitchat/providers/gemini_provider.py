# src/chitchat/providers/gemini_provider.py
# [v1.0.0] Gemini Provider adapter
#
# google-genai SDK를 사용하여 Gemini API에 접근한다.
# spec.md §10.1: input_token_limit → context_window_tokens, output_token_limit → max_output_tokens
# ChatProvider Protocol의 4개 메서드를 구현한다.

from __future__ import annotations

import asyncio
import inspect
import logging
import time
from collections.abc import AsyncIterator
from datetime import datetime, timezone
from typing import Any

from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types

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
from chitchat.providers.capability_mapper import map_gemini_model

logger = logging.getLogger(__name__)


def _is_non_chat_gemini_model(model_id: str) -> bool:
    """PROV-H02: 채팅 생성에 부적합한 이미지·TTS·임베딩·AQA·비디오·음악 모델을 제외한다."""
    normalized = model_id
    if normalized.startswith("models/"):
        normalized = normalized[len("models/"):]
    lowered = normalized.casefold()
    if not lowered:
        return True
    if lowered == "aqa" or lowered.startswith("aqa-"):
        return True
    return any(
        token in lowered
        for token in ("-image", "imagen", "-tts", "embedding", "veo", "lyria")
    )


async def _aclose_gemini_client(client: Any) -> None:
    """PROV-C04: google-genai 클라이언트의 비동기/동기 HTTP 소켓을 누수 없이 정리한다."""
    aio = getattr(client, "aio", None)
    aclose = getattr(aio, "aclose", None)
    if callable(aclose):
        try:
            res = aclose()
            if inspect.isawaitable(res):
                await res
        except Exception:
            pass
    close = getattr(client, "close", None)
    if callable(close):
        try:
            close()
        except Exception:
            pass


def _extract_gemini_usage(usage_metadata: Any) -> dict[str, Any] | None:
    """PROV-C03: Gemini usage_metadata에서 thoughts_token_count를 포함한 토큰 사용량을 추출한다."""
    if not usage_metadata:
        return None
    usage: dict[str, Any] = {
        "prompt_tokens": getattr(usage_metadata, "prompt_token_count", None),
        "completion_tokens": getattr(usage_metadata, "candidates_token_count", None),
        "total_tokens": getattr(usage_metadata, "total_token_count", None),
    }
    thoughts = getattr(usage_metadata, "thoughts_token_count", None)
    if thoughts is not None:
        usage["thoughts_token_count"] = thoughts
    return usage


class GeminiProvider:
    """Google Gemini Provider adapter.

    PROV-C04: google-genai 1.75+ 네이티브 비동기 API(client.aio)와 HttpOptions(timeout=ms),
    try/finally aclose()를 사용해 소켓 누수 및 블로킹 스레드를 제거한다.
    """

    provider_kind: ProviderKind = "gemini"

    def _create_client(self, api_key: str, timeout_seconds: int = 60) -> genai.Client:
        """API Key와 밀리초 단위 HttpOptions(timeout)로 google-genai 클라이언트를 생성한다."""
        timeout_ms = max(1, int(timeout_seconds)) * 1000
        return genai.Client(
            api_key=api_key,
            http_options=genai_types.HttpOptions(timeout=timeout_ms),
        )

    def _create_client_for_profile(self, api_key: str, timeout_seconds: int) -> Any:
        """1-인자 테스트 몽키패치와 호환되면서 기본 경로는 timeout_seconds를 전달한다."""
        try:
            sig = inspect.signature(self._create_client)
            positional_count = sum(
                1 for p in sig.parameters.values()
                if p.kind in (
                    inspect.Parameter.POSITIONAL_ONLY,
                    inspect.Parameter.POSITIONAL_OR_KEYWORD,
                )
            )
            has_varargs = any(
                p.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD)
                for p in sig.parameters.values()
            )
            if positional_count >= 2 or has_varargs:
                return self._create_client(api_key, timeout_seconds)
        except (TypeError, ValueError):
            pass
        return self._create_client(api_key)

    @staticmethod
    def _has_native_aio(client: Any, method_name: str) -> bool:
        aio = getattr(client, "aio", None)
        aio_models = getattr(aio, "models", None)
        method = getattr(aio_models, method_name, None)
        return inspect.iscoroutinefunction(method)

    async def validate_connection(
        self,
        profile: ProviderProfileData,
        api_key: str | None = None,
    ) -> ProviderHealth:
        """Gemini API 연결 상태를 확인한다."""
        checked_at = datetime.now(timezone.utc).isoformat()
        if not api_key:
            return ProviderHealth(
                ok=False,
                provider_kind="gemini",
                checked_at_iso=checked_at,
                message="API Key가 제공되지 않았습니다.",
            )

        start = time.monotonic()
        client: Any = None
        try:
            client = self._create_client_for_profile(api_key, profile.timeout_seconds)
            async with asyncio.timeout(profile.timeout_seconds):
                if self._has_native_aio(client, "list"):
                    pager = await client.aio.models.list()
                    count = 0
                    async for _model in pager:
                        count += 1
                else:
                    models = await asyncio.to_thread(lambda: list(client.models.list()))
                    count = len(models)
            latency = int((time.monotonic() - start) * 1000)
            return ProviderHealth(
                ok=True,
                provider_kind="gemini",
                checked_at_iso=checked_at,
                message=f"연결 성공. {count}개 모델 감지.",
                latency_ms=latency,
            )
        except genai_errors.APIError as e:
            latency = int((time.monotonic() - start) * 1000)
            detail = (e.message or str(e)).strip()
            return ProviderHealth(
                ok=False,
                provider_kind="gemini",
                checked_at_iso=checked_at,
                message=f"연결 실패 (HTTP {e.code}): {detail}" if e.code else f"연결 실패: {detail}",
                latency_ms=latency,
            )
        except Exception as e:
            latency = int((time.monotonic() - start) * 1000)
            return ProviderHealth(
                ok=False,
                provider_kind="gemini",
                checked_at_iso=checked_at,
                message=f"연결 실패: {e}",
                latency_ms=latency,
            )
        finally:
            if client is not None:
                await _aclose_gemini_client(client)

    async def list_models(
        self,
        profile: ProviderProfileData,
        api_key: str | None = None,
    ) -> list[ModelCapability]:
        """Gemini 모델 목록을 조회하여 ModelCapability 리스트로 반환한다."""
        if not api_key:
            raise ProviderConnectionError("API Key가 필요합니다.", provider_kind="gemini")

        client: Any = None
        try:
            client = self._create_client_for_profile(api_key, profile.timeout_seconds)
            async with asyncio.timeout(profile.timeout_seconds):
                if self._has_native_aio(client, "list"):
                    pager = await client.aio.models.list()
                    raw_models = [model async for model in pager]
                else:
                    raw_models = await asyncio.to_thread(lambda: list(client.models.list()))

            capabilities: list[ModelCapability] = []
            for model in raw_models:
                # PROV-C01/H02: google-genai 1.75+ supported_actions 우선 추출 + 비채팅 모델 필터링
                raw_dict = _model_to_dict(model)
                methods = (
                    raw_dict.get("supported_actions")
                    or raw_dict.get("supported_generation_methods")
                    or []
                )
                if "generateContent" not in methods:
                    continue
                if _is_non_chat_gemini_model(str(raw_dict.get("name") or "")):
                    continue
                cap = map_gemini_model(raw_dict)
                capabilities.append(cap)

            logger.info("Gemini 모델 %d개 조회 완료.", len(capabilities))
            return capabilities

        except genai_errors.APIError as e:
            status_code = e.code if isinstance(e.code, int) else None
            detail = (e.message or str(e)).strip()
            raise ProviderApiError(
                f"Gemini 모델 목록 조회 실패: {detail}",
                provider_kind="gemini",
                status_code=status_code,
            ) from e
        except Exception as e:
            raise ProviderApiError(
                f"Gemini 모델 목록 조회 실패: {e}",
                provider_kind="gemini",
            ) from e
        finally:
            if client is not None:
                await _aclose_gemini_client(client)

    async def get_model_capability(
        self,
        profile: ProviderProfileData,
        model_id: str,
        api_key: str | None = None,
    ) -> ModelCapability:
        """특정 Gemini 모델의 capability를 반환한다."""
        if not api_key:
            raise ProviderConnectionError("API Key가 필요합니다.", provider_kind="gemini")

        client: Any = None
        try:
            client = self._create_client_for_profile(api_key, profile.timeout_seconds)
            # PROV-H02: models/ 이중 접두사 방지
            normalized_model = model_id if model_id.startswith("models/") else f"models/{model_id}"
            async with asyncio.timeout(profile.timeout_seconds):
                if self._has_native_aio(client, "get"):
                    model = await client.aio.models.get(model=normalized_model)
                else:
                    model = await asyncio.to_thread(
                        client.models.get, model=normalized_model,
                    )
            raw_dict = _model_to_dict(model)
            return map_gemini_model(raw_dict)
        except genai_errors.APIError as e:
            status_code = e.code if isinstance(e.code, int) else None
            detail = (e.message or str(e)).strip()
            raise ProviderApiError(
                f"Gemini 모델 정보 조회 실패 ({model_id}): {detail}",
                provider_kind="gemini",
                status_code=status_code,
            ) from e
        except Exception as e:
            raise ProviderApiError(
                f"Gemini 모델 정보 조회 실패 ({model_id}): {e}",
                provider_kind="gemini",
            ) from e
        finally:
            if client is not None:
                await _aclose_gemini_client(client)

    async def stream_chat(
        self,
        profile: ProviderProfileData,
        request: ChatCompletionRequest,
        api_key: str | None = None,
    ) -> AsyncIterator[ChatStreamChunk]:
        """Gemini 스트리밍 채팅 응답을 반환한다. (PROV-C03/C04/H05)"""
        if not api_key:
            raise ProviderConnectionError("API Key가 필요합니다.", provider_kind="gemini")

        client: Any = None
        try:
            client = self._create_client_for_profile(api_key, profile.timeout_seconds)

            # 메시지를 Gemini 형식으로 변환
            # system 메시지는 system_instruction으로, 나머지는 contents로 분리
            system_parts: list[str] = []
            contents: list[genai_types.Content] = []

            for msg in request.messages:
                if msg.role == "system":
                    if msg.content.strip():
                        system_parts.append(msg.content)
                else:
                    role = "user" if msg.role == "user" else "model"
                    contents.append(
                        genai_types.Content(
                            role=role,
                            parts=[genai_types.Part(text=msg.content)],
                        )
                    )
            system_instruction: str | None = "\n\n".join(system_parts) if system_parts else None

            # 생성 설정 구성 (PROV-H05: 미지원 presence_penalty/frequency_penalty 제거, PROV-C03: ThinkingConfig 지원)
            config_kwargs: dict[str, Any] = {
                "temperature": request.settings.temperature,
                "top_p": request.settings.top_p,
                "top_k": request.settings.top_k,
                "max_output_tokens": request.settings.max_output_tokens,
                "seed": request.settings.seed,
                "stop_sequences": request.settings.stop or None,
                "system_instruction": system_instruction,
            }
            if request.json_mode:
                config_kwargs["response_mime_type"] = "application/json"
            if request.thinking_budget is not None:
                config_kwargs["thinking_config"] = genai_types.ThinkingConfig(
                    thinking_budget=request.thinking_budget,
                )
            gen_config = genai_types.GenerateContentConfig(**config_kwargs)

            # FD-12 / PROV-C04: stream=False 시 단일 generate_content 호출
            if not request.stream:
                if self._has_native_aio(client, "generate_content"):
                    resp = await client.aio.models.generate_content(
                        model=request.model_id,
                        contents=contents,
                        config=gen_config,
                    )
                else:
                    resp = await asyncio.to_thread(
                        client.models.generate_content,
                        model=request.model_id,
                        contents=contents,
                        config=gen_config,
                    )
                try:
                    text = resp.text or ""
                except Exception:
                    text = ""
                finish_reason = None
                if resp.candidates and resp.candidates[0].finish_reason:
                    finish_reason = str(resp.candidates[0].finish_reason)
                yield ChatStreamChunk(
                    delta=text,
                    finish_reason=finish_reason,
                    usage=_extract_gemini_usage(resp.usage_metadata),
                )
                return

            # PROV-C04: native client.aio.models.generate_content_stream 우선 사용
            if self._has_native_aio(client, "generate_content_stream"):
                aio_stream = await client.aio.models.generate_content_stream(
                    model=request.model_id,
                    contents=contents,
                    config=gen_config,
                )
                try:
                    async for chunk in aio_stream:
                        try:
                            text = chunk.text or ""
                        except Exception:
                            text = ""
                        finish_reason = None
                        if chunk.candidates and chunk.candidates[0].finish_reason:
                            finish_reason = str(chunk.candidates[0].finish_reason)
                        yield ChatStreamChunk(
                            delta=text,
                            finish_reason=finish_reason,
                            usage=_extract_gemini_usage(chunk.usage_metadata),
                        )
                finally:
                    aclose_stream = getattr(aio_stream, "aclose", None)
                    if callable(aclose_stream):
                        res = aclose_stream()
                        if inspect.isawaitable(res):
                            await res
                return

            # 레거시 동기 테스트 목 호환 폴백
            response_stream = await asyncio.to_thread(
                client.models.generate_content_stream,
                model=request.model_id,
                contents=contents,
                config=gen_config,
            )
            iterator = iter(response_stream)

            def next_chunk() -> tuple[bool, Any | None]:
                try:
                    return True, next(iterator)
                except StopIteration:
                    return False, None

            try:
                while True:
                    has_chunk, chunk = await asyncio.to_thread(next_chunk)
                    if not has_chunk or chunk is None:
                        break
                    try:
                        text = chunk.text or ""
                    except Exception:
                        text = ""
                    finish_reason = None
                    if chunk.candidates and chunk.candidates[0].finish_reason:
                        finish_reason = str(chunk.candidates[0].finish_reason)
                    yield ChatStreamChunk(
                        delta=text,
                        finish_reason=finish_reason,
                        usage=_extract_gemini_usage(chunk.usage_metadata),
                    )
            finally:
                close = getattr(response_stream, "close", None)
                if close is not None:
                    await asyncio.to_thread(close)

        except genai_errors.APIError as e:
            status_code = e.code if isinstance(e.code, int) else None
            detail = (e.message or str(e)).strip()
            raise ProviderApiError(
                f"Gemini 요청 실패: {detail}",
                provider_kind="gemini",
                status_code=status_code,
            ) from e
        except (ProviderApiError, ProviderConnectionError, ProviderStreamError):
            raise
        except Exception as e:
            raise ProviderStreamError(
                f"Gemini 스트리밍 실패: {e}",
                provider_kind="gemini",
            ) from e
        finally:
            if client is not None:
                await _aclose_gemini_client(client)


def _model_to_dict(model: Any) -> dict[str, Any]:
    """google-genai Model 객체를 딕셔너리로 변환한다.

    PROV-C01: google-genai 1.75+ types.Model.supported_actions를 최우선으로 추출하고
    레거시 supported_generation_methods로 폴백한다. thinking, max_temperature 메타도 수집한다.
    """
    raw_actions = getattr(model, "supported_actions", None)
    if not isinstance(raw_actions, (list, tuple, set)):
        raw_actions = getattr(model, "supported_generation_methods", None)
    actions = list(raw_actions) if isinstance(raw_actions, (list, tuple, set)) else []

    raw_mimes = getattr(model, "supported_response_mime_types", None)
    mime_types = list(raw_mimes) if isinstance(raw_mimes, (list, tuple, set)) else []

    raw_thinking = getattr(model, "thinking", None)
    thinking = raw_thinking if isinstance(raw_thinking, bool) else None

    raw_max_temp = getattr(model, "max_temperature", None)
    max_temperature = (
        float(raw_max_temp)
        if isinstance(raw_max_temp, (int, float)) and not isinstance(raw_max_temp, bool)
        else None
    )

    raw_json_mode = getattr(model, "supports_json_mode", None)
    supports_json_mode = raw_json_mode if isinstance(raw_json_mode, bool) else None

    raw_name = getattr(model, "name", None)
    raw_display = getattr(model, "display_name", None)
    raw_desc = getattr(model, "description", None)
    raw_in = getattr(model, "input_token_limit", None)
    raw_out = getattr(model, "output_token_limit", None)

    return {
        "name": raw_name if isinstance(raw_name, str) else "",
        "display_name": raw_display if isinstance(raw_display, str) else None,
        "description": raw_desc if isinstance(raw_desc, str) else "",
        "input_token_limit": raw_in if isinstance(raw_in, int) and not isinstance(raw_in, bool) else None,
        "output_token_limit": raw_out if isinstance(raw_out, int) and not isinstance(raw_out, bool) else None,
        "supported_actions": actions,
        "supported_generation_methods": actions,
        "supported_response_mime_types": mime_types,
        "supports_json_mode": supports_json_mode,
        "thinking": thinking,
        "max_temperature": max_temperature,
    }
