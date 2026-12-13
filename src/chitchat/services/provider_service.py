# src/chitchat/services/provider_service.py
# [v1.0.0] Provider 유스케이스 서비스
#
# Provider CRUD, 연결 테스트, 모델 목록 패치, model_cache 갱신을 오케스트레이션한다.
# UI/ViewModel은 이 서비스만 호출하고, 직접 adapter나 repository를 사용하지 않는다.

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from chitchat.config.user_preferences import UserPreferences
from chitchat.db.models import ModelCacheRow, ProviderProfileRow
from chitchat.db.repositories import RepositoryRegistry
from chitchat.domain.ids import new_id
from chitchat.domain.provider_contracts import (
    ModelCapability,
    ProviderHealth,
    ProviderKind,
    ProviderProfileData,
)
from chitchat.providers.registry import ProviderRegistry
from chitchat.secrets.key_store import KeyStore, KeyStoreError
from chitchat.security.provider_urls import validate_provider_base_url

logger = logging.getLogger(__name__)

# LM Studio 기본 토큰 한도 (spec.md §10.3)
_LMSTUDIO_DEFAULT_CONTEXT = 8192
_LMSTUDIO_DEFAULT_OUTPUT = 2048


class ProviderService:
    """Provider 관련 유스케이스를 처리하는 서비스.

    CRUD, 연결 테스트, 모델 패치, 캐시 갱신을 오케스트레이션한다.
    """

    def __init__(
        self,
        repos: RepositoryRegistry,
        provider_registry: ProviderRegistry,
        key_store: KeyStore,
    ) -> None:
        self._repos = repos
        self._providers = provider_registry
        self._key_store = key_store

    # --- CRUD ---

    def get_all_providers(self) -> list[ProviderProfileRow]:
        """모든 Provider 프로필을 반환한다."""
        return self._repos.providers.get_all()

    def get_provider(self, id_: str) -> ProviderProfileRow | None:
        """ID로 Provider 프로필을 조회한다."""
        return self._repos.providers.get_by_id(id_)

    def save_provider(
        self,
        name: str,
        provider_kind: ProviderKind,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout_seconds: int = 60,
        existing_id: str | None = None,
        enabled: bool = True,
    ) -> ProviderProfileRow:
        """Provider 프로필을 저장하고, API Key가 있으면 로컬 암호화 저장소에 저장한다.

        기존 ID가 주어지면 업데이트, 없으면 새로 생성한다.

        Args:
            name: Provider 이름.
            provider_kind: Provider 종류.
            api_key: API Key (Gemini/OpenRouter). None이면 secret 저장 생략.
            base_url: 커스텀 base URL (OpenRouter/LM Studio).
            timeout_seconds: 타임아웃 (초).
            existing_id: 기존 Provider ID (업데이트 시).

        Returns:
            저장된 ProviderProfileRow.
        """
        cleaned_name = name.strip()
        if not cleaned_name:
            raise ValueError("공급자 이름은 공백만으로 구성될 수 없습니다.")

        profile_id = existing_id or new_id("prov_")
        existing_profile = self._repos.providers.get_by_id(existing_id) if existing_id else None
        if existing_profile and existing_profile.provider_kind != provider_kind:
            raise ValueError("Provider 종류는 생성 후 변경할 수 없습니다. 새 프로필을 생성하세요.")
        base_url = validate_provider_base_url(provider_kind, base_url)

        # PROV-H08: API Key 앞뒤 공백·개행 제거 및 Gemini/OpenRouter 신규 생성 시 필수 검증
        cleaned_api_key = api_key.strip() if isinstance(api_key, str) else None
        if not cleaned_api_key:
            cleaned_api_key = None
        if provider_kind in {"gemini", "openrouter"} and existing_profile is None and cleaned_api_key is None:
            raise ValueError(f"{provider_kind} 공급자는 API Key가 필수입니다.")

        existing_secret: str | None = None
        if existing_id and cleaned_api_key:
            existing_row = existing_profile
            if existing_row and existing_row.secret_ref:
                try:
                    existing_secret = self._key_store.get_key(existing_id, existing_row.provider_kind)
                except KeyStoreError:
                    # PROV-H01: 손상된 KeyStore 백업 실패 시 None 폴백으로 새 키 재입력 복구 허용
                    logger.warning("기존 손상된 KeyStore 백업 조회를 건너뜁니다: %s", existing_id)
                    existing_secret = None

        # API Key를 로컬 암호화 저장소에 저장 (PROV-M02: LM Studio도 선택적 로컬 토큰 저장 허용)
        secret_ref: str | None = None
        if cleaned_api_key:
            secret_ref = self._key_store.set_key(profile_id, provider_kind, cleaned_api_key)
            logger.info("API Key 저장 완료: %s", profile_id)
        elif existing_id:
            # 업데이트 시 기존 secret_ref 유지
            existing = existing_profile
            if existing:
                secret_ref = existing.secret_ref

        row = ProviderProfileRow(
            id=profile_id,
            name=cleaned_name,
            provider_kind=provider_kind,
            base_url=base_url,
            secret_ref=secret_ref,
            enabled=int(enabled),
            timeout_seconds=timeout_seconds,
        )

        base_url_changed = (
            existing_profile is not None
            and existing_profile.base_url != base_url
        )

        try:
            saved = self._repos.providers.upsert(row)
        except Exception:
            if cleaned_api_key:
                if existing_secret is not None:
                    self._key_store.set_key(profile_id, provider_kind, existing_secret)
                else:
                    self._key_store.delete_key(profile_id, provider_kind)
            raise
        # PROV-M07: base_url 변경 시 이전 엔드포인트에서 가져온 구 model_cache를 정리한다.
        if base_url_changed:
            cleared = self._repos.model_cache.delete_by_provider(saved.id)
            logger.info(
                "Provider base_url 변경으로 기존 모델 캐시 %d건을 정리했습니다: %s",
                cleared,
                saved.id,
            )
        logger.info("Provider 저장 완료: %s (%s)", saved.name, saved.provider_kind)
        return saved

    def delete_provider(self, id_: str) -> bool:
        """[v1.1.3] Provider를 삭제하고, 로컬 암호화 저장소에서 API Key도 삭제한다.

        ModelProfile이 이 Provider를 참조 중이면 삭제를 차단한다.
        """
        provider = self._repos.providers.get_by_id(id_)
        if not provider:
            return False

        # [v1.0.0] ModelProfile 참조 검사
        model_profiles = self._repos.model_profiles.get_all()
        refs = [mp.name for mp in model_profiles if mp.provider_profile_id == id_]
        if refs:
            msg = f"Provider가 {len(refs)}개 모델 프로필에서 사용 중: {', '.join(refs[:3])}"
            raise ValueError(msg)

        # PROV-M05: 실제 DB(RepositoryRegistry)는 DB 선삭제(원자 트랜잭션) -> KeyStore 후정리 + default_provider_id 정리
        if isinstance(self._repos, RepositoryRegistry):
            deleted = self._repos.delete_provider_atomic(id_)
            if deleted:
                if provider.secret_ref:
                    try:
                        self._key_store.delete_key(id_, provider.provider_kind)
                    except KeyStoreError:
                        logger.warning("삭제된 공급자의 KeyStore 후정리 실패 (비차단): %s", id_)
                prefs = UserPreferences.instance()
                if prefs.default_provider_id == id_:
                    prefs.default_provider_id = ""
                    if prefs._app_data_dir is not None:
                        prefs.save()
            return deleted

        # Mock Repository 호환 보상 경로 (test_fin_f022)
        stored_secret: str | None = None
        if provider.secret_ref:
            try:
                stored_secret = self._key_store.get_key(id_, provider.provider_kind)
            except KeyStoreError:
                logger.warning("손상된 KeyStore 백업 조회 실패 — 삭제 계속 진행: %s", id_)
                stored_secret = None
            try:
                self._key_store.delete_key(id_, provider.provider_kind)
            except KeyStoreError:
                logger.warning("손상된 KeyStore 항목 삭제 실패 — DB 삭제 계속 진행: %s", id_)

        try:
            self._repos.model_cache.delete_by_provider(id_)
            deleted = self._repos.providers.delete_by_id(id_)
            if deleted:
                prefs = UserPreferences.instance()
                if prefs.default_provider_id == id_:
                    prefs.default_provider_id = ""
                    if prefs._app_data_dir is not None:
                        prefs.save()
            return deleted
        except Exception:
            if stored_secret is not None:
                self._key_store.set_key(id_, provider.provider_kind, stored_secret)
            raise

    # --- 연결 테스트 ---

    async def test_connection(self, id_: str) -> ProviderHealth:
        """Provider 연결을 테스트한다.

        로컬 암호화 저장소에서 API Key를 가져와 adapter의 validate_connection을 호출한다.
        """
        provider = self._repos.providers.get_by_id(id_)
        if not provider:
            return ProviderHealth(
                ok=False,
                provider_kind="gemini",  # 기본값
                checked_at_iso=datetime.now(timezone.utc).isoformat(),
                message=f"Provider를 찾을 수 없습니다: {id_}",
            )
        # PROV-H09: 비활성화된 공급자 연결 테스트 차단
        if not provider.enabled:
            return ProviderHealth(
                ok=False,
                provider_kind=provider.provider_kind,  # type: ignore[arg-type]
                checked_at_iso=datetime.now(timezone.utc).isoformat(),
                message="비활성화된 Provider입니다. 공급자 설정에서 활성화한 뒤 다시 테스트하세요.",
            )

        # API Key 조회 (PROV-M02: LM Studio도 secret_ref가 있으면 로컬 토큰 로드)
        api_key: str | None = None
        if provider.secret_ref:
            api_key = self._key_store.get_key(id_, provider.provider_kind)
            if api_key is None and provider.provider_kind != "lm_studio":
                raise KeyStoreError(
                    "보안 저장소 업그레이드로 인해 기존 API Key가 유실되었거나 마이그레이션이 필요합니다. "
                    "Provider 설정 화면에서 API Key를 다시 입력하고 저장해주세요."
                )

        profile = _row_to_profile_data(provider)
        adapter = self._providers.get(provider.provider_kind)  # type: ignore[arg-type]
        return await adapter.validate_connection(profile, api_key)

    # --- 모델 패치 ---

    async def fetch_models(self, id_: str) -> list[ModelCapability]:
        """Provider의 모델 목록을 패치하고 캐시에 저장한다.

        기존 캐시를 삭제하고 새로 가져온 모델 목록으로 교체한다.
        LM Studio 모델은 token limit이 None이면 기본값을 적용한다.

        Args:
            id_: Provider 프로필 ID.

        Returns:
            정규화된 ModelCapability 리스트.
        """
        provider = self._repos.providers.get_by_id(id_)
        if not provider:
            raise LookupError(f"Provider를 찾을 수 없습니다: {id_}")
        # PROV-H09: 비활성화된 공급자 모델 조회 차단
        if not provider.enabled:
            raise ValueError("비활성화된 Provider입니다. 공급자 설정에서 활성화한 뒤 모델을 가져오세요.")

        # API Key 조회 (PROV-M02: LM Studio도 secret_ref가 있으면 로컬 토큰 로드)
        api_key: str | None = None
        if provider.secret_ref:
            api_key = self._key_store.get_key(id_, provider.provider_kind)
            if api_key is None and provider.provider_kind != "lm_studio":
                raise KeyStoreError(
                    "보안 저장소 업그레이드로 인해 기존 API Key가 유실되었거나 마이그레이션이 필요합니다. "
                    "Provider 설정 화면에서 API Key를 다시 입력하고 저장해주세요."
                )

        profile = _row_to_profile_data(provider)
        adapter = self._providers.get(provider.provider_kind)  # type: ignore[arg-type]

        # PROV-C02: validate_connection() 중복 호출 제거 — 단일 list_models() 호출로 통합
        capabilities = await adapter.list_models(profile, api_key)

        # LM Studio 기본값 적용 (spec.md §10.3)
        if provider.provider_kind == "lm_studio":
            for cap in capabilities:
                if cap.context_window_tokens is None:
                    cap.context_window_tokens = _LMSTUDIO_DEFAULT_CONTEXT
                if cap.max_output_tokens is None:
                    cap.max_output_tokens = _LMSTUDIO_DEFAULT_OUTPUT

        if not capabilities:
            logger.warning(
                "모델 목록 조회 결과가 0건입니다: %s (%s)",
                provider.name, provider.provider_kind,
            )
            return []

        now = datetime.now(timezone.utc).isoformat()
        cache_rows: list[ModelCacheRow] = []
        for cap in capabilities:
            cache_rows.append(ModelCacheRow(
                id=new_id("mc_"),
                provider_profile_id=id_,
                model_id=cap.model_id,
                display_name=cap.display_name,
                context_window_tokens=cap.context_window_tokens,
                max_output_tokens=cap.max_output_tokens,
                supported_parameters_json=json.dumps(sorted(cap.supported_parameters)),
                supports_streaming=int(cap.supports_streaming),
                supports_system_prompt=int(cap.supports_system_prompt),
                supports_json_mode=int(cap.supports_json_mode),
                raw_json=json.dumps(cap.raw, default=str),
                fetched_at=now,
            ))
        self._repos.model_cache.replace_for_provider(id_, cache_rows)

        logger.info(
            "모델 캐시 갱신 완료: %s (%s), %d개 모델",
            provider.name, provider.provider_kind, len(capabilities),
        )
        return capabilities

    def get_cached_models(self, provider_id: str) -> list[ModelCacheRow]:
        """캐시된 모델 목록을 반환한다."""
        return self._repos.model_cache.get_by_provider(provider_id)

    def get_provider_cache_stats(self) -> dict[str, tuple[int, str | None]]:
        """PROV-M06: 공급자별 (캐시 모델 수, 최신 fetched_at) 매핑을 반환한다."""
        getter = getattr(self._repos.model_cache, "get_provider_cache_stats", None)
        if not callable(getter):
            return {}
        stats = getter()
        return stats if isinstance(stats, dict) else {}


def _row_to_profile_data(row: ProviderProfileRow) -> ProviderProfileData:
    """ORM Row를 Pydantic 도메인 모델로 변환한다."""
    return ProviderProfileData(
        id=row.id,
        name=row.name,
        provider_kind=row.provider_kind,  # type: ignore[arg-type]
        base_url=validate_provider_base_url(row.provider_kind, row.base_url),
        secret_ref=row.secret_ref,
        enabled=bool(row.enabled),
        timeout_seconds=row.timeout_seconds,
    )
