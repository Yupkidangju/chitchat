# tests/test_secret_storage_policy.py
# [v1.1.3] 로컬 암호화 저장소 정책 테스트
#
# spec.md §4 D-05: API Key는 홈 폴더 앱 데이터의 암호화 저장소에 저장하고
# DB에는 secret_ref만 저장한다.

from __future__ import annotations

import json

import pytest

from chitchat.secrets.key_store import KeyStore, KeyStoreError


class TestKeyStoreOperations:
    """KeyStore의 로컬 암호화 set/get/delete 동작 검증."""

    def test_set_key_returns_secret_ref_and_encrypts_value(self, tmp_path) -> None:
        """set_key가 올바른 secret_ref를 반환하는지 확인한다."""
        store = KeyStore(tmp_path)

        ref = store.set_key("prov_test", "gemini", "sk-fake-key")

        assert ref == "chitchat:prov_test"

        store_path = tmp_path / "secrets" / "secret_store.json"
        raw = store_path.read_text(encoding="utf-8")
        assert "sk-fake-key" not in raw
        data = json.loads(raw)
        assert data["secrets"]["chitchat:prov_test"]["provider_kind"] == "gemini"
        assert data["secrets"]["chitchat:prov_test"]["token"]

    def test_get_key_returns_decrypted_value(self, tmp_path) -> None:
        """get_key가 암호화 저장소의 값을 복호화해 반환하는지 확인한다."""
        store = KeyStore(tmp_path)
        store.set_key("prov_test", "gemini", "sk-fake-key")

        result = store.get_key("prov_test", "gemini")

        assert result == "sk-fake-key"

    def test_get_key_returns_none_when_not_found(self, tmp_path) -> None:
        """키가 없을 때 None을 반환하는지 확인한다."""
        store = KeyStore(tmp_path)

        result = store.get_key("prov_nonexist", "gemini")

        assert result is None

    def test_delete_key_success(self, tmp_path) -> None:
        """delete_key 성공 시 True를 반환하는지 확인한다."""
        store = KeyStore(tmp_path)
        store.set_key("prov_test", "gemini", "sk-fake-key")

        result = store.delete_key("prov_test", "gemini")

        assert result is True
        assert store.get_key("prov_test", "gemini") is None

    def test_delete_key_not_found(self, tmp_path) -> None:
        """삭제할 키가 없을 때 False를 반환하는지 확인한다."""
        store = KeyStore(tmp_path)

        result = store.delete_key("prov_nonexist", "openrouter")

        assert result is False

    def test_corrupt_store_raises_key_store_error(self, tmp_path) -> None:
        """손상된 저장소 파일은 명시적인 KeyStoreError로 실패한다."""
        secrets_dir = tmp_path / "secrets"
        secrets_dir.mkdir()
        (secrets_dir / "secret_store.json").write_text("{not-json", encoding="utf-8")

        store = KeyStore(tmp_path)

        with pytest.raises(KeyStoreError):
            store.get_key("prov_test", "gemini")


class TestSecretRefPolicy:
    """secret_ref 생성 정책 검증."""

    def test_secret_ref_format(self) -> None:
        """secret_ref가 'chitchat:{provider_profile_id}' 형식인지 확인한다."""
        ref = KeyStore._make_secret_ref("prov_abc123")
        assert ref == "chitchat:prov_abc123"

    def test_service_name_format(self) -> None:
        """secret_ref 서비스명이 올바른 형식인지 확인한다."""
        svc = KeyStore._service_name("prov_xyz")
        assert svc == "chitchat:prov_xyz"


class TestApiKeyNotInDb:
    """DB에 API Key 평문이 저장되지 않음을 검증한다.

    이 테스트는 ProviderProfileData의 필드 구조를 검사하여
    api_key 또는 password 같은 평문 필드가 없는지 확인한다.
    """

    def test_provider_profile_has_no_plaintext_key_field(self) -> None:
        """ProviderProfileData에 평문 키 필드가 없는지 확인한다."""
        from chitchat.domain.provider_contracts import ProviderProfileData

        fields = set(ProviderProfileData.model_fields.keys())
        # 평문 키를 의미하는 필드명이 없어야 한다
        dangerous_names = {"api_key", "password", "secret", "token", "credential"}
        overlap = fields & dangerous_names
        assert overlap == set(), f"ProviderProfileData에 평문 키 필드가 있음: {overlap}"

    def test_provider_profile_has_secret_ref(self) -> None:
        """ProviderProfileData에 secret_ref 필드가 있는지 확인한다."""
        from chitchat.domain.provider_contracts import ProviderProfileData

        assert "secret_ref" in ProviderProfileData.model_fields


class TestKeyStoreConcurrency:
    """KeyStore 동시 요청 및 RMW 경쟁 조건 보호 검증."""

    def test_concurrent_set_operations_do_not_lose_data(self, tmp_path) -> None:
        """동시에 여러 스레드에서 set_key를 호출하더라도 데이터가 유실되지 않음을 검증한다."""
        import threading
        store = KeyStore(tmp_path)

        barrier = threading.Barrier(5)
        errors = []

        def run_set(profile_id: str, key: str):
            try:
                barrier.wait()
                store.set_key(profile_id, "gemini", key)
            except Exception as e:
                errors.append(e)

        threads = [
            threading.Thread(target=run_set, args=("prov_con1", "key1")),
            threading.Thread(target=run_set, args=("prov_con2", "key2")),
            threading.Thread(target=run_set, args=("prov_con3", "key3")),
            threading.Thread(target=run_set, args=("prov_con4", "key4")),
            threading.Thread(target=run_set, args=("prov_con5", "key5")),
        ]

        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert not errors, f"동시 set 중 오류 발생: {errors}"
        assert store.get_key("prov_con1", "gemini") == "key1"
        assert store.get_key("prov_con2", "gemini") == "key2"
        assert store.get_key("prov_con3", "gemini") == "key3"
        assert store.get_key("prov_con4", "gemini") == "key4"
        assert store.get_key("prov_con5", "gemini") == "key5"


def _worker_set_key(app_dir_str: str, profile_id: str, key: str) -> None:
    """multiprocessing에서 호출할 개별 set_key 실행 워커."""
    from pathlib import Path
    from chitchat.secrets.key_store import KeyStore
    store = KeyStore(Path(app_dir_str))
    store.set_key(profile_id, "gemini", key)


class TestKeyStoreMultiprocessing:
    """KeyStore 다중 프로세스 경쟁 보호 검증."""

    def test_multiprocessing_concurrency(self, tmp_path) -> None:
        """여러 프로세스에서 동시에 set_key를 호출할 때 파일 손상이나 RMW 덮어쓰기 유실이 없는지 검증한다."""
        import multiprocessing
        processes = []
        app_dir_str = str(tmp_path)
        for i in range(5):
            p = multiprocessing.Process(
                target=_worker_set_key,
                args=(app_dir_str, f"prov_proc_{i}", f"key_{i}")
            )
            processes.append(p)
            p.start()

        for p in processes:
            p.join()

        # 결과 검증
        store = KeyStore(tmp_path)
        for i in range(5):
            assert store.get_key(f"prov_proc_{i}", "gemini") == f"key_{i}"


class TestStaleSecretUpgradePolicy:
    """OS keyring 제거로 인한 Stale Secret Reference 발생 시 재입력 안내 에러 정책을 검증한다."""

    @pytest.mark.asyncio
    async def test_provider_service_stale_secret_raises_keystore_error(self, tmp_path) -> None:
        from unittest.mock import MagicMock
        from chitchat.services.provider_service import ProviderService
        from chitchat.secrets.key_store import KeyStore, KeyStoreError

        # 1. KeyStore에 API key가 없는 상태
        store = KeyStore(tmp_path)

        # 2. DB에는 secret_ref가 기재된 Provider Mock
        provider_mock = MagicMock()
        provider_mock.id = "prov_test"
        provider_mock.provider_kind = "gemini"
        provider_mock.secret_ref = "chitchat:prov_test"
        provider_mock.enabled = True

        repos_mock = MagicMock()
        repos_mock.providers.get_by_id.return_value = provider_mock

        svc = ProviderService(repos_mock, MagicMock(), store)

        # test_connection 시 KeyStoreError 발생 검증
        with pytest.raises(KeyStoreError) as exc_info:
            await svc.test_connection("prov_test")
        assert "보안 저장소 업그레이드" in str(exc_info.value)

        # fetch_models 시 KeyStoreError 발생 검증
        with pytest.raises(KeyStoreError) as exc_info:
            await svc.fetch_models("prov_test")
        assert "보안 저장소 업그레이드" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_chat_service_stale_secret_raises_keystore_error(self, tmp_path) -> None:
        from unittest.mock import AsyncMock, MagicMock
        from chitchat.services.chat_service import ChatService
        from chitchat.secrets.key_store import KeyStore

        store = KeyStore(tmp_path)

        # ModelProfile과 Provider Mock
        mp_mock = MagicMock()
        mp_mock.provider_profile_id = "prov_test"
        mp_mock.settings_json = "{}"

        prov_mock = MagicMock()
        prov_mock.id = "prov_test"
        prov_mock.provider_kind = "gemini"
        prov_mock.secret_ref = "chitchat:prov_test"

        session_mock = MagicMock()
        session_mock.status = "active"
        session_mock.chat_profile_id = "cp_id"
        session_mock.user_persona_id = "up_id"

        repos_mock = MagicMock()
        repos_mock.chat_sessions.get_by_id.return_value = session_mock
        repos_mock.model_profiles.get_by_id.return_value = mp_mock
        repos_mock.providers.get_by_id.return_value = prov_mock
        repos_mock.chat_messages.get_by_session.return_value = []
        repos_mock.scene_states.get_by_session_id.return_value = None

        from chitchat.secrets.key_store import KeyStoreError
        analyzer_mock = MagicMock()
        analyzer_mock.analyze_turn = AsyncMock(side_effect=KeyStoreError("KeyStoreError"))

        svc = ChatService(
            repos=repos_mock,
            providers=MagicMock(),
            key_store=store,
            prompt_service=MagicMock(),
            post_turn_analyzer=analyzer_mock,
        )

        # chat stream 준비 단계(L225)에서 KeyStoreError 발생 시 on_error 콜백 호출 검증
        on_error_mock = MagicMock()
        await svc.start_stream("session_id", MagicMock(), MagicMock(), on_error_mock)
        on_error_mock.assert_called_once()
        err_msg = on_error_mock.call_args[0][0]
        assert err_msg == "Provider API Key 설정을 확인해주세요."
        assert "KeyStoreError" not in err_msg

        # [v1.2.0 변경] 동적 상태/장면 상태 통합 분석 단계에서 KeyStoreError 발생 시 fallback 처리 검증
        user_msg = MagicMock()
        user_msg.id = "user_msg_id"
        user_msg.content = "user text"
        assistant_msg = MagicMock()
        assistant_msg.id = "assistant_msg_id"
        assistant_msg.content = "assistant text"
        status, scene_rev = await svc._post_turn_process("session_id", user_msg, assistant_msg, 1)
        assert status == "failed"
        assert scene_rev == 1

    @pytest.mark.asyncio
    async def test_vibe_fill_service_stale_secret_returns_error_result(self, tmp_path) -> None:
        from unittest.mock import MagicMock
        from chitchat.services.vibe_fill_service import VibeFillService
        from chitchat.secrets.key_store import KeyStore

        store = KeyStore(tmp_path)

        prov_mock = MagicMock()
        prov_mock.id = "prov_test"
        prov_mock.provider_kind = "gemini"
        prov_mock.secret_ref = "chitchat:prov_test"

        repos_mock = MagicMock()
        repos_mock.providers.get_by_id.return_value = prov_mock
        repos_mock.ai_personas.get_by_id.return_value = MagicMock()

        svc = VibeFillService(repos_mock, MagicMock(), store)

        # 1. generate_persona (vibe_fill_service L100 부근 호출)
        res1 = await svc.generate_persona("vibe", "prov_test", "mod_test")
        assert res1.success is False
        assert "보안 저장소 업그레이드" in res1.error

        # 2. generate_lore_entries (vibe_fill_service L264 부근 호출)
        res2 = await svc.generate_lore_entries("vibe", "lore_id", "prov_test", "mod_test", [])
        assert res2.success is False
        assert "보안 저장소 업그레이드" in res2.error

        # 3. generate_world_entries (vibe_fill_service L407 부근 호출)
        res3 = await svc.generate_world_entries("vibe", "world_id", "prov_test", "mod_test", ["history"], [], [])
        assert res3.success is False
        assert "보안 저장소 업그레이드" in res3.error
