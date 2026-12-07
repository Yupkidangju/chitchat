# tests/test_migrations.py
# [v1.0.0] DB 마이그레이션 경로 회귀 방지 테스트
#
# [v0.2.0 → v1.0.0 변경사항]
# - run_migrations(engine) → run_migrations(db_path) 시그니처 변경 반영
# - 테스트에서 Engine 대신 db_path를 직접 전달
#
# run_migrations()가 세 가지 DB 상태(신규/v0.1/partial)를
# 에러 없이 처리하는지 자동 검증한다.

from __future__ import annotations

import json
import importlib.util
import sqlite3
from pathlib import Path

import pytest
import zstandard as zstd
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from chitchat.db import migrations as migration_module
from chitchat.db.migrations import run_migrations


@pytest.fixture
def tmp_db(tmp_path: Path):
    """임시 SQLite DB 경로 및 engine 팩토리를 반환하는 픽스처."""
    db_path = tmp_path / "test_mig.sqlite3"

    def _make_engine():
        url = f"sqlite:///{db_path}"
        return create_engine(url)

    return db_path, _make_engine


class TestMigrationScenarios:
    """run_migrations()의 세 가지 DB 상태 시나리오를 검증한다."""

    def test_fresh_db(self, tmp_db: tuple) -> None:
        """시나리오 1: 완전히 새로운 DB → 전체 스키마 생성.

        테이블이 하나도 없는 상태에서 run_migrations()를 호출하면
        initial_schema + v0.2 확장 필드가 모두 정상적으로 생성되어야 한다.
        """
        db_path, make_engine = tmp_db

        # [v1.0.0] db_path를 직접 전달
        run_migrations(db_path)

        # 검증: 핵심 테이블 존재 확인
        engine = make_engine()
        insp = inspect(engine)
        tables = set(insp.get_table_names())
        assert "ai_personas" in tables
        assert "lorebooks" in tables
        assert "worldbooks" in tables
        assert "alembic_version" in tables
        message_indexes = {index["name"] for index in insp.get_indexes("chat_messages")}
        assert {
            "ix_chat_messages_session_created_id",
            "ix_chat_messages_session_role",
        }.issubset(message_indexes)

        # 검증: v0.2 확장 필드가 존재하는지 확인
        cols = {c["name"] for c in insp.get_columns("ai_personas")}
        for expected in ("age", "gender", "appearance", "backstory",
                         "relationships", "skills", "interests", "weaknesses"):
            assert expected in cols, f"v0.2 확장 필드 '{expected}'가 누락됨"
        engine.dispose()

    def test_incomplete_v01_db_fails_closed(self, tmp_db: tuple) -> None:
        """시나리오 2: v0.1 DB (테이블 있음, alembic_version 없음, v0.2 컬럼 없음).

        v0.1 상태를 재현한 뒤, run_migrations()가 v0.2 컬럼을 추가하는지 확인한다.
        """
        db_path, make_engine = tmp_db

        # v0.1 DB 재현: v0.1 스키마만 수동 생성
        conn = sqlite3.connect(str(db_path))
        conn.execute("""CREATE TABLE ai_personas (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            role_name TEXT NOT NULL,
            personality TEXT NOT NULL,
            speaking_style TEXT NOT NULL,
            goals TEXT NOT NULL,
            restrictions TEXT NOT NULL,
            enabled INTEGER NOT NULL
        )""")
        conn.execute("""CREATE TABLE chat_sessions (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            chat_profile_id TEXT NOT NULL,
            user_persona_id TEXT NOT NULL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )""")
        conn.execute("""CREATE TABLE chat_messages (
            id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            prompt_snapshot_json TEXT,
            token_estimate INTEGER NOT NULL,
            created_at TEXT NOT NULL
        )""")
        # 기존 데이터 삽입 (server_default 검증용)
        conn.execute(
            "INSERT INTO ai_personas (id, name, role_name, personality, "
            "speaking_style, goals, restrictions, enabled) "
            "VALUES ('p1', 'Test', 'role', 'kind', 'polite', 'help', 'none', 1)"
        )
        conn.commit()
        conn.close()

        # [v1.0.0] db_path를 직접 전달
        with pytest.raises(RuntimeError, match="초기 테이블 누락"):
            run_migrations(db_path)

    def test_partial_db_fails_closed(self, tmp_db: tuple) -> None:
        """시나리오 3: Partial DB (v0.2 컬럼이 이미 존재하지만 alembic_version 없음).

        이전 실패 실행(create_all)으로 14개 컬럼이 이미 있지만
        alembic_version이 없는 상태에서 run_migrations()가
        duplicate column 에러 없이 성공하는지 확인한다.
        """
        db_path, make_engine = tmp_db

        # partial DB 재현: 전체 스키마를 직접 생성하되 alembic_version은 만들지 않음
        conn = sqlite3.connect(str(db_path))
        conn.execute("""CREATE TABLE ai_personas (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            role_name TEXT NOT NULL,
            personality TEXT NOT NULL,
            speaking_style TEXT NOT NULL,
            goals TEXT NOT NULL,
            restrictions TEXT NOT NULL,
            enabled INTEGER NOT NULL,
            age TEXT NOT NULL DEFAULT '',
            gender TEXT NOT NULL DEFAULT '',
            appearance TEXT NOT NULL DEFAULT '',
            backstory TEXT NOT NULL DEFAULT '',
            relationships TEXT NOT NULL DEFAULT '',
            skills TEXT NOT NULL DEFAULT '',
            interests TEXT NOT NULL DEFAULT '',
            weaknesses TEXT NOT NULL DEFAULT ''
        )""")
        # 최소한의 다른 테이블도 생성 (initial_schema에 포함된 테이블들)
        conn.execute("""CREATE TABLE lorebooks (
            id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE,
            description TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        )""")
        conn.execute("""CREATE TABLE worldbooks (
            id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE,
            description TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        )""")
        conn.commit()
        conn.close()

        # [v1.0.0] db_path를 직접 전달
        with pytest.raises(RuntimeError, match="초기 테이블 누락"):
            run_migrations(db_path)

    def test_idempotent_migration(self, tmp_db: tuple) -> None:
        """run_migrations()를 두 번 연속 호출해도 에러가 발생하지 않는지 확인한다."""
        db_path, make_engine = tmp_db

        # [v1.0.0] db_path를 직접 전달
        run_migrations(db_path)
        # 두 번째 호출 — 이미 head인 상태에서 다시 upgrade해도 에러 없어야 함
        run_migrations(db_path)

        engine = make_engine()
        insp = inspect(engine)
        assert "ai_personas" in insp.get_table_names()
        engine.dispose()

    def test_legacy_persona_and_prompt_order_are_mapped_by_id(self, tmp_db: tuple) -> None:
        db_path, _ = tmp_db
        cfg = Config(str(migration_module._ALEMBIC_INI))
        cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")
        cfg.set_main_option("script_location", str(migration_module._ALEMBIC_DIR))
        command.upgrade(cfg, "a1c6a13881f4")

        conn = sqlite3.connect(str(db_path))
        conn.execute(
            "INSERT INTO provider_profiles VALUES "
            "('prov_1','P','gemini',NULL,NULL,1,60,'now','now')"
        )
        conn.execute(
            "INSERT INTO model_profiles VALUES ('mp_1','M','prov_1','m','{}','now','now')"
        )
        conn.execute("INSERT INTO user_personas VALUES ('up_1','U','D','','',1)")
        conn.execute(
            "INSERT INTO persona_cards VALUES "
            "('pc_mira','미라','','','관리자','grounded','신뢰와 경계','{}',NULL,1,'now','now')"
        )
        conn.execute(
            "INSERT INTO chat_profiles VALUES "
            "('cp_1','C','mp_1','[\"pc_mira\"]','[]','[]',"
            "'[\"system_base\",\"dynamic_state\",\"chat_history\",\"user_message\"]',"
            "'system','now','now')"
        )
        conn.execute(
            "INSERT INTO chat_sessions VALUES ('cs_1','S','cp_1','up_1','active','now','now')"
        )
        legacy_blob = zstd.ZstdCompressor().compress(json.dumps({
            "character_id": "pc_mira", "session_id": "cs_1",
        }).encode("utf-8"))
        conn.execute(
            "INSERT INTO dynamic_states VALUES ('ds_1','pc_mira','cs_1',?,1,0,'now')",
            (legacy_blob,),
        )
        conn.commit()
        conn.close()

        run_migrations(db_path)

        conn = sqlite3.connect(str(db_path))
        mapped_ids = json.loads(conn.execute(
            "SELECT ai_persona_ids_json FROM chat_profiles WHERE id='cp_1'"
        ).fetchone()[0])
        dynamic_id = conn.execute(
            "SELECT character_id FROM dynamic_states WHERE id='ds_1'"
        ).fetchone()[0]
        migrated_blob = conn.execute(
            "SELECT state_blob FROM dynamic_states WHERE id='ds_1'"
        ).fetchone()[0]
        order = json.loads(conn.execute(
            "SELECT prompt_order_json FROM chat_profiles WHERE id='cp_1'"
        ).fetchone()[0])
        fk_errors = conn.execute("PRAGMA foreign_key_check").fetchall()
        conn.close()

        assert mapped_ids == ["ai_legacy_mira"]
        assert dynamic_id == "ai_legacy_mira"
        migrated_payload = json.loads(zstd.ZstdDecompressor().decompress(migrated_blob))
        assert migrated_payload["character_id"] == "ai_legacy_mira"
        assert all(isinstance(item, dict) for item in order)
        assert {item["kind"] for item in order} == {
            "system_base", "ai_persona", "worldbook", "lorebook",
            "user_persona", "chat_history", "current_input",
        }
        assert fk_errors == []

    def test_corrupt_legacy_dynamic_blob_fails_closed(self) -> None:
        migration_path = (
            Path(__file__).resolve().parent.parent
            / "alembic/versions/b41f0c8e2d90_remediate_turn_state_integrity.py"
        )
        spec = importlib.util.spec_from_file_location("turn6_migration", migration_path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with pytest.raises(RuntimeError, match="손상"):
            module._rewrite_dynamic_blob(
                b"not-zstd", "pc_bad", "ai_legacy_bad", "cs_bad",
            )

    def test_corrupt_legacy_blob_stops_before_schema_mutation(self, tmp_db: tuple) -> None:
        db_path, _ = tmp_db
        cfg = Config(str(migration_module._ALEMBIC_INI))
        cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")
        cfg.set_main_option("script_location", str(migration_module._ALEMBIC_DIR))
        command.upgrade(cfg, "a1c6a13881f4")
        conn = sqlite3.connect(str(db_path))
        conn.execute(
            "INSERT INTO persona_cards VALUES "
            "('pc_bad','Bad','','','NPC','grounded','','{}',NULL,1,'now','now')"
        )
        conn.execute(
            "INSERT INTO dynamic_states VALUES "
            "('ds_bad','pc_bad','cs_missing',X'00',1,0,'now')"
        )
        conn.commit()
        conn.close()

        with pytest.raises(RuntimeError, match="손상|FK violation"):
            run_migrations(db_path)

        conn = sqlite3.connect(str(db_path))
        columns = {row[1] for row in conn.execute("PRAGMA table_info(ai_personas)")}
        revision = conn.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        conn.close()
        assert "source_persona_json" not in columns
        assert revision == "a1c6a13881f4"

    def test_b41_database_upgrades_message_indexes(self, tmp_db: tuple) -> None:
        db_path, make_engine = tmp_db
        cfg = Config(str(migration_module._ALEMBIC_INI))
        cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")
        cfg.set_main_option("script_location", str(migration_module._ALEMBIC_DIR))
        command.upgrade(cfg, "b41f0c8e2d90")
        engine = make_engine()
        before = {index["name"] for index in inspect(engine).get_indexes("chat_messages")}
        assert "ix_chat_messages_session_created_id" not in before
        engine.dispose()

        run_migrations(db_path)

        engine = make_engine()
        after = {index["name"] for index in inspect(engine).get_indexes("chat_messages")}
        assert {
            "ix_chat_messages_session_created_id",
            "ix_chat_messages_session_role",
        }.issubset(after)
        engine.dispose()

    def test_failed_upgrade_restores_exact_database_for_retry(
        self, tmp_db: tuple, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        db_path, _ = tmp_db
        cfg = Config(str(migration_module._ALEMBIC_INI))
        cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")
        cfg.set_main_option("script_location", str(migration_module._ALEMBIC_DIR))
        command.upgrade(cfg, "d72f8a4c91b3")
        before = db_path.read_bytes()

        def partial_then_fail(_cfg: object, _target: str) -> None:
            with sqlite3.connect(str(db_path)) as conn:
                conn.execute("ALTER TABLE world_entries ADD COLUMN category TEXT")
                conn.commit()
            raise RuntimeError("injected DDL failure")

        monkeypatch.setattr(migration_module.command, "upgrade", partial_then_fail)
        with pytest.raises(RuntimeError, match="injected"):
            run_migrations(db_path)
        assert db_path.read_bytes() == before

    def test_alembic_ini_is_ascii_and_cp949_readable(self) -> None:
        """alembic.ini가 순수 ASCII여서 한글 Windows cp949 ConfigParser로도 오류 없이 읽히는지 검증한다."""
        import configparser

        ini_path = Path(__file__).resolve().parent.parent / "alembic.ini"
        raw = ini_path.read_bytes()
        raw.decode("ascii")
        parser = configparser.ConfigParser()
        with ini_path.open("r", encoding="cp949") as fh:
            parser.read_file(fh)
        assert parser.get("alembic", "script_location") == "alembic"

    def test_run_migrations_skips_ini_file_parsing(
        self, tmp_db: tuple, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """run_migrations()가 alembic.ini를 디스크에서 파싱하지 않고도 정상 마이그레이션되는지 검증한다."""
        db_path, make_engine = tmp_db
        monkeypatch.setattr(migration_module, "_ALEMBIC_INI", db_path.parent / "nonexistent.ini")
        run_migrations(db_path)

        engine = make_engine()
        tables = set(inspect(engine).get_table_names())
        assert {"ai_personas", "chat_messages", "turn_results", "alembic_version"}.issubset(tables)
        engine.dispose()
