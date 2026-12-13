# src/chitchat/db/migrations.py
# [v1.0.0] 프로그래밍 방식 Alembic 마이그레이션 실행
#
# [v0.2.0 → v1.0.0 변경사항]
# - engine 대신 db_path를 받아서 SQLite 잠금 데드락을 원천 방지
# - inspect를 sqlite3 stdlib으로 대체하여 SQLAlchemy pool과 독립
#
# [v1.1.1] PyInstaller frozen 환경에서 alembic.ini 경로를 _MEIPASS 기준으로 탐색
#
# 앱 시작 시 자동으로 Alembic 마이그레이션을 적용한다.

from __future__ import annotations

import logging
import os
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

from alembic import command
from alembic.config import Config

logger = logging.getLogger(__name__)

# [v1.1.1] PyInstaller frozen 환경 vs 개발 환경 분기
# frozen: sys._MEIPASS/_internal/ 아래에 alembic.ini와 alembic/ 존재
# 개발: 프로젝트 루트(src/chitchat/db/migrations.py → 4단계 상위)
if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
    # PyInstaller 번들 환경 — _MEIPASS 기준
    _BUNDLE_ROOT = Path(sys._MEIPASS)
    _ALEMBIC_INI = _BUNDLE_ROOT / "alembic.ini"
    _ALEMBIC_DIR = _BUNDLE_ROOT / "alembic"
else:
    # 개발 환경 — 프로젝트 루트 기준
    _PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
    _ALEMBIC_INI = _PROJECT_ROOT / "alembic.ini"
    _ALEMBIC_DIR = _PROJECT_ROOT / "alembic"

# v0.2.0에서 ai_personas에 추가된 확장 필드 목록 (stamp 판별용)
_V020_COLUMNS = {"age", "gender", "appearance", "backstory",
                 "relationships", "skills", "interests", "weaknesses"}
_INITIAL_TABLES = {
    "ai_personas", "lorebooks", "provider_profiles", "user_personas", "worldbooks",
    "lore_entries", "model_cache", "model_profiles", "world_entries", "chat_profiles",
    "chat_sessions", "chat_messages",
}
_DYNAMIC_TABLES = {"persona_cards", "dynamic_states", "memories"}
_TURN_TABLES = {"scene_states", "turn_results"}


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in conn.execute(f'PRAGMA table_info("{table}")')}


def _index_names(conn: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in conn.execute(f'PRAGMA index_list("{table}")')}


def _has_dynamic_ai_fk(conn: sqlite3.Connection) -> bool:
    return any(
        row[2] == "ai_personas" and row[3] == "character_id"
        for row in conn.execute('PRAGMA foreign_key_list("dynamic_states")')
    )


def run_migrations(db_path: Path) -> None:
    """Alembic 마이그레이션을 프로그래밍 방식으로 실행한다.

    [v1.0.0] SQLAlchemy Engine 대신 db_path를 받아서 SQLite 잠금 데드락을 방지한다.
    inspect는 sqlite3 stdlib으로 수행하여 SQLAlchemy pool과 완전히 독립시킨다.
    """
    if not _ALEMBIC_DIR.exists():
        logger.warning("alembic 디렉터리를 찾을 수 없음: %s. 마이그레이션을 건너뜀.", _ALEMBIC_DIR)
        return

    # [v1.0.0] 프로그래밍 방식 호출 표시 — env.py에서 fileConfig를 건너뛰게 한다
    os.environ["CHITCHAT_PROGRAMMATIC_ALEMBIC"] = "1"

    url = f"sqlite:///{db_path}"

    # sqlite3로 직접 테이블 정보를 수집한다 (SQLAlchemy pool과 독립)
    needs_stamp = False
    stamp_target = ""
    conn = sqlite3.connect(str(db_path))
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = {row[0] for row in cursor.fetchall()}
        fk_errors = cursor.execute("PRAGMA foreign_key_check").fetchall()
        if fk_errors:
            raise RuntimeError(f"migration preflight FK violation: {len(fk_errors)}건")

        if "ai_personas" in tables and "alembic_version" not in tables:
            cursor.execute("PRAGMA table_info(ai_personas)")
            existing_cols = {row[1] for row in cursor.fetchall()}
            has_v020_cols = _V020_COLUMNS.issubset(existing_cols)
            if not _INITIAL_TABLES.issubset(tables):
                missing = sorted(_INITIAL_TABLES - tables)
                raise RuntimeError(f"partial DB topology: 초기 테이블 누락 {missing}")
            has_dynamic = _DYNAMIC_TABLES.issubset(tables)
            has_turn = _TURN_TABLES.issubset(tables)
            if (tables & _DYNAMIC_TABLES and not has_dynamic) or (tables & _TURN_TABLES and not has_turn):
                raise RuntimeError("partial DB topology: revision table 집합이 불완전합니다.")
            needs_stamp = True
            source_column = "source_persona_json" in existing_cols
            if source_column and not (has_turn and has_dynamic and _has_dynamic_ai_fk(conn)):
                raise RuntimeError("partial DB topology: b41 schema mutation이 불완전합니다.")
            if source_column:
                stamp_target = "b41f0c8e2d90"
                message_indexes = _index_names(conn, "chat_messages")
                if {
                    "ix_chat_messages_session_created_id",
                    "ix_chat_messages_session_role",
                }.issubset(message_indexes):
                    stamp_target = "d72f8a4c91b3"
                    if "category" in _columns(conn, "world_entries"):
                        stamp_target = "e83b7c2d4f10"
                        if "pre_scene_blob" in _columns(conn, "turn_results"):
                            stamp_target = "f94c1a7b3e20"
                            if (
                                "ix_model_profiles_provider_profile" in _index_names(conn, "model_profiles")
                                and "ix_chat_profiles_model_profile" in _index_names(conn, "chat_profiles")
                            ):
                                stamp_target = "0b4d8e2f6a11"
            elif has_turn:
                stamp_target = "a1c6a13881f4"
            elif has_dynamic:
                stamp_target = "947fb5f9abf0"
            elif has_v020_cols:
                stamp_target = "c31a068a8668"
            else:
                stamp_target = "792a1c255924"
    finally:
        conn.close()

    # 프로그래밍 방식 Config()를 사용하여 OS 기본 로케일(cp949 등)의 alembic.ini 파싱을 회피한다.
    alembic_cfg = Config()
    alembic_cfg.set_main_option("sqlalchemy.url", url)
    alembic_cfg.set_main_option("script_location", str(_ALEMBIC_DIR))

    db_path.parent.mkdir(parents=True, exist_ok=True)
    backup_path: Path | None = None
    had_database = db_path.exists() and db_path.stat().st_size > 0
    if had_database:
        # FD-08 / HIGH-11: WAL 모드 DB 백업 전 wal_checkpoint(TRUNCATE)로 사이드카 내용을 본 DB로 플러시
        chk_conn = sqlite3.connect(str(db_path))
        try:
            chk_conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            chk_conn.close()
        with tempfile.NamedTemporaryFile(
            prefix=f".{db_path.name}.migration-", suffix=".backup",
            dir=db_path.parent, delete=False,
        ) as backup:
            backup_path = Path(backup.name)
        shutil.copy2(db_path, backup_path)
    try:
        if needs_stamp:
            logger.info("기존 DB topology를 완전 revision %s로 스탬프합니다.", stamp_target)
            command.stamp(alembic_cfg, stamp_target)
        logger.info("Alembic 마이그레이션 시작: %s", url)
        command.upgrade(alembic_cfg, "head")
        with sqlite3.connect(str(db_path)) as verify_conn:
            post_fk_errors = verify_conn.execute("PRAGMA foreign_key_check").fetchall()
            if post_fk_errors:
                raise RuntimeError(f"migration postflight FK violation: {len(post_fk_errors)}건")
        logger.info("Alembic 마이그레이션 완료.")
    except Exception:
        if backup_path is not None and backup_path.exists():
            shutil.copy2(backup_path, db_path)
        elif not had_database:
            db_path.unlink(missing_ok=True)
        # FD-08 / HIGH-11: 실패 복원 시 잔여 -wal/-shm 사이드카 정리로 복구 오염 차단
        Path(f"{db_path}-wal").unlink(missing_ok=True)
        Path(f"{db_path}-shm").unlink(missing_ok=True)
        raise
    finally:
        if backup_path is not None:
            backup_path.unlink(missing_ok=True)
