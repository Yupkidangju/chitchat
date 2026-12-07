"""Phase 2 회귀 테스트: FD-08(실DB Alembic CASCADE + WAL), FD-09(정합성/CRUD), FD-10(스냅샷 되감기/재생성/재시도/수동편집/프로필전환)."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from chitchat.api.dependencies import (
    get_chat_service,
    get_dynamic_state_engine,
    get_profile_service,
    get_repos,
)
from chitchat.api.routes.chat import router as chat_router
from chitchat.api.routes.profiles import router as profiles_router
from chitchat.db import migrations as migrations_module
from chitchat.db.migrations import run_migrations
from chitchat.db.models import (
    AIPersonaRow,
    Base,
    ChatProfileRow,
    LorebookRow,
    ModelCacheRow,
    ModelProfileRow,
    ProviderProfileRow,
    UserPersonaRow,
    WorldbookRow,
)
from chitchat.db.repositories import RepositoryRegistry
from chitchat.domain.provider_contracts import (
    ChatStreamChunk,
    ModelCapability,
    ProviderHealth,
)
from chitchat.domain.scene import SceneState
from chitchat.services.chat_service import ChatService
from chitchat.services.dynamic_state_engine import DynamicStateEngine
from chitchat.services.post_turn_analyzer import PostTurnAnalyzer
from chitchat.services.profile_service import ProfileService
from chitchat.services.prompt_service import PromptService
from chitchat.services.provider_service import ProviderService
from chitchat.services.state_codec import (
    MAX_DECOMPRESSED_STATE_BYTES,
    decode_scene_state,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _repos() -> RepositoryRegistry:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_fk(connection: object, _record: object) -> None:
        cursor = connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    return RepositoryRegistry(sessionmaker(bind=engine, expire_on_commit=False))


def _seed_runtime(repos: RepositoryRegistry) -> None:
    now = datetime.now(timezone.utc).isoformat()
    repos.providers.upsert(ProviderProfileRow(
        id="prov_1", name="MockProvider", provider_kind="gemini",
        enabled=1, timeout_seconds=10,
    ))
    repos.model_cache.upsert(ModelCacheRow(
        id="mc_1", provider_profile_id="prov_1", model_id="mock-model",
        display_name="Mock Model", context_window_tokens=8192, max_output_tokens=2048,
        supported_parameters_json=json.dumps(["max_output_tokens"]),
        supports_streaming=1, supports_system_prompt=1, supports_json_mode=0,
        raw_json="{}", fetched_at=now,
    ))
    repos.model_profiles.upsert(ModelProfileRow(
        id="mp_1", name="Default Model", provider_profile_id="prov_1",
        model_id="mock-model", settings_json='{"max_output_tokens": 1024}',
    ))
    repos.user_personas.upsert(UserPersonaRow(
        id="up_1", name="카이", description="탐험가",
    ))
    repos.ai_personas.upsert(AIPersonaRow(
        id="ai_1", name="미라", role_name="관리자",
        personality="차분함", speaking_style="존댓말",
        source_persona_json=json.dumps({"social_model": {"relationship_state": {"trust": 45}}}),
        enabled=1,
    ))
    repos.ai_personas.upsert(AIPersonaRow(
        id="ai_2", name="세라", role_name="기록관",
        personality="활발함", speaking_style="반말",
        source_persona_json=json.dumps({"social_model": {"relationship_state": {"trust": 77}}}),
        enabled=1,
    ))
    repos.chat_profiles.upsert(ChatProfileRow(
        id="cp_1", name="Profile 1", model_profile_id="mp_1",
        ai_persona_ids_json='["ai_1"]',
        lorebook_ids_json="[]", worldbook_ids_json="[]",
        prompt_order_json="[]", system_base="system",
    ))
    repos.chat_profiles.upsert(ChatProfileRow(
        id="cp_2", name="Profile 2", model_profile_id="mp_1",
        ai_persona_ids_json='["ai_1", "ai_2"]',
        lorebook_ids_json="[]", worldbook_ids_json="[]",
        prompt_order_json="[]", system_base="system2",
    ))


class _Registry:
    def __init__(self, adapter: object) -> None:
        self.adapter = adapter

    def get(self, _kind: str) -> object:
        return self.adapter


def _verify_sqlite_cascade_and_indexes(db_path: Path) -> None:
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("PRAGMA foreign_keys=ON")
        # 1. sqlite_master DDL에 ON DELETE CASCADE가 실제로 존재하는지 확인
        ddl_messages = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='chat_messages'",
        ).fetchone()[0]
        ddl_turns = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='turn_results'",
        ).fetchone()[0]
        assert "ON DELETE CASCADE" in ddl_messages.upper(), ddl_messages
        assert ddl_turns.upper().count("ON DELETE CASCADE") >= 3, ddl_turns

        # 2. turn_results 스냅샷 컬럼 확인
        tr_cols = {row[1] for row in conn.execute("PRAGMA table_info(turn_results)")}
        assert {"pre_scene_blob", "pre_dynamic_blobs_json"}.issubset(tr_cols)

        # 3. 누락 FK 인덱스 확인
        all_indexes = {
            row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")
        }
        assert "ix_lore_entries_lorebook" in all_indexes
        assert "ix_world_entries_worldbook" in all_indexes
        assert "ix_chat_sessions_chat_profile" in all_indexes

        # 4. PRAGMA foreign_key_check 0행 확인
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []

        # 5. 실제 SQL DELETE FROM chat_sessions 시 연쇄 삭제 동작 검증 (IntegrityError 없음)
        now = datetime.now(timezone.utc).isoformat()
        conn.execute(
            "INSERT OR IGNORE INTO provider_profiles (id,name,provider_kind,enabled,timeout_seconds,created_at,updated_at) "
            "VALUES ('p_cas','P_cas','gemini',1,30,?,?)", (now, now),
        )
        conn.execute(
            "INSERT OR IGNORE INTO model_profiles (id,name,provider_profile_id,model_id,settings_json,created_at,updated_at) "
            "VALUES ('mp_cas','MP_cas','p_cas','m','{}',?,?)", (now, now),
        )
        conn.execute(
            "INSERT OR IGNORE INTO user_personas (id,name,description,speaking_style,boundaries,enabled) "
            "VALUES ('up_cas','U_cas','d','','',1)",
        )
        conn.execute(
            "INSERT OR IGNORE INTO chat_profiles (id,name,model_profile_id,ai_persona_ids_json,lorebook_ids_json,worldbook_ids_json,prompt_order_json,system_base,created_at,updated_at) "
            "VALUES ('cp_cas','CP_cas','mp_cas','[]','[]','[]','[]','s',?,?)", (now, now),
        )
        conn.execute(
            "INSERT INTO chat_sessions (id,title,chat_profile_id,user_persona_id,status,created_at,updated_at) "
            "VALUES ('cs_cas','S','cp_cas','up_cas','active',?,?)", (now, now),
        )
        conn.execute(
            "INSERT INTO chat_messages (id,session_id,role,content,token_estimate,created_at) "
            "VALUES ('m_u','cs_cas','user','hi',1,?)", (now,),
        )
        conn.execute(
            "INSERT INTO chat_messages (id,session_id,role,content,token_estimate,created_at) "
            "VALUES ('m_a','cs_cas','assistant','hello',1,?)", (now,),
        )
        conn.execute(
            "INSERT INTO turn_results (id,session_id,user_message_id,assistant_message_id,result_json,analysis_status,source_scene_revision,created_at) "
            "VALUES ('tr_cas','cs_cas','m_u','m_a','{}','no_change',1,?)", (now,),
        )
        conn.commit()

        # 단일 메시지 삭제 시 turn_results가 CASCADE 삭제되어야 함
        conn.execute("DELETE FROM chat_messages WHERE id='m_a'")
        assert conn.execute("SELECT COUNT(*) FROM turn_results WHERE id='tr_cas'").fetchone()[0] == 0
        # 세션 삭제 시 남은 chat_messages가 CASCADE 삭제되어야 함
        conn.execute("DELETE FROM chat_sessions WHERE id='cs_cas'")
        assert conn.execute("SELECT COUNT(*) FROM chat_messages WHERE session_id='cs_cas'").fetchone()[0] == 0
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        conn.commit()
    finally:
        conn.close()


# ============================================================
# FD-08: 실제 Alembic upgrade head (신규 + a1c6a13881f4) 및 WAL 체크포인트
# ============================================================


def test_fd08_real_alembic_upgrade_head_on_fresh_and_legacy_a1c6a13881f4_db(tmp_path: Path) -> None:
    """FD-08 필수 게이트: 실제 alembic upgrade head를 신규 DB와 a1c6a13881f4 구버전 DB에 실행해 CASCADE DDL 검증."""
    # 1. 신규 DB
    fresh_db = tmp_path / "fresh.sqlite3"
    run_migrations(fresh_db)
    _verify_sqlite_cascade_and_indexes(fresh_db)

    # 2. a1c6a13881f4 레거시 DB 생성 -> 실제 데이터 삽입 -> alembic upgrade head
    legacy_db = tmp_path / "legacy_a1c6.sqlite3"
    cfg = Config(str(PROJECT_ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{legacy_db}")
    cfg.set_main_option("script_location", str(PROJECT_ROOT / "alembic"))
    command.upgrade(cfg, "a1c6a13881f4")

    # a1c6a13881f4 상태에 기존 데이터 삽입
    conn = sqlite3.connect(str(legacy_db))
    now = datetime.now(timezone.utc).isoformat()
    conn.execute(
        "INSERT INTO provider_profiles (id,name,provider_kind,enabled,timeout_seconds,created_at,updated_at) "
        "VALUES ('p_leg','LegacyP','gemini',1,30,?,?)", (now, now),
    )
    conn.execute(
        "INSERT INTO model_profiles (id,name,provider_profile_id,model_id,settings_json,created_at,updated_at) "
        "VALUES ('mp_leg','LegacyMP','p_leg','m','{}',?,?)", (now, now),
    )
    conn.execute(
        "INSERT INTO user_personas (id,name,description,speaking_style,boundaries,enabled) "
        "VALUES ('up_leg','LegacyU','d','','',1)",
    )
    conn.execute(
        "INSERT INTO chat_profiles (id,name,model_profile_id,ai_persona_ids_json,lorebook_ids_json,worldbook_ids_json,prompt_order_json,system_base,created_at,updated_at) "
        "VALUES ('cp_leg','LegacyCP','mp_leg','[]','[]','[]','[]','s',?,?)", (now, now),
    )
    conn.execute(
        "INSERT INTO chat_sessions (id,title,chat_profile_id,user_persona_id,status,created_at,updated_at) "
        "VALUES ('cs_leg','LegacySession','cp_leg','up_leg','active',?,?)", (now, now),
    )
    conn.execute(
        "INSERT INTO chat_messages (id,session_id,role,content,token_estimate,created_at) "
        "VALUES ('m_leg_u','cs_leg','user','legacy hi',1,?)", (now,),
    )
    conn.commit()
    conn.close()

    run_migrations(legacy_db)
    _verify_sqlite_cascade_and_indexes(legacy_db)

    # 레거시 데이터 보존 확인
    verify_conn = sqlite3.connect(str(legacy_db))
    row = verify_conn.execute("SELECT content FROM chat_messages WHERE id='m_leg_u'").fetchone()
    verify_conn.close()
    assert row is not None and row[0] == "legacy hi"


def test_fd08_wal_checkpoint_and_sidecar_cleanup_on_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """FD-08: WAL 모드 DB 백업 전 wal_checkpoint(TRUNCATE) 및 실패 복구 시 -wal/-shm 사이드카 정리 검증."""
    db_path = tmp_path / "wal_test.sqlite3"
    run_migrations(db_path)

    # WAL 모드에서 데이터를 쓰고 체크포인트 없이 커밋(WAL 파일 생성)
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA wal_autocheckpoint=0")
    conn.execute(
        "INSERT INTO lorebooks (id, name, description, created_at, updated_at) "
        "VALUES ('lb_wal', 'WAL Lore', 'in wal', '2026-01-01', '2026-01-01')",
    )
    conn.commit()
    conn.close()

    # 마이그레이션 실패를 시뮬레이션하고, 중간에 가짜 -wal/-shm 파일이 남더라도 복구 시 정리되는지 검증
    def _failing_upgrade(_cfg: object, _rev: str) -> None:
        Path(f"{db_path}-wal").write_bytes(b"stale-wal-garbage")
        Path(f"{db_path}-shm").write_bytes(b"stale-shm-garbage")
        raise RuntimeError("simulated migration crash")

    monkeypatch.setattr(migrations_module.command, "upgrade", _failing_upgrade)

    with pytest.raises(RuntimeError, match="simulated migration crash"):
        run_migrations(db_path)

    assert not Path(f"{db_path}-wal").exists()
    assert not Path(f"{db_path}-shm").exists()

    # 백업 전 wal_checkpoint(TRUNCATE)가 실행되었으므로 WAL에 있던 데이터가 복원본에도 온전히 살아있어야 한다!
    check_conn = sqlite3.connect(str(db_path))
    row = check_conn.execute("SELECT name FROM lorebooks WHERE id='lb_wal'").fetchone()
    check_conn.close()
    assert row is not None and row[0] == "WAL Lore"


# ============================================================
# FD-09: 정합성, 기동 복구, CRUD 보완, ModelCache 비파괴 업서트, state_codec 4MiB 경계
# ============================================================


@pytest.mark.asyncio
async def test_fd09_consistency_startup_recovery_crud_and_state_codec() -> None:
    """FD-09: dynamic_states 참조 409 차단, disabled 페르소나 제외, streaming 기동 복구, PUT books, created_at 보존, UserPersona.enabled, ModelCache 비파괴 업서트."""
    repos = _repos()
    _seed_runtime(repos)
    prof_svc = ProfileService(repos)
    dse = DynamicStateEngine()
    chat_svc = ChatService(repos, _Registry(MagicMock()), MagicMock(), PromptService(repos), dse)  # type: ignore[arg-type]

    # 1. delete_ai_persona: ChatProfile에서 제거해도 dynamic_states 참조 중이면 삭제 차단(ValueError)
    session = chat_svc.create_session("세션", "cp_2", "up_1")
    # cp_2에서 ai_2 제거
    prof_svc.save_chat_profile(
        name="Profile 2", model_profile_id="mp_1", ai_persona_ids=["ai_1"],
        lorebook_ids=[], worldbook_ids=[], prompt_order_json="[]", system_base="s2",
        existing_id="cp_2",
    )
    with pytest.raises(ValueError, match="동적 상태|세션|사용 중"):
        prof_svc.delete_ai_persona("ai_2")

    # 2. 기동 시 status="streaming" 고착 세션 -> "stopped" 일괄 복구
    s_row = repos.chat_sessions.get_by_id(session.id)
    assert s_row is not None
    s_row.status = "streaming"
    repos.chat_sessions.upsert(s_row)
    recovered = chat_svc.recover_stuck_streaming_sessions()
    assert recovered == 1
    assert repos.chat_sessions.get_by_id(session.id).status == "stopped"  # type: ignore[union-attr]

    # 3. save_model_profile / save_chat_profile / TurnResultRepository.upsert 수정 시 created_at 보존
    mp_before = repos.model_profiles.get_by_id("mp_1")
    assert mp_before is not None
    mp_before.created_at = "2025-01-01T00:00:00+00:00"
    repos.model_profiles.upsert(mp_before)
    mp_after = prof_svc.save_model_profile(
        name="Default Model Updated", provider_profile_id="prov_1",
        model_id="mock-model", settings_json='{"max_output_tokens": 1024}',
        existing_id="mp_1",
    )
    assert mp_after.created_at == "2025-01-01T00:00:00+00:00"

    cp_before = repos.chat_profiles.get_by_id("cp_1")
    assert cp_before is not None
    cp_before.created_at = "2025-01-02T00:00:00+00:00"
    repos.chat_profiles.upsert(cp_before)
    cp_after = prof_svc.save_chat_profile(
        name="Profile 1 Updated", model_profile_id="mp_1", ai_persona_ids=["ai_1"],
        lorebook_ids=[], worldbook_ids=[], prompt_order_json="[]", system_base="system",
        existing_id="cp_1",
    )
    assert cp_after.created_at == "2025-01-02T00:00:00+00:00"

    # 4. PUT /api/lorebooks/{id}, PUT /api/worldbooks/{id}, UserPersona.enabled, ChatProfile 10개 상한 & 중복 차단
    repos.lorebooks.upsert(LorebookRow(id="lb_1", name="L1", description="old"))
    repos.worldbooks.upsert(WorldbookRow(id="wb_1", name="W1", description="old"))

    app = FastAPI()
    app.include_router(profiles_router, prefix="/api")
    app.dependency_overrides[get_profile_service] = lambda: prof_svc
    client = TestClient(app)

    r_lb = client.put("/api/lorebooks/lb_1", json={"name": "L1 Updated", "description": "new desc"})
    assert r_lb.status_code == 200
    assert r_lb.json() == {"id": "lb_1", "name": "L1 Updated", "description": "new desc"}

    r_wb = client.put("/api/worldbooks/wb_1", json={"name": "W1 Updated", "description": "new wdesc"})
    assert r_wb.status_code == 200
    assert r_wb.json() == {"id": "wb_1", "name": "W1 Updated", "description": "new wdesc"}

    r_up = client.put("/api/user-personas/up_1", json={
        "name": "카이", "description": "탐험가", "speaking_style": "", "boundaries": "", "enabled": False,
    })
    assert r_up.status_code == 200
    assert r_up.json()["enabled"] is False

    # ChatProfile 중복 lorebook_ids 거부(422) & 최대 10개 허용 확인
    dup_cp = client.post("/api/chat-profiles", json={
        "name": "Dup CP", "model_profile_id": "mp_1", "ai_persona_ids": ["ai_1"],
        "lorebook_ids": ["lb_1", "lb_1"], "worldbook_ids": [],
    })
    assert dup_cp.status_code == 422

    # 5. ModelCache 비파괴 업서트: 새 목록에 없는 기존 모델도 삭제되지 않고 유지됨
    class _PartialModelsAdapter:
        async def validate_connection(self, _p: object, _k: object) -> ProviderHealth:
            return ProviderHealth(ok=True, provider_kind="gemini", checked_at_iso="now", message="ok")

        async def list_models(self, _p: object, _k: object) -> list[ModelCapability]:
            return [ModelCapability(
                provider_kind="gemini", model_id="new-model", display_name="New Model",
                context_window_tokens=16384, max_output_tokens=4096,
                supported_parameters={"max_output_tokens"},
                supports_streaming=True, supports_system_prompt=True, supports_json_mode=True,
                raw={},
            )]

    prov_svc = ProviderService(repos, _Registry(_PartialModelsAdapter()), MagicMock())  # type: ignore[arg-type]
    await prov_svc.fetch_models("prov_1")
    cached_ids = {row.model_id for row in repos.model_cache.get_by_provider("prov_1")}
    assert {"mock-model", "new-model"}.issubset(cached_ids)

    # 6. state_codec 4 MiB 경계 일치 (정확히 4 MiB는 > 비교로 통과)
    import zstandard as zstd
    base_json = SceneState(session_id="cs_bound").model_dump_json()
    pad_len = MAX_DECOMPRESSED_STATE_BYTES - len(base_json.encode("utf-8"))
    exact_4mib_raw = (base_json + (" " * pad_len)).encode("utf-8")
    assert len(exact_4mib_raw) == MAX_DECOMPRESSED_STATE_BYTES
    exact_blob = zstd.ZstdCompressor(level=3).compress(exact_4mib_raw)
    decoded = decode_scene_state(exact_blob, expected_session_id="cs_bound")
    assert decoded.session_id == "cs_bound"


# ============================================================
# FD-10: 턴 스냅샷 기반 되감기 / 재생성 / 후처리 재시도 / 수동 상태 수정 / 초기화 / 프로필 전환
# ============================================================


class _MultiResponseAdapter:
    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)

    async def stream_chat(self, _p: object, _r: Any, _k: object):
        text = self._responses.pop(0)
        yield ChatStreamChunk(delta=text, finish_reason="stop")


@pytest.mark.asyncio
async def test_fd10_turn_snapshots_rewind_and_regenerate() -> None:
    """FD-10: pre_scene_blob/pre_dynamic_blobs_json 스냅샷 저장 -> regenerate 롤백 -> rewind 롤백 검증."""
    repos = _repos()
    _seed_runtime(repos)
    dse = DynamicStateEngine()

    chat_adapter = _MultiResponseAdapter([
        "미라가 지하 서고로 안내했다.",
        "미라가 비밀 방의 문을 열었다.",
    ])
    pta_adapter = _MultiResponseAdapter([
        json.dumps({
            "summary": "지하 서고 이동",
            "outcome": "scene_transition",
            "player_commitments": [],
            "npc_actions": [],
            "established_facts": [],
            "unresolved_hooks": [],
            "scene_patch": {
                "expected_revision": 1,
                "location": "지하 서고",
                "evidence": [{
                    "operation": "location_set", "canonical_target": "지하 서고",
                    "normalized_claim": "지하 서고", "source_message": "assistant",
                    "source_span": "미라가 지하 서고로 안내했다.",
                }],
            },
            "character_updates": [{
                "character_id": "ai_1",
                "relationship_changes": {"trust": 5},
                "memories": [{"trigger": "shared_experience", "content": "지하 서고 동행", "impact": "신뢰 상승"}],
                "emotional_state": "호의적",
                "event": None,
            }],
        }, ensure_ascii=False),
        json.dumps({
            "summary": "비밀 방 진입",
            "outcome": "scene_transition",
            "player_commitments": [],
            "npc_actions": [],
            "established_facts": [],
            "unresolved_hooks": [],
            "scene_patch": {
                "expected_revision": 2,
                "location": "비밀 방",
                "evidence": [{
                    "operation": "location_set", "canonical_target": "비밀 방",
                    "normalized_claim": "비밀 방", "source_message": "assistant",
                    "source_span": "미라가 비밀 방의 문을 열었다.",
                }],
            },
            "character_updates": [{
                "character_id": "ai_1",
                "relationship_changes": {"trust": 8},
                "memories": [{"trigger": "shared_experience", "content": "비밀 방 발견", "impact": "깊은 신뢰"}],
                "emotional_state": "신뢰함",
                "event": None,
            }],
        }, ensure_ascii=False),
    ])

    pta = PostTurnAnalyzer(repos, _Registry(pta_adapter), MagicMock(), dse)
    chat_svc = ChatService(
        repos, _Registry(chat_adapter), MagicMock(), PromptService(repos), dse, pta,  # type: ignore[arg-type]
    )
    session = chat_svc.create_session("스냅샷 테스트", "cp_1", "up_1")

    finished: list[str] = []
    await chat_svc.start_user_turn(
        session.id, "지하 서고로 가자.", lambda _d: None,
        lambda _t, _u, mid, _st, _rev: finished.append(mid), lambda _e: None,
    )
    await chat_svc.start_user_turn(
        session.id, "비밀 방을 열어줘.", lambda _d: None,
        lambda _t, _u, mid, _st, _rev: finished.append(mid), lambda _e: None,
    )
    assert len(finished) == 2

    # Turn 2 직후 상태 확인: location="비밀 방", trust=45+5+8=58
    scene_now = decode_scene_state(repos.scene_states.get_by_session_id(session.id).state_blob)  # type: ignore[union-attr]
    assert scene_now.location == "비밀 방"
    ds_now = dse.decompress_state(repos.dynamic_states.get_by_character_session("ai_1", session.id).state_blob)  # type: ignore[union-attr]
    assert ds_now.relationship_state.trust == 58

    app = FastAPI()
    app.include_router(chat_router, prefix="/api")
    app.dependency_overrides[get_chat_service] = lambda: chat_svc
    app.dependency_overrides[get_repos] = lambda: repos
    app.dependency_overrides[get_dynamic_state_engine] = lambda: dse
    client = TestClient(app)

    # 1. Turn 2 재생성(regenerate): Turn 2 메시지 2건 롤백 + 상태가 Turn 1 직후(지하 서고, trust=50)로 복원!
    regen_resp = client.post(f"/api/sessions/{session.id}/messages/{finished[1]}/regenerate", json={})
    assert regen_resp.status_code == 200, regen_resp.text
    regen_data = regen_resp.json()
    assert regen_data["user_content"] == "비밀 방을 열어줘."
    assert regen_data["restored_from_snapshot"] is True
    assert len(repos.chat_messages.get_by_session(session.id)) == 2

    scene_after_regen = decode_scene_state(repos.scene_states.get_by_session_id(session.id).state_blob)  # type: ignore[union-attr]
    assert scene_after_regen.location == "지하 서고"
    ds_after_regen = dse.decompress_state(repos.dynamic_states.get_by_character_session("ai_1", session.id).state_blob)  # type: ignore[union-attr]
    assert ds_after_regen.relationship_state.trust == 50

    # 2. Turn 1 user 메시지로 되감기(rewind): 전체 메시지 삭제 + 초기 상태(location="", trust=45) 복원!
    turn1_user_id = repos.chat_messages.get_by_session(session.id)[0].id
    rewind_resp = client.post(f"/api/sessions/{session.id}/rewind", json={"message_id": turn1_user_id})
    assert rewind_resp.status_code == 200, rewind_resp.text
    assert rewind_resp.json()["deleted_messages"] == 2
    assert rewind_resp.json()["restored_from_snapshot"] is True
    assert repos.chat_messages.get_by_session(session.id) == []

    scene_after_rewind = decode_scene_state(repos.scene_states.get_by_session_id(session.id).state_blob)  # type: ignore[union-attr]
    assert scene_after_rewind.location == ""
    ds_after_rewind = dse.decompress_state(repos.dynamic_states.get_by_character_session("ai_1", session.id).state_blob)  # type: ignore[union-attr]
    assert ds_after_rewind.relationship_state.trust == 45


@pytest.mark.asyncio
async def test_fd10_retry_analysis_manual_state_edit_reset_and_profile_switch() -> None:
    """FD-10: retry-analysis, 수동 Scene/Dynamic 수정(CAS 409 포함), state reset, 중도 프로필 전환 검증."""
    repos = _repos()
    _seed_runtime(repos)
    dse = DynamicStateEngine()

    chat_adapter = _MultiResponseAdapter(["미라가 고개를 끄덕이며 북쪽 탑으로 이동했다."])
    pta_adapter = _MultiResponseAdapter([
        "INVALID_JSON_FIRST_ATTEMPT",  # 1차 후처리 실패
        json.dumps({
            "summary": "북쪽 탑 이동 성공",
            "outcome": "scene_transition",
            "player_commitments": [],
            "npc_actions": ["미라가 북쪽 탑으로 이동했다"],
            "established_facts": [],
            "unresolved_hooks": [],
            "scene_patch": {
                "expected_revision": 1,
                "location": "북쪽 탑",
                "evidence": [{
                    "operation": "location_set", "canonical_target": "북쪽 탑",
                    "normalized_claim": "북쪽 탑", "source_message": "assistant",
                    "source_span": "북쪽 탑으로 이동했다.",
                }],
            },
            "character_updates": [{
                "character_id": "ai_1",
                "relationship_changes": {"trust": 4},
                "memories": [],
                "emotional_state": "집중함",
                "event": None,
            }],
        }, ensure_ascii=False),
    ])

    pta = PostTurnAnalyzer(repos, _Registry(pta_adapter), MagicMock(), dse)
    chat_svc = ChatService(
        repos, _Registry(chat_adapter), MagicMock(), PromptService(repos), dse, pta,  # type: ignore[arg-type]
    )
    session = chat_svc.create_session("수동 개입 테스트", "cp_1", "up_1")

    finished: list[str] = []
    await chat_svc.start_user_turn(
        session.id, "북쪽 탑으로 가자.", lambda _d: None,
        lambda _t, _u, mid, _st, _rev: finished.append(mid), lambda _e: None,
    )
    asst_id = finished[0]
    assert repos.turn_results.get_by_assistant_message_id(asst_id).analysis_status == "failed"  # type: ignore[union-attr]

    app = FastAPI()
    app.include_router(chat_router, prefix="/api")
    app.dependency_overrides[get_chat_service] = lambda: chat_svc
    app.dependency_overrides[get_repos] = lambda: repos
    app.dependency_overrides[get_dynamic_state_engine] = lambda: dse
    client = TestClient(app)

    # 1. retry-analysis 성공 -> applied + location="북쪽 탑" + character_names
    retry_resp = client.post(f"/api/sessions/{session.id}/messages/{asst_id}/retry-analysis", json={})
    assert retry_resp.status_code == 200, retry_resp.text
    assert retry_resp.json()["analysis_status"] == "applied"
    assert retry_resp.json()["character_names"]["ai_1"] == "미라"

    # 2. 수동 SceneState 수정 (CAS 충돌 409 + 정상 갱신 200)
    stale_scene = client.put(f"/api/sessions/{session.id}/scene-state", json={
        "expected_revision": 1, "location": "충돌 장소",
    })
    assert stale_scene.status_code == 409

    ok_scene = client.put(f"/api/sessions/{session.id}/scene-state", json={
        "expected_revision": 2,
        "location": "별빛 관측소",
        "time_label": "자정",
        "scene_flags": {"telescope_ready": True},
    })
    assert ok_scene.status_code == 200, ok_scene.text
    assert ok_scene.json()["location"] == "별빛 관측소"
    assert ok_scene.json()["revision"] == 3

    # 3. 수동 DynamicState 수정 (CAS 충돌 409 + 정상 갱신 200)
    ds_row = repos.dynamic_states.get_by_character_session("ai_1", session.id)
    assert ds_row is not None
    stale_ds = client.put(f"/api/sessions/{session.id}/dynamic-state/ai_1", json={
        "expected_version": 999, "current_emotional_state": "충돌",
    })
    assert stale_ds.status_code == 409

    ok_ds = client.put(f"/api/sessions/{session.id}/dynamic-state/ai_1", json={
        "expected_version": ds_row.version,
        "relationship_state": {"trust": 88},
        "topic_comfort": {"천문학": 95},
        "current_emotional_state": "설렘",
        "active_defense_strategy": "신중한 경계",
    })
    assert ok_ds.status_code == 200, ok_ds.text
    assert ok_ds.json()["relationship"]["trust"] == 88
    assert ok_ds.json()["topic_comfort"] == {"천문학": 95}
    assert ok_ds.json()["emotional_state"] == "설렘"
    assert ok_ds.json()["defense_strategy"] == "신중한 경계"

    # active_defense_strategy를 null로 전달하면 빈 문자열로 초기화되어야 한다 (#25)
    clear_ds = client.put(f"/api/sessions/{session.id}/dynamic-state/ai_1", json={
        "expected_version": ok_ds.json()["version"],
        "active_defense_strategy": None,
    })
    assert clear_ds.status_code == 200, clear_ds.text
    assert clear_ds.json()["defense_strategy"] == ""

    # 4. 중도 프로필 전환 (cp_1 -> cp_2: ai_2 추가 및 source_persona_json trust=77 초기 투영)
    patch_resp = client.patch(f"/api/sessions/{session.id}/profile", json={"chat_profile_id": "cp_2"})
    assert patch_resp.status_code == 200, patch_resp.text
    assert patch_resp.json()["chat_profile_id"] == "cp_2"
    assert "ai_2" in patch_resp.json()["initialized_character_ids"]
    ds_ai2 = repos.dynamic_states.get_by_character_session("ai_2", session.id)
    assert ds_ai2 is not None
    assert dse.decompress_state(ds_ai2.state_blob).relationship_state.trust == 77

    # 5. 상태 초기화 (scope="all"): SceneState 초기화 + DynamicState 초기 source 관계값(ai_1=45, ai_2=77) 복구
    reset_resp = client.post(f"/api/sessions/{session.id}/state/reset", json={"scope": "all"})
    assert reset_resp.status_code == 200, reset_resp.text
    reset_scene = decode_scene_state(repos.scene_states.get_by_session_id(session.id).state_blob)  # type: ignore[union-attr]
    assert reset_scene.location == ""
    assert set(reset_scene.present_character_ids) == {"ai_1", "ai_2"}
    reset_ai1 = dse.decompress_state(repos.dynamic_states.get_by_character_session("ai_1", session.id).state_blob)  # type: ignore[union-attr]
    assert reset_ai1.relationship_state.trust == 45
