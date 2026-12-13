# src/chitchat/secrets/key_store.py
# [v1.1.3] 홈 폴더 앱 데이터 기반 로컬 암호화 저장소
#
# spec.md §4 D-05: API Key는 로컬 암호화 저장소에 저장하고 DB에는 secret_ref만 저장.
# 저장소: {app_data_dir}/secrets/secret_store.json
# 로컬 키: {app_data_dir}/secrets/local_secret.key
#
# LM Studio는 secret이 불필요하므로 secret_ref가 None이다.

from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, TypedDict, Generator

from cryptography.fernet import Fernet, InvalidToken

logger = logging.getLogger(__name__)

# secret_ref 접두사
_SERVICE_PREFIX = "chitchat"
_SECRETS_DIR_NAME = "secrets"
_KEY_FILE_NAME = "local_secret.key"
_STORE_FILE_NAME = "secret_store.json"


class _StoredSecret(TypedDict):
    """암호화 저장소에 기록되는 개별 secret 항목."""

    provider_kind: str
    token: str


class _StorePayload(TypedDict):
    """암호화 저장소 JSON 최상위 구조."""

    version: int
    secrets: dict[str, _StoredSecret]


class KeyStoreError(Exception):
    """로컬 암호화 저장소 관련 에러."""

    pass


class KeyStore:
    """로컬 암호화 파일 저장소를 통한 API Key 관리 클래스.

    set_key/get_key/delete_key로 앱 데이터 디렉토리의 암호화 저장소에 접근한다.
    마스터 패스워드 없이 자동 복호화하기 위해 로컬 키 파일을 함께 보관한다.
    따라서 평문 저장은 피하지만, 같은 사용자 계정으로 홈 폴더 파일을 읽을 수 있는
    공격자까지 방어하는 모델은 아니다.
    """

    _thread_lock = threading.Lock()

    @contextmanager
    def _lock(self) -> Generator[None, None, None]:
        """로컬 암호화 저장소 파일에 대한 thread-safe 및 process-safe 파일 락을 획득한다."""
        self._ensure_storage_dir()
        lock_path = self._secrets_dir / "secret_store.lock"

        # 1. 스레드 락 획득
        with self._thread_lock:
            lock_file: Any = None
            nt_locked = False
            try:
                # 2. 파일 락 획득
                if os.name == "posix":
                    import fcntl
                    # lock_path가 없었으면 생성 후 chmod_private
                    is_new = not lock_path.exists()
                    lock_file = open(lock_path, "w", encoding="utf-8")
                    if is_new:
                        KeyStore._chmod_private(lock_path, 0o600)
                    fcntl.flock(lock_file, fcntl.LOCK_EX)
                elif os.name == "nt":
                    import msvcrt
                    # PROV-C05: 절대 'w'로 절단하지 않고 r+b/a+b로 열어 바이트 0(seek(0)) 1바이트만 잠금/해제
                    mode = "r+b" if lock_path.exists() else "a+b"
                    lock_file = open(lock_path, mode)
                    lock_file.seek(0, os.SEEK_END)
                    if lock_file.tell() == 0:
                        lock_file.write(b"L")
                        lock_file.flush()
                    # Non-blocking lock을 루프로 5초간 대기하여 획득 시도
                    start_time = time.time()
                    while time.time() - start_time < 5.0:
                        try:
                            lock_file.seek(0)
                            msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)  # type: ignore[attr-defined]
                            nt_locked = True
                            break
                        except OSError:
                            time.sleep(0.05)
                    if not nt_locked:
                        raise KeyStoreError("secret 저장소 파일 락을 획득하지 못했습니다 (타임아웃)")
                yield
            finally:
                if lock_file is not None:
                    try:
                        if os.name == "posix":
                            import fcntl
                            fcntl.flock(lock_file, fcntl.LOCK_UN)
                        elif os.name == "nt" and nt_locked:
                            lock_file.seek(0)
                            import msvcrt
                            msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)  # type: ignore[attr-defined]
                    except Exception:
                        pass
                    lock_file.close()

    def __init__(self, app_data_dir: Path | None = None) -> None:
        """KeyStore를 생성한다.

        Args:
            app_data_dir: 앱 데이터 루트. None이면 AppSettings의 OS별 기본 경로를 사용한다.
        """
        if app_data_dir is None:
            from chitchat.config.settings import AppSettings

            app_data_dir = AppSettings().app_data_dir
        self._secrets_dir = app_data_dir / _SECRETS_DIR_NAME
        self._key_path = self._secrets_dir / _KEY_FILE_NAME
        self._store_path = self._secrets_dir / _STORE_FILE_NAME

    @staticmethod
    def _service_name(provider_profile_id: str) -> str:
        """provider_profile_id로부터 secret_ref 서비스명을 생성한다.

        예: "chitchat:prov_gemini_main"
        """
        return f"{_SERVICE_PREFIX}:{provider_profile_id}"

    @staticmethod
    def _make_secret_ref(provider_profile_id: str) -> str:
        """DB에 저장할 secret_ref 문자열을 생성한다.

        secret_ref는 저장소 내부 키와 동일한 형식이다.
        """
        return f"{_SERVICE_PREFIX}:{provider_profile_id}"

    def _ensure_storage_dir(self) -> None:
        """secret 저장 디렉토리를 생성하고 POSIX 권한을 제한한다."""
        try:
            self._secrets_dir.mkdir(parents=True, exist_ok=True)
            self._chmod_private(self._secrets_dir, 0o700)
        except OSError as e:
            raise KeyStoreError(f"secret 저장 디렉토리를 준비할 수 없습니다: {e}") from e

    @staticmethod
    def _chmod_private(path: Path, mode: int) -> None:
        """POSIX 환경에서 파일 권한을 제한한다.

        POSIX 권한 실패 시 hard-fail 정책을 적용합니다.
        NT 환경은 warning 로그 후 통과(Accepted Risk) 처리합니다.
        """
        if os.name == "posix":
            try:
                path.chmod(mode)
            except OSError as e:
                raise KeyStoreError(f"보안 권한(chmod) 설정에 실패하여 중단합니다: path={path}, error={e}") from e
        else:
            try:
                path.chmod(mode)
            except OSError as e:
                logger.warning("secret 저장소 권한 설정 실패 (비-POSIX accepted risk): path=%s, error=%s", path, e)

    def _load_or_create_fernet(self) -> Fernet:
        """로컬 키를 읽거나 새로 생성한 뒤 Fernet 인스턴스를 반환한다.

        [v1.1.3] key 파일 생성을 atomic replace 방식으로 작성하고
        기존 key 파일의 권한 모드를 매번 재검증합니다.
        POSIX 환경에서 권한 설정 실패(chmod 실패) 시 hard-fail 처리합니다.
        """
        self._ensure_storage_dir()
        try:
            # 1. 기존 key 파일 권한 모드 재검증 (POSIX 환경)
            if self._key_path.exists() and os.name == "posix":
                stat_result = self._key_path.stat()
                # owner read/write 이외의 권한이 켜져 있는지 체크 (0o077 마스크)
                if (stat_result.st_mode & 0o077) != 0:
                    try:
                        self._key_path.chmod(0o600)
                    except OSError as e:
                        # POSIX 환경에서는 권한 제한 실패 시 hard-fail로 차단
                        raise KeyStoreError(f"key 파일 권한 설정 실패 (보안 강제 실패): {e}") from e

            if self._key_path.exists():
                key = self._key_path.read_bytes().strip()
            else:
                key = Fernet.generate_key()
                # 2. 임시 파일 + atomic replace 방식으로 key 파일 생성 (PROV-M05: 실패 시 임시 파일 정리)
                tmp_path: Path | None = None
                try:
                    with tempfile.NamedTemporaryFile(
                        "wb",
                        dir=self._secrets_dir,
                        delete=False,
                        prefix=f".{_KEY_FILE_NAME}.",
                    ) as tmp:
                        tmp.write(key + b"\n")
                        tmp_path = Path(tmp.name)

                    KeyStore._chmod_private(tmp_path, 0o600)
                    tmp_path.replace(self._key_path)
                    tmp_path = None
                    KeyStore._chmod_private(self._key_path, 0o600)
                except OSError as e:
                    if tmp_path is not None:
                        tmp_path.unlink(missing_ok=True)
                    raise KeyStoreError(f"key 파일을 저장할 수 없습니다 (Atomic write 실패): {e}") from e
                except Exception:
                    if tmp_path is not None:
                        tmp_path.unlink(missing_ok=True)
                    raise
            return Fernet(key)
        except KeyStoreError:
            raise
        except (OSError, ValueError) as e:
            raise KeyStoreError(f"secret 암호화 키를 사용할 수 없습니다: {e}") from e

    def _read_store(self) -> _StorePayload:
        """저장소 JSON을 읽고 기본 구조를 반환한다."""
        if not self._store_path.exists():
            return {"version": 1, "secrets": {}}

        try:
            raw = self._store_path.read_text(encoding="utf-8")
            loaded: Any = json.loads(raw)
        except (OSError, json.JSONDecodeError) as e:
            raise KeyStoreError(f"secret 저장소를 읽을 수 없습니다: {e}") from e

        if (
            not isinstance(loaded, dict)
            or loaded.get("version") != 1
            or not isinstance(loaded.get("secrets"), dict)
        ):
            raise KeyStoreError("secret 저장소 형식이 올바르지 않습니다")

        secrets: dict[str, _StoredSecret] = {}
        for ref, item in loaded["secrets"].items():
            if not isinstance(ref, str) or not isinstance(item, dict):
                raise KeyStoreError("secret 저장소 항목 형식이 올바르지 않습니다")
            provider_kind = item.get("provider_kind")
            token = item.get("token")
            if not isinstance(provider_kind, str) or not isinstance(token, str):
                raise KeyStoreError("secret 저장소 항목 값이 올바르지 않습니다")
            secrets[ref] = {"provider_kind": provider_kind, "token": token}

        return {"version": 1, "secrets": secrets}

    def _write_store(self, payload: _StorePayload) -> None:
        """저장소 JSON을 atomic replace 방식으로 기록한다. (PROV-M05: 실패 시 임시 파일 정리)"""
        self._ensure_storage_dir()
        encoded = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)
        tmp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                "w",
                encoding="utf-8",
                dir=self._secrets_dir,
                delete=False,
                prefix=f".{_STORE_FILE_NAME}.",
            ) as tmp:
                tmp.write(encoded)
                tmp.write("\n")
                tmp_path = Path(tmp.name)
            self._chmod_private(tmp_path, 0o600)
            tmp_path.replace(self._store_path)
            tmp_path = None
            self._chmod_private(self._store_path, 0o600)
        except OSError as e:
            if tmp_path is not None:
                tmp_path.unlink(missing_ok=True)
            raise KeyStoreError(f"secret 저장소를 기록할 수 없습니다: {e}") from e
        except Exception:
            if tmp_path is not None:
                tmp_path.unlink(missing_ok=True)
            raise

    def set_key(
        self,
        provider_profile_id: str,
        provider_kind: str,
        api_key: str,
    ) -> str:
        """API Key를 로컬 암호화 저장소에 저장하고 secret_ref를 반환한다.

        Args:
            provider_profile_id: Provider 프로필 ID.
            provider_kind: Provider 종류 (예: "gemini", "openrouter").
            api_key: 저장할 API Key 문자열.

        Returns:
            DB에 저장할 secret_ref 문자열.

        Raises:
            KeyStoreError: 저장소 접근 또는 암호화 실패 시.
        """
        with self._lock():
            secret_ref = self._make_secret_ref(provider_profile_id)
            try:
                fernet = self._load_or_create_fernet()
                payload = self._read_store()
                token = fernet.encrypt(api_key.encode("utf-8")).decode("ascii")
                payload["secrets"][secret_ref] = {
                    "provider_kind": provider_kind,
                    "token": token,
                }
                self._write_store(payload)
                logger.info("API Key 저장 완료: secret_ref=%s, provider_kind=%s", secret_ref, provider_kind)
                return secret_ref
            except KeyStoreError:
                raise

    def get_key(
        self,
        provider_profile_id: str,
        provider_kind: str,
    ) -> str | None:
        """로컬 암호화 저장소에서 API Key를 조회한다.

        Args:
            provider_profile_id: Provider 프로필 ID.
            provider_kind: Provider 종류.

        Returns:
            API Key 문자열 또는 None (키가 없을 때).

        Raises:
            KeyStoreError: 저장소 접근 또는 복호화 실패 시.
        """
        with self._lock():
            secret_ref = self._service_name(provider_profile_id)
            try:
                payload = self._read_store()
                item = payload["secrets"].get(secret_ref)
                if item is None or item["provider_kind"] != provider_kind:
                    return None
                fernet = self._load_or_create_fernet()
                decrypted = fernet.decrypt(item["token"].encode("ascii"))
                return decrypted.decode("utf-8")
            except InvalidToken as e:
                raise KeyStoreError("secret 저장소 값을 복호화할 수 없습니다") from e
            except (OSError, UnicodeError) as e:
                raise KeyStoreError(f"secret 저장소 값을 조회할 수 없습니다: {e}") from e
            except KeyStoreError:
                raise

    def delete_key(
        self,
        provider_profile_id: str,
        provider_kind: str,
    ) -> bool:
        """로컬 암호화 저장소에서 API Key를 삭제한다.

        Args:
            provider_profile_id: Provider 프로필 ID.
            provider_kind: Provider 종류.

        Returns:
            삭제 성공 시 True, 키가 없었으면 False.

        Raises:
            KeyStoreError: 저장소 접근 실패 시.
        """
        with self._lock():
            secret_ref = self._service_name(provider_profile_id)
            try:
                payload = self._read_store()
                item = payload["secrets"].get(secret_ref)
                if item is None or item["provider_kind"] != provider_kind:
                    logger.warning("삭제할 API Key가 없음: secret_ref=%s, provider_kind=%s", secret_ref, provider_kind)
                    return False
                del payload["secrets"][secret_ref]
                self._write_store(payload)
                logger.info("API Key 삭제 완료: secret_ref=%s, provider_kind=%s", secret_ref, provider_kind)
                return True
            except KeyStoreError:
                raise
