"""Round 2 Batch A 회귀 테스트: R2-H01, R2-H02, R2-H03, R2-M04, R2-M05, R2-H07(백엔드 가드)."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from chitchat.api.app import create_app
from chitchat.api.dependencies import (
    get_chat_service,
    get_dynamic_state_engine,
    get_profile_service,
    get_provider_service,
    get_repos,
)
from chitchat.db.models import (
    AIPersonaRow,
    Base,
    ChatProfileRow,
    ModelCacheRow,
    ModelProfileRow,
    ProviderProfileRow,
    UserPersonaRow,
)
from chitchat.db.repositories import RepositoryRegistry
from chitchat.domain.provider_contracts import ChatStreamChunk
from chitchat.domain.scene import TurnResult
from chitchat.services.chat_service import ChatService, SessionConflictError
from chitchat.services.dynamic_state_engine import DynamicStateEngine
from chitchat.services.post_turn_analyzer import PostTurnAnalyzer
from chitchat.services.profile_service import ProfileService
from chitchat.services.prompt_service import PromptService
from chitchat.services.provider_service import ProviderService
from chitchat.services.state_codec import decode_scene_state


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


def _seed(repos: RepositoryRegistry) -> None:
    now = datetime.now(timezone.utc).isoformat()
    repos.providers.upsert(ProviderProfileRow(
        id="prov_1", name="MockProv", provider_kind="openrouter",
        base_url="https://openrouter.ai/api/v1", enabled=1, timeout_seconds=10,
    ))
    repos.model_cache.upsert(ModelCacheRow(
        id="mc_1", provider_profile_id="prov_1", model_id="mock-model",
        display_name="Mock Model", context_window_tokens=16384, max_output_tokens=2048,
        supported_parameters_json='["temperature", "max_output_tokens"]',
        supports_streaming=1, supports_system_prompt=1, supports_json_mode=1,
        raw_json="{}", fetched_at=now,
    ))
    repos.model_profiles.upsert(ModelProfileRow(
        id="mp_1", name="Default Model", provider_profile_id="prov_1",
        model_id="mock-model", settings_json='{"temperature": 0.7, "max_output_tokens": 1024}',
    ))
    repos.user_personas.upsert(UserPersonaRow(
        id="up_1", name="모험가", description="탐험가", enabled=1,
    ))
    repos.ai_personas.upsert(AIPersonaRow(
        id="ai_1", name="세라", role_name="사서", personality="차분함", speaking_style="존댓말",
        source_persona_json=json.dumps({
            "social_model": {"relationship_state": {"trust": 60, "familiarity": 40}},
        }),
        enabled=1,
    ))
    repos.ai_personas.upsert(AIPersonaRow(
        id="ai_2", name="리안", role_name="기사", personality="과묵함", speaking_style="단호함",
        source_persona_json=json.dumps({
            "social_model": {"relationship_state": {"trust": 77, "familiarity": 22}},
        }),
        enabled=1,
    ))
    repos.chat_profiles.upsert(ChatProfileRow(
        id="cp_1", name="Profile A", model_profile_id="mp_1",
        ai_persona_ids_json='["ai_1"]',
        lorebook_ids_json="[]", worldbook_ids_json="[]",
        prompt_order_json="[]", system_base="system",
    ))
    repos.chat_profiles.upsert(ChatProfileRow(
        id="cp_2", name="Profile B", model_profile_id="mp_1",
        ai_persona_ids_json='["ai_2"]',
        lorebook_ids_json="[]", worldbook_ids_json="[]",
        prompt_order_json="[]", system_base="system",
    ))


class _Registry:
    def __init__(self, adapter: object) -> None:
        self.adapter = adapter

    def get(self, _kind: str) -> object:
        return self.adapter


# ============================================================
# R2-H01: reset_session_state() 후 memories 테이블 완전 삭제 & 유령 기억 미부활
# ============================================================


@pytest.mark.asyncio
async def test_r2_h01_reset_session_state_deletes_memories_and_stale_character_states() -> None:
    """R2-H01: scope='dynamic'/'all' 초기화 시 memories 테이블 전체 삭제 및 과거 프로필 캐릭터 상태 정리."""
    repos = _repos()
    _seed(repos)
    dse = DynamicStateEngine()
    chat = ChatService(repos, _Registry(MagicMock()), MagicMock(), PromptService(repos), dse)  # type: ignore[arg-type]
    session = chat.create_session("리셋 기억 검증", "cp_1", "up_1")

    # 1턴 기억 저장 (ai_1)
    u1 = chat.save_user_message(session.id, "비밀 열쇠를 숨겼어.")
    a1 = chat.save_assistant_message(session.id, "비밀 열쇠를 기억하겠습니다.")
    ds1_row = repos.dynamic_states.get_by_character_session("ai_1", session.id)
    assert ds1_row is not None
    state1 = dse.decompress_state(ds1_row.state_blob, expected_character_id="ai_1", expected_session_id=session.id)
    dse.add_memory(state1, "shared_experience", "비밀 열쇠를 제단 아래 숨겼다", "trust+10", turn_number=1)
    dse.increment_turn(state1)
    repos.apply_post_turn_result(
        turn_result=TurnResult(
            session_id=session.id, user_message_id=u1.id, assistant_message_id=a1.id,
            turn_number=1, summary="열쇠 숨김", outcome="dialogue",
            analysis_status="applied", dynamic_state_mode="ai",
        ),
        next_scene_state=None,
        dynamic_state_updates=[state1],
    )
    assert len(repos.dynamic_states.get_memories_for_dynamic_state(ds1_row.id)) == 1

    # 프로필 전환 (cp_1 -> cp_2: ai_2 추가, ai_1은 과거 프로필 상태가 됨) 후 ai_2 기억 추가
    await chat.switch_session_profile(session.id, "cp_2")
    u2 = chat.save_user_message(session.id, "리안, 방패를 들어줘.")
    a2 = chat.save_assistant_message(session.id, "방패를 들겠습니다.")
    ds2_row = repos.dynamic_states.get_by_character_session("ai_2", session.id)
    assert ds2_row is not None
    state2 = dse.decompress_state(ds2_row.state_blob, expected_character_id="ai_2", expected_session_id=session.id)
    dse.add_memory(state2, "shared_experience", "은빛 방패로 화살을 막아냈다", "trust+8", turn_number=2)
    dse.increment_turn(state2)
    repos.apply_post_turn_result(
        turn_result=TurnResult(
            session_id=session.id, user_message_id=u2.id, assistant_message_id=a2.id,
            turn_number=2, summary="방패 방어", outcome="dialogue",
            analysis_status="applied", dynamic_state_mode="ai",
        ),
        next_scene_state=None,
        dynamic_state_updates=[state2],
    )
    assert len(repos.dynamic_states.get_memories_for_dynamic_state(ds2_row.id)) == 1

    # scope="dynamic" 리셋
    await chat.reset_session_state(session.id, scope="dynamic")

    # ai_2 기억 0건, 과거 비활성 캐릭터 ai_1 상태와 기억도 정리되어야 함
    remaining_ds = repos.dynamic_states.get_all_by_session(session.id)
    assert [r.character_id for r in remaining_ds] == ["ai_2"]
    assert repos.dynamic_states.get_memories_for_dynamic_state(remaining_ds[0].id) == []
    assert repos.dynamic_states.get_memories_for_dynamic_state(ds1_row.id) == []

    # 프롬프트에 리셋 전 유령 기억이 절대 재주입되지 않아야 함
    assembled = PromptService(repos).build_prompt(
        chat_profile_id="cp_2", user_persona_id="up_1",
        history_messages=[], current_input="은빛 방패 기억나?",
        context_budget=16000, session_id=session.id,
    )
    assert "은빛 방패로 화살을 막아냈다" not in assembled.messages[0].content


# ============================================================
# R2-H02: 되감기 시 무변화 턴 포함 아카이브 기억 보존 + 사후 프로필 전환 캐릭터 정리
# ============================================================


@pytest.mark.asyncio
async def test_r2_h02_rewind_preserves_archived_memories_across_no_change_turns_and_prunes_post_snapshot_chars() -> None:
    """R2-H02: 무변화 턴으로 turn_number > ds.turn_count인 아카이브 기억이 되감기 시 오삭제되지 않고 사후 추가 캐릭터가 정리된다."""
    repos = _repos()
    _seed(repos)
    dse = DynamicStateEngine()
    chat = ChatService(repos, _Registry(MagicMock()), MagicMock(), PromptService(repos), dse)  # type: ignore[arg-type]
    session = chat.create_session("되감기 기억 보존", "cp_1", "up_1")

    # Turn 1~3: no_change 턴 (세션 turn_number는 1,2,3이지만 ai_1.turn_count는 여전히 0)
    for t in range(1, 4):
        u = chat.save_user_message(session.id, f"잡담 {t}")
        a = chat.save_assistant_message(session.id, f"응답 {t}")
        repos.apply_post_turn_result(
            turn_result=TurnResult(
                session_id=session.id, user_message_id=u.id, assistant_message_id=a.id,
                turn_number=t, summary=f"잡담 {t}", outcome="dialogue",
                analysis_status="no_change", dynamic_state_mode="unchanged",
            ),
            next_scene_state=None,
            dynamic_state_updates=[],
        )

    # Turn 4: ai_1 첫 기억 형성 (MemoryRow.turn_number == 4, ds_state.turn_count == 1)
    u4 = chat.save_user_message(session.id, "고대 지도를 발견했어")
    a4 = chat.save_assistant_message(session.id, "대단한 발견이네요.")
    ds1_row = repos.dynamic_states.get_by_character_session("ai_1", session.id)
    assert ds1_row is not None
    st = dse.decompress_state(ds1_row.state_blob, expected_character_id="ai_1", expected_session_id=session.id)
    mem4 = dse.add_memory(st, "shared_experience", "고대 지도를 서고에서 발견했다", "trust+5", turn_number=4)
    dse.increment_turn(st)  # turn_count == 1 (turn_number 4보다 작음!)
    repos.apply_post_turn_result(
        turn_result=TurnResult(
            session_id=session.id, user_message_id=u4.id, assistant_message_id=a4.id,
            turn_number=4, summary="지도 발견", outcome="dialogue",
            analysis_status="applied", dynamic_state_mode="ai",
        ),
        next_scene_state=None,
        dynamic_state_updates=[st],
    )

    # Turn 5: 프로필 전환(ai_2 사후 추가) 전에 스냅샷이 잡힌 뒤 Turn 5 진행
    # 먼저 Turn 5에 ai_1 상태만 스냅샷에 존재하도록 Turn 5 저장 후 프로필 전환 -> Turn 6 저장
    u5 = chat.save_user_message(session.id, "다음 방으로 가자")
    a5 = chat.save_assistant_message(session.id, "따라가겠습니다.")
    ds1_row = repos.dynamic_states.get_by_character_session("ai_1", session.id)
    assert ds1_row is not None
    st5 = dse.decompress_state(ds1_row.state_blob, expected_character_id="ai_1", expected_session_id=session.id)
    mem5 = dse.add_memory(st5, "shared_experience", "다음 방으로 이동했다", "trust+2", turn_number=5)
    dse.increment_turn(st5)
    repos.apply_post_turn_result(
        turn_result=TurnResult(
            session_id=session.id, user_message_id=u5.id, assistant_message_id=a5.id,
            turn_number=5, summary="이동", outcome="dialogue",
            analysis_status="applied", dynamic_state_mode="ai",
        ),
        next_scene_state=None,
        dynamic_state_updates=[st5],
    )

    # 스냅샷 이후 프로필 전환으로 ai_2 생성
    await chat.switch_session_profile(session.id, "cp_2")
    assert repos.dynamic_states.get_by_character_session("ai_2", session.id) is not None

    # Turn 5(u5)로 되감기 -> Turn 4까지의 기억(mem4, turn_number=4 > ds.turn_count=1)은 살아 있어야 하고,
    # mem5(turn_number=5)와 사후 생성된 ai_2 DynamicStateRow는 제거되어야 함!
    await chat.rewind_session(session.id, u5.id, include_target=True)

    mems_after = repos.dynamic_states.get_memories_for_dynamic_state(ds1_row.id)
    mem_ids_after = {m.id for m in mems_after}
    assert mem4.id in mem_ids_after
    assert mem5.id not in mem_ids_after
    assert repos.dynamic_states.get_by_character_session("ai_2", session.id) is None


# ============================================================
# R2-H03: retry_turn_analysis() 최신 턴 제한 + partial 재분석 시 이중 누적 방지
# ============================================================


@pytest.mark.asyncio
async def test_r2_h03_retry_analysis_blocks_non_latest_and_prevents_partial_double_accumulation() -> None:
    """R2-H03: 과거 턴 재분석 거부(422/ValueError), partial 턴 재분석 전 pre_dynamic_blobs_json 복원으로 이중 누적 방지."""
    repos = _repos()
    _seed(repos)
    dse = DynamicStateEngine()

    call_idx = {"n": 0}

    class _PartialThenAppliedAdapter:
        async def stream_chat(self, _p: object, _req: object, _k: object):
            call_idx["n"] += 1
            if call_idx["n"] == 1:
                # 1차: 잘못된 scene_patch (partial 유도) + trust +6 + event
                payload = {
                    "summary": "1차 부분 성공",
                    "outcome": "dialogue",
                    "player_commitments": [],
                    "npc_actions": [],
                    "established_facts": [],
                    "unresolved_hooks": [],
                    "scene_patch": {"expected_revision": 999, "location": "오류장소", "evidence": []},
                    "character_updates": [{
                        "character_id": "ai_1",
                        "relationship_changes": {"trust": 6},
                        "topic_comfort_changes": {"도서관": 10},
                        "memories": [{"trigger": "praise", "content": "칭찬을 들었다", "impact": "trust+6"}],
                        "emotional_state": "기쁨",
                        "event": {"type": "milestone", "description": "첫 칭찬", "impact": "trust+6"},
                    }],
                }
            else:
                # 2차 재분석: 유효한 applied (같은 trust +6 + event)
                payload = {
                    "summary": "2차 완전 성공",
                    "outcome": "dialogue",
                    "player_commitments": [],
                    "npc_actions": [],
                    "established_facts": [],
                    "unresolved_hooks": [],
                    "scene_patch": None,
                    "character_updates": [{
                        "character_id": "ai_1",
                        "relationship_changes": {"trust": 6},
                        "topic_comfort_changes": {"도서관": 10},
                        "memories": [{"trigger": "praise", "content": "칭찬을 들었다", "impact": "trust+6"}],
                        "emotional_state": "기쁨",
                        "event": {"type": "milestone", "description": "첫 칭찬", "impact": "trust+6"},
                    }],
                }
            yield ChatStreamChunk(delta=json.dumps(payload, ensure_ascii=False), finish_reason="stop")

    pta = PostTurnAnalyzer(repos, _Registry(_PartialThenAppliedAdapter()), MagicMock(), dse)
    chat = ChatService(repos, _Registry(MagicMock()), MagicMock(), PromptService(repos), dse, pta)  # type: ignore[arg-type]
    session = chat.create_session("재분석 무결성", "cp_1", "up_1")

    # Turn 1 (failed) + Turn 2 (partial)
    u1 = chat.save_user_message(session.id, "안녕")
    a1 = chat.save_assistant_message(session.id, "안녕하세요")
    repos.record_failed_turn_result(TurnResult(
        session_id=session.id, user_message_id=u1.id, assistant_message_id=a1.id,
        turn_number=1, summary="[분석 실패]", outcome="no_state_change",
        analysis_status="failed", analysis_error="timeout", dynamic_state_mode="unchanged",
    ))

    u2 = chat.save_user_message(session.id, "정말 잘했어!")
    a2 = chat.save_assistant_message(session.id, "감사합니다.")
    status1, _ = await chat._post_turn_process(session.id, u2, a2, 2)
    assert status1 == "partial"

    # 과거 턴(a1) 재분석은 거부되어야 함
    with pytest.raises(ValueError, match="최근|되감기"):
        await chat.retry_turn_analysis(session.id, a1.id)

    # 최신 턴(a2, partial) 재분석 -> 초기 trust=60 + 6 = 66 (12가 되어 72로 이중 누적되면 안 됨!)
    saved_tr = await chat.retry_turn_analysis(session.id, a2.id)
    assert saved_tr.analysis_status == "applied"

    ds_row = repos.dynamic_states.get_by_character_session("ai_1", session.id)
    assert ds_row is not None
    final_state = dse.decompress_state(ds_row.state_blob, expected_character_id="ai_1", expected_session_id=session.id)
    assert final_state.relationship_state.trust == 66
    assert final_state.relationship_state.topic_comfort["도서관"] == 60  # 50 + 10 (70 아님)
    assert len(final_state.events) == 1  # 이중 누적 없음
    assert final_state.turn_count == 1  # 이중 누적 없음


# ============================================================
# R2-M04 & R2-H07(백엔드 가드): 스트리밍 중 즉시 409 + assistant 되감기 쌍 user 제거 + stopped 가드
# ============================================================


@pytest.mark.asyncio
async def test_r2_m04_and_h07_immediate_409_while_locked_assistant_rewind_removes_user_and_stopped_guard() -> None:
    """R2-M04 & R2-H07: 락 점유 중 FD-10 즉시 409, assistant 되감기 시 쌍 user 함께 삭제, 비스트리밍 CancelledError 가드."""
    repos = _repos()
    _seed(repos)
    dse = DynamicStateEngine()
    chat = ChatService(repos, _Registry(MagicMock()), MagicMock(), PromptService(repos), dse)  # type: ignore[arg-type]
    session = chat.create_session("즉시 409 및 되감기", "cp_1", "up_1")

    u1 = chat.save_user_message(session.id, "첫 질문")
    a1 = chat.save_assistant_message(session.id, "첫 답변")
    u2 = chat.save_user_message(session.id, "둘째 질문")
    a2 = chat.save_assistant_message(session.id, "둘째 답변")
    repos.apply_post_turn_result(
        turn_result=TurnResult(
            session_id=session.id, user_message_id=u2.id, assistant_message_id=a2.id,
            turn_number=2, summary="둘째 턴", outcome="dialogue",
            analysis_status="no_change", dynamic_state_mode="unchanged",
        ),
        next_scene_state=None,
        dynamic_state_updates=[],
    )

    # 1. 세션 락을 점유한 상태에서 reset/rewind 요청 시 대기하지 않고 즉시 SessionConflictError(409) 발생
    async with chat._session_locks[session.id]:
        with pytest.raises(SessionConflictError):
            await asyncio.wait_for(chat.reset_session_state(session.id, scope="all"), timeout=0.2)
        with pytest.raises(SessionConflictError):
            await asyncio.wait_for(chat.rewind_session(session.id, a2.id, include_target=True), timeout=0.2)

    # 2. assistant 메시지(a2)에 include_target=True 되감기 시 쌍을 이룬 u2도 함께 제거되어 고아 user 없음
    res = await chat.rewind_session(session.id, a2.id, include_target=True)
    assert res["deleted_messages"] == 2
    remaining_ids = [m.id for m in chat.get_session_messages(session.id)]
    assert remaining_ids == [u1.id, a1.id]

    # 3. R2-H07 백엔드 가드: 세션 상태가 이미 active(비streaming)일 때 CancelledError가 InvalidSessionTransitionError를 유발하지 않아야 함
    s_row = repos.chat_sessions.get_by_id(session.id)
    assert s_row is not None
    s_row.status = "active"
    repos.chat_sessions.upsert(s_row)

    class _CancelAfterActiveAdapter:
        async def stream_chat(self, _p: object, _r: object, _k: object):
            # 스트리밍 도중 외부 요인으로 이미 active가 된 상태에서 CancelledError가 발생한 시나리오 시뮬레이션
            row = repos.chat_sessions.get_by_id(session.id)
            assert row is not None
            row.status = "active"
            repos.chat_sessions.upsert(row)
            raise asyncio.CancelledError()
            yield ChatStreamChunk(delta="")  # pragma: no cover

    chat2 = ChatService(repos, _Registry(_CancelAfterActiveAdapter()), MagicMock(), PromptService(repos), dse)  # type: ignore[arg-type]
    errors: list[str] = []
    await chat2.start_user_turn(
        session.id, "취소 테스트",
        lambda _d: None,
        lambda *_a: None,
        lambda e: errors.append(e),
    )
    assert errors == ["스트리밍이 취소되었습니다."]
    assert repos.chat_sessions.get_by_id(session.id).status == "active"  # type: ignore[union-attr]


# ============================================================
# R2-M05: PUT chat-profiles 동기화, PostTurnAnalyzer 초기 관계 투영, dynamic-state 필터링,
#         수동 편집 검증/rolling_digest/topic_comfort 32캡, delete_provider 원자성
# ============================================================


@pytest.mark.asyncio
async def test_r2_m05_profile_sync_dynamic_state_filter_manual_edit_validation_and_atomic_delete() -> None:
    """R2-M05: 프로필 수정 세션 동기화, dynamic-state 필터, 수동 편집 present_character_ids/topic_comfort/rolling_digest, delete_provider 원자성."""
    repos = _repos()
    _seed(repos)
    dse = DynamicStateEngine()
    chat_svc = ChatService(repos, _Registry(MagicMock()), MagicMock(), PromptService(repos), dse)  # type: ignore[arg-type]
    profile_svc = ProfileService(repos)
    key_store = MagicMock()
    prov_svc = ProviderService(repos, _Registry(MagicMock()), key_store)  # type: ignore[arg-type]

    app = create_app()
    app.dependency_overrides[get_repos] = lambda: repos
    app.dependency_overrides[get_chat_service] = lambda: chat_svc
    app.dependency_overrides[get_profile_service] = lambda: profile_svc
    app.dependency_overrides[get_provider_service] = lambda: prov_svc
    app.dependency_overrides[get_dynamic_state_engine] = lambda: dse

    client = TestClient(app)
    session = chat_svc.create_session("동기화 검증", "cp_1", "up_1")

    # 1. PUT /api/chat-profiles/cp_1 로 ai_2 추가 (ai_1 유지) -> 기존 세션에 ai_2 DynamicState가 source_persona_json(trust=77)로 초기화되어야 함
    upd = client.put("/api/chat-profiles/cp_1", json={
        "name": "Profile A+",
        "model_profile_id": "mp_1",
        "ai_persona_ids": ["ai_1", "ai_2"],
        "lorebook_ids": [],
        "worldbook_ids": [],
        "prompt_order_json": "[]",
        "system_base": "system",
    })
    assert upd.status_code == 200
    ds2_row = repos.dynamic_states.get_by_character_session("ai_2", session.id)
    assert ds2_row is not None
    ds2_state = dse.decompress_state(ds2_row.state_blob, expected_character_id="ai_2", expected_session_id=session.id)
    assert ds2_state.relationship_state.trust == 77

    # 2. 프로필에서 ai_1 제거(ai_2만 유지) -> GET /sessions/{id}/dynamic-state 는 제거된 ai_1을 필터링해야 함
    upd2 = client.put("/api/chat-profiles/cp_1", json={
        "name": "Profile A Only 2",
        "model_profile_id": "mp_1",
        "ai_persona_ids": ["ai_2"],
        "lorebook_ids": [],
        "worldbook_ids": [],
        "prompt_order_json": "[]",
        "system_base": "system",
    })
    assert upd2.status_code == 200
    ds_resp = client.get(f"/api/sessions/{session.id}/dynamic-state")
    assert ds_resp.status_code == 200
    char_ids = [c["character_id"] for c in ds_resp.json()["characters"]]
    assert char_ids == ["ai_2"]

    # 3. PUT /sessions/{id}/scene-state: 존재하지 않거나 프로필 밖 character_id 거부(422) + rolling_digest 편집 허용
    cur_scene = client.get(f"/api/sessions/{session.id}/scene-state").json()
    bad_char = client.put(f"/api/sessions/{session.id}/scene-state", json={
        "expected_revision": cur_scene["revision"],
        "present_character_ids": ["ai_ghost"],
    })
    assert bad_char.status_code == 422

    ok_scene = client.put(f"/api/sessions/{session.id}/scene-state", json={
        "expected_revision": cur_scene["revision"],
        "rolling_digest": "수동 편집된 장기 요약",
    })
    assert ok_scene.status_code == 200
    assert ok_scene.json()["rolling_digest"] == "수동 편집된 장기 요약"
    scene_row = repos.scene_states.get_by_session_id(session.id)
    assert scene_row is not None
    assert decode_scene_state(scene_row.state_blob, expected_session_id=session.id).rolling_digest == "수동 편집된 장기 요약"

    # 4. PUT /sessions/{id}/dynamic-state/ai_2: topic_comfort 33개 입력 시 422 거부
    too_many_topics = {f"topic_{i}": 50 for i in range(33)}
    bad_topics = client.put(f"/api/sessions/{session.id}/dynamic-state/ai_2", json={
        "expected_version": ds2_state.version,
        "topic_comfort": too_many_topics,
    })
    assert bad_topics.status_code == 422

    # 5. PostTurnAnalyzer가 사후 누락된 캐릭터의 초기 상태를 source_persona_json(trust=77)에서 투영하는지 확인
    repos.dynamic_states.delete_by_id(ds2_row.id)
    assert repos.dynamic_states.get_by_character_session("ai_2", session.id) is None

    class _NoopPlusOneAdapter:
        async def stream_chat(self, _p: object, _r: object, _k: object):
            yield ChatStreamChunk(delta=json.dumps({
                "summary": "테스트", "outcome": "dialogue",
                "player_commitments": [], "npc_actions": [],
                "established_facts": [], "unresolved_hooks": [],
                "scene_patch": None,
                "character_updates": [{
                    "character_id": "ai_2",
                    "relationship_changes": {"trust": 1},
                    "memories": [], "emotional_state": "", "event": None,
                }],
            }), finish_reason="stop")

    pta = PostTurnAnalyzer(repos, _Registry(_NoopPlusOneAdapter()), MagicMock(), dse)
    u = chat_svc.save_user_message(session.id, "하이")
    a = chat_svc.save_assistant_message(session.id, "반갑소")
    _tr, _ns, updates = await pta.analyze_turn(session.id, u.id, a.id, u.content, a.content, 1)
    assert len(updates) == 1
    assert updates[0].relationship_state.trust == 78  # 77 + 1 (50 + 1 = 51이 아님!)

    # 6. ProviderService.delete_provider() 단일 트랜잭션 원자성: 미사용 provider와 model_cache를 함께 삭제하고 실패 시 model_cache도 롤백
    repos.providers.upsert(ProviderProfileRow(
        id="prov_unused", name="Unused", provider_kind="lm_studio",
        base_url="http://127.0.0.1:1234/v1", enabled=1, timeout_seconds=10,
    ))
    repos.model_cache.upsert(ModelCacheRow(
        id="mc_unused", provider_profile_id="prov_unused", model_id="m_u",
        display_name="MU", context_window_tokens=4096, max_output_tokens=1024,
        supported_parameters_json="[]", supports_streaming=1, supports_system_prompt=1,
        supports_json_mode=0, raw_json="{}", fetched_at=datetime.now(timezone.utc).isoformat(),
    ))
    assert prov_svc.delete_provider("prov_unused") is True
    assert repos.providers.get_by_id("prov_unused") is None
    assert repos.model_cache.get_by_provider("prov_unused") == []
