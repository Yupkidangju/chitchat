"""2026-08-28 multi-audit FIN-F001~FIN-F022 회귀 테스트."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from pathlib import Path
from time import perf_counter

import pytest
import zstandard as zstd
from pydantic import ValidationError
from sqlalchemy import create_engine, event, insert
from sqlalchemy.orm import sessionmaker

from chitchat.db.models import (
    AIPersonaRow,
    Base,
    ChatMessageRow,
    ChatProfileRow,
    DynamicStateRow,
    ModelProfileRow,
    ProviderProfileRow,
    UserPersonaRow,
)
from chitchat.db.repositories import RepositoryRegistry
from chitchat.api.routes.chat import get_session as get_session_route
from chitchat.api.routes.personas import list_personas
from chitchat.domain.dynamic_state import DynamicCharacterState, MemoryEntry, NarrativeEvent
from chitchat.domain.lorebook_matcher import match_lore_entries
from chitchat.domain.profiles import LoreEntryData
from chitchat.domain.prompt_assembler import assemble_prompt
from chitchat.domain.prompt_blocks import PromptBlock
from chitchat.domain.prompt_order import DEFAULT_PROMPT_ORDER, normalize_prompt_order
from chitchat.domain.scene import SceneState, SceneStatePatch, TurnResult
from chitchat.domain.provider_contracts import ChatStreamChunk
from chitchat.security.provider_urls import validate_provider_base_url
from chitchat.security.websocket import FrameRateLimiter, validate_websocket_peer
from chitchat.services.chat_service import ChatService
from chitchat.services.dynamic_state_engine import DynamicStateEngine, StateBlobError
from chitchat.services.prompt_service import PromptService
from chitchat.services.provider_service import ProviderService
from chitchat.services.post_turn_analyzer import (
    PostTurnAnalyzer,
    build_bounded_analysis_history,
    validate_player_commitments,
)
from chitchat.services.state_codec import encode_scene_state


def _repos() -> RepositoryRegistry:
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_connection: object, _connection_record: object) -> None:
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    return RepositoryRegistry(sessionmaker(bind=engine, expire_on_commit=False))


def _seed_session_dependencies(repos: RepositoryRegistry) -> tuple[str, str]:
    repos.providers.upsert(ProviderProfileRow(
        id="prov_1", name="Provider", provider_kind="gemini",
    ))
    repos.model_profiles.upsert(ModelProfileRow(
        id="mp_1", name="Model", provider_profile_id="prov_1",
        model_id="model", settings_json="{}",
    ))
    repos.user_personas.upsert(UserPersonaRow(
        id="up_1", name="User", description="사용자",
    ))
    repos.chat_profiles.upsert(ChatProfileRow(
        id="cp_1", name="Chat", model_profile_id="mp_1",
        ai_persona_ids_json='["ai_mira"]', prompt_order_json="[]",
        system_base="system",
    ))
    return "cp_1", "up_1"


def test_fin_f001_dynamic_state_uses_ai_persona_fk_and_pair_unique() -> None:
    repos = _repos()
    repos.ai_personas.upsert(AIPersonaRow(
        id="ai_mira", name="미라", role_name="관리자", personality="신중함",
        speaking_style="존댓말",
    ))
    chat_profile_id, user_persona_id = _seed_session_dependencies(repos)
    session_row = ChatService(
        repos, MagicMock(), MagicMock(), PromptService(repos),
    ).create_session("세션", chat_profile_id, user_persona_id)
    state = DynamicStateEngine().create_initial_state("ai_mira", session_row.id)
    repos.dynamic_states.upsert(DynamicStateRow(
        id="ds_1", character_id="ai_mira", session_id=session_row.id,
        state_blob=DynamicStateEngine().compress_state(state), version=1, turn_count=0,
    ))
    with pytest.raises(ValueError, match="이미 존재"):
        repos.dynamic_states.upsert(DynamicStateRow(
            id="ds_2", character_id="ai_mira", session_id=session_row.id,
            state_blob=DynamicStateEngine().compress_state(state), version=1, turn_count=0,
        ))


def test_fin_f004_prompt_order_normalizes_empty_and_rejects_drift() -> None:
    assert normalize_prompt_order([]) == DEFAULT_PROMPT_ORDER
    with pytest.raises(ValueError, match="중복"):
        normalize_prompt_order([
            {"kind": "system_base", "enabled": True, "order_index": 0},
            {"kind": "system_base", "enabled": True, "order_index": 10},
        ])
    with pytest.raises(ValueError, match="지원하지 않는"):
        normalize_prompt_order(["dynamic_state"])


def test_fin_f005_f012_total_budget_and_exact_history_provenance() -> None:
    order = [(item["kind"], item["enabled"]) for item in DEFAULT_PROMPT_ORDER]
    history = [
        ("user", "same"),
        ("assistant", "same"),
        ("user", "latest"),
    ]
    result = assemble_prompt(
        prompt_order=order,
        system_base="S",
        user_persona_text=None,
        ai_persona_text=None,
        worldbook_blocks=[PromptBlock.create("worldbook", "w" * 8_000)],
        lorebook_blocks=[],
        history_messages=history,
        current_input="now",
        context_budget=100,
        max_output_tokens=20,
        history_message_ids=["m1", "m2", "m3"],
    )
    assert result.total_tokens <= 80
    assert result.messages[-1].content == "now"
    roles = [message.role for message in result.messages if message.content == "same"]
    assert roles in ([], ["user", "assistant"])


def test_fin_f002_f004_reordered_prompt_preserves_enabled_sources() -> None:
    order = [
        ("current_input", True),
        ("lorebook", True),
        ("worldbook", True),
        ("ai_persona", True),
        ("user_persona", True),
        ("system_base", True),
        ("chat_history", True),
    ]
    result = assemble_prompt(
        prompt_order=order,
        system_base="SYSTEM",
        user_persona_text="USER PERSONA",
        ai_persona_text="AI PERSONA",
        dynamic_state_text="DYNAMIC STATE",
        worldbook_blocks=[PromptBlock.create("worldbook", "WORLD", "we_1")],
        lorebook_blocks=[PromptBlock.create("lorebook", "LORE", "le_1")],
        history_messages=[("assistant", "HISTORY")],
        current_input="NOW",
        context_budget=8192,
        max_output_tokens=1024,
    )
    assert {block.kind for block in result.blocks} == {
        "system_base", "user_persona", "ai_persona", "worldbook",
        "lorebook", "chat_history", "current_input",
    }
    system_content = result.messages[0].content
    for expected in ("SYSTEM", "USER PERSONA", "AI PERSONA", "DYNAMIC STATE", "WORLD", "LORE"):
        assert expected in system_content


def test_fin_f006_dynamic_live_state_is_bounded() -> None:
    state = DynamicCharacterState(character_id="ai_mira", session_id="cs_1")
    for index in range(1_000):
        state.memories.append(MemoryEntry(
            id=f"mem_{index}", trigger_type="event", content=str(index),
            turn_number=index, created_at_iso="2026-08-28T00:00:00+00:00",
        ))
        state.events.append(NarrativeEvent(
            id=f"evt_{index}", event_type="event", description=str(index),
            turn_number=index, created_at_iso="2026-08-28T00:00:00+00:00",
        ))
    DynamicStateEngine().bound_live_state(state)
    assert len(state.memories) == 32
    assert state.memories[0].id == "mem_968"
    assert len(state.events) == 16
    assert state.events[0].id == "evt_984"


def test_fin_f007_blank_and_duplicate_lore_keys_rejected() -> None:
    with pytest.raises(ValidationError):
        LoreEntryData(
            id="le_1", lorebook_id="lb_1", title="T",
            activation_keys=["   "], content="C",
        )
    with pytest.raises(ValidationError):
        LoreEntryData(
            id="le_1", lorebook_id="lb_1", title="T",
            activation_keys=["Magic", " magic "], content="C",
        )
    unsafe = LoreEntryData.model_construct(
        id="le_1", lorebook_id="lb_1", title="T",
        activation_keys=[" "], content="C", priority=100, enabled=True,
    )
    assert match_lore_entries([unsafe], ["unrelated"]) == []


def test_fin_f009_session_creation_persists_revision_one_scene() -> None:
    repos = _repos()
    _seed_session_dependencies(repos)
    service = ChatService(repos, MagicMock(), MagicMock(), PromptService(repos))
    session_row = service.create_session("세션", "cp_1", "up_1")
    scene_row = repos.scene_states.get_by_session_id(session_row.id)
    assert scene_row is not None
    assert scene_row.revision == 1


def test_fin_f010_bool_flags_and_bounded_continuity_round_trip() -> None:
    scene = SceneState(session_id="cs_1", scene_flags={"ready": True})
    next_scene = scene.apply_patch(SceneStatePatch(
        expected_revision=1,
        facts_added=["열쇠는 미라가 보관한다"],
        hooks_added=["봉인된 문"],
    ), turn_number=1, now_iso="2026-08-28T00:00:00+00:00")
    assert next_scene.scene_flags["ready"] is True
    assert next_scene.active_facts == ["열쇠는 미라가 보관한다"]
    assert next_scene.unresolved_hooks == ["봉인된 문"]


def test_fin_f018_provider_url_policy_is_kind_specific() -> None:
    assert validate_provider_base_url("gemini", None) is None
    assert validate_provider_base_url("openrouter", "https://openrouter.ai/api/v1") == (
        "https://openrouter.ai/api/v1"
    )
    with pytest.raises(ValueError):
        validate_provider_base_url("openrouter", "http://127.0.0.1:8000/v1")
    assert validate_provider_base_url("lm_studio", "http://localhost:1234/v1") == (
        "http://localhost:1234/v1"
    )
    with pytest.raises(ValueError):
        validate_provider_base_url("lm_studio", "http://169.254.169.254/v1")
    with pytest.raises(ValueError):
        validate_provider_base_url("lm_studio", "http://loopback.example/v1")


def test_fin_f020_blob_decode_is_bounded_and_diagnostic() -> None:
    engine = DynamicStateEngine()
    with pytest.raises(StateBlobError, match="손상"):
        engine.decompress_state(b"not-zstd")
    oversized = zstd.ZstdCompressor().compress(json.dumps({"data": "x" * 5_000_000}).encode())
    with pytest.raises(StateBlobError, match="상한"):
        engine.decompress_state(oversized)


def test_fin_f011_f013_turn_result_is_idempotent_and_dynamic_state_uses_cas() -> None:
    repos = _repos()
    repos.ai_personas.upsert(AIPersonaRow(
        id="ai_mira", name="미라", role_name="관리자", personality="신중함",
        speaking_style="존댓말",
    ))
    _seed_session_dependencies(repos)
    service = ChatService(repos, MagicMock(), MagicMock(), PromptService(repos))
    session_row = service.create_session("세션", "cp_1", "up_1")
    user = service.save_user_message(session_row.id, "문을 연다")
    assistant = service.save_assistant_message(session_row.id, "문이 열렸다")
    result = TurnResult(
        session_id=session_row.id, user_message_id=user.id,
        assistant_message_id=assistant.id, turn_number=1,
        summary="문이 열렸다", outcome="action_succeeded",
        analysis_status="no_change", dynamic_state_mode="unchanged",
    )
    repos.apply_post_turn_result(
        turn_result=result, next_scene_state=None, dynamic_state_updates=[],
    )
    with pytest.raises(ValueError, match="이미"):
        repos.apply_post_turn_result(
            turn_result=result, next_scene_state=None, dynamic_state_updates=[],
        )

    user2 = service.save_user_message(session_row.id, "다가간다")
    assistant2 = service.save_assistant_message(session_row.id, "미라가 바라본다")
    initial = DynamicStateEngine().create_initial_state("ai_mira", session_row.id)
    repos.dynamic_states.upsert(DynamicStateRow(
        id="ds_1", character_id="ai_mira", session_id=session_row.id,
        state_blob=DynamicStateEngine().compress_state(initial), version=1, turn_count=0,
    ))
    stale = initial.model_copy(deep=True)
    stale.version = 3
    stale.turn_count = 2
    stale_result = TurnResult(
        session_id=session_row.id, user_message_id=user2.id,
        assistant_message_id=assistant2.id, turn_number=2,
        summary="상태 변경", outcome="dialogue", analysis_status="applied",
        dynamic_state_mode="ai",
    )
    with pytest.raises(ValueError, match="CAS"):
        repos.apply_post_turn_result(
            turn_result=stale_result, next_scene_state=None,
            dynamic_state_updates=[stale],
        )
    assert repos.turn_results.get_by_assistant_message_id(assistant2.id) is None


def test_fin_f015_session_delete_removes_complete_state_graph() -> None:
    repos = _repos()
    repos.ai_personas.upsert(AIPersonaRow(
        id="ai_mira", name="미라", role_name="관리자", personality="신중함",
        speaking_style="존댓말",
    ))
    _seed_session_dependencies(repos)
    service = ChatService(repos, MagicMock(), MagicMock(), PromptService(repos))
    session_row = service.create_session("세션", "cp_1", "up_1")
    user = service.save_user_message(session_row.id, "안녕")
    assistant = service.save_assistant_message(session_row.id, "반가워")
    repos.record_failed_turn_result(TurnResult(
        session_id=session_row.id, user_message_id=user.id,
        assistant_message_id=assistant.id, turn_number=1,
        summary="분석 실패", outcome="no_state_change", analysis_status="failed",
        analysis_error="fixture", dynamic_state_mode="unchanged",
    ))
    state = DynamicStateEngine().create_initial_state("ai_mira", session_row.id)
    repos.dynamic_states.upsert(DynamicStateRow(
        id="ds_1", character_id="ai_mira", session_id=session_row.id,
        state_blob=DynamicStateEngine().compress_state(state), version=1, turn_count=0,
    ))
    assert service.delete_session(session_row.id) is True
    assert repos.chat_sessions.get_by_id(session_row.id) is None
    assert repos.scene_states.get_by_session_id(session_row.id) is None
    assert repos.dynamic_states.get_by_character_session("ai_mira", session_row.id) is None
    assert repos.turn_results.get_by_session_id(session_row.id) == []


@pytest.mark.asyncio
async def test_fin_f016_post_turn_timeout_records_durable_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    async def slow_analyze(**_kwargs: object) -> None:
        await asyncio.sleep(0.05)

    repos = MagicMock()
    repos.scene_states.get_by_session_id.return_value = SimpleNamespace(revision=7)
    analyzer = MagicMock()
    analyzer.analyze_turn = AsyncMock(side_effect=slow_analyze)
    service = ChatService(
        repos, MagicMock(), MagicMock(), MagicMock(), post_turn_analyzer=analyzer,
    )
    monkeypatch.setattr("chitchat.services.chat_service.POST_TURN_TIMEOUT_SECONDS", 0.001)
    status, revision = await service._post_turn_process(
        "cs_1", SimpleNamespace(id="msg_u", content="u"),
        SimpleNamespace(id="msg_a", content="a"), 1,
    )
    assert (status, revision) == ("failed", 7)
    repos.record_failed_turn_result.assert_called_once()


def test_fin_f017_websocket_peer_frame_and_rate_limits() -> None:
    validate_websocket_peer(
        origin="http://localhost:8000", client_host="127.0.0.1",
        allowed_origins={"http://localhost:8000"},
    )
    with pytest.raises(ValueError, match="Origin"):
        validate_websocket_peer(
            origin="http://evil.example", client_host="127.0.0.1",
            allowed_origins={"http://localhost:8000"},
        )
    limiter = FrameRateLimiter()
    with pytest.raises(ValueError, match="32 KiB"):
        limiter.check("가" * 20_000)
    for _ in range(4):
        limiter.check("ok")
    with pytest.raises(ValueError, match="rate"):
        limiter.check("too-fast")


def test_fin_f017_session_capability_is_bound_and_rotated() -> None:
    repos = _repos()
    _seed_session_dependencies(repos)
    service = ChatService(repos, MagicMock(), MagicMock(), PromptService(repos))
    session_row = service.create_session("세션", "cp_1", "up_1")
    first = service.issue_ws_capability(session_row.id)
    assert service.validate_ws_capability(session_row.id, first)
    second = service.issue_ws_capability(session_row.id)
    assert first != second
    assert not service.validate_ws_capability(session_row.id, first)
    assert service.validate_ws_capability(session_row.id, second)
    assert service.consume_ws_capability(session_row.id, second)
    assert not service.validate_ws_capability(session_row.id, second)


def test_fin_f017_rate_limit_is_aggregated_by_session() -> None:
    repos = _repos()
    service = ChatService(repos, MagicMock(), MagicMock(), PromptService(repos))
    for _ in range(4):
        service.check_ws_frame("cs_shared", "from-any-connection")
    with pytest.raises(ValueError, match="rate"):
        service.check_ws_frame("cs_shared", "fifth-frame")


@pytest.mark.asyncio
async def test_fin_f013_user_save_is_inside_session_coordinator() -> None:
    repos = _repos()
    _seed_session_dependencies(repos)
    service = ChatService(repos, MagicMock(), MagicMock(), PromptService(repos))
    session_row = service.create_session("세션", "cp_1", "up_1")
    first_entered = asyncio.Event()
    release_first = asyncio.Event()
    call_count = 0

    async def fake_stream(
        _session_id: str, _on_chunk: object, _on_finish: object,
        _on_error: object, _user_message_id: str | None,
    ) -> None:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            first_entered.set()
            await release_first.wait()

    service._start_stream_unlocked = fake_stream  # type: ignore[method-assign]
    first = asyncio.create_task(service.start_user_turn(
        session_row.id, "FIRST", lambda _c: None, lambda *_a: None, lambda _e: None,
    ))
    await first_entered.wait()
    second = asyncio.create_task(service.start_user_turn(
        session_row.id, "SECOND", lambda _c: None, lambda *_a: None, lambda _e: None,
    ))
    await asyncio.sleep(0.01)
    assert [row.content for row in repos.chat_messages.get_by_session(session_row.id)] == ["FIRST"]
    rejected: list[str] = []
    await service.start_user_turn(
        session_row.id, "THIRD", lambda _c: None, lambda *_a: None, rejected.append,
    )
    assert rejected and "가득" in rejected[0]
    release_first.set()
    await asyncio.gather(first, second)
    assert [row.content for row in repos.chat_messages.get_by_session(session_row.id)] == [
        "FIRST", "SECOND",
    ]


@pytest.mark.asyncio
async def test_fin_f011_cancel_after_assistant_save_records_durable_failure() -> None:
    repos = MagicMock()
    analyzer = MagicMock()

    async def never_finishes(**_kwargs: object) -> None:
        await asyncio.Event().wait()

    analyzer.analyze_turn = AsyncMock(side_effect=never_finishes)
    service = ChatService(
        repos, MagicMock(), MagicMock(), MagicMock(), post_turn_analyzer=analyzer,
    )
    task = asyncio.create_task(service._post_turn_process(
        "cs_1", SimpleNamespace(id="msg_u", content="u"),
        SimpleNamespace(id="msg_a", content="a"), 1,
    ))
    await asyncio.sleep(0.01)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    repos.record_failed_turn_result.assert_called_once()


def test_fin_f022_secret_write_is_compensated_and_delete_failure_stops_db() -> None:
    repos = MagicMock()
    repos.providers.upsert.side_effect = RuntimeError("db failed")
    key_store = MagicMock()
    key_store.set_key.return_value = "secret-ref"
    service = ProviderService(repos, MagicMock(), key_store)
    with pytest.raises(RuntimeError, match="db failed"):
        service.save_provider("P", "openrouter", api_key="secret")
    key_store.delete_key.assert_called_once()

    provider = SimpleNamespace(
        id="prov_1", secret_ref="ref", provider_kind="openrouter",
    )
    repos = MagicMock()
    repos.providers.get_by_id.return_value = provider
    repos.model_profiles.get_all.return_value = []
    key_store = MagicMock()
    key_store.delete_key.side_effect = RuntimeError("secret delete failed")
    service = ProviderService(repos, MagicMock(), key_store)
    with pytest.raises(RuntimeError, match="secret delete failed"):
        service.delete_provider("prov_1")
    repos.providers.delete_by_id.assert_not_called()

    repos = MagicMock()
    repos.providers.get_by_id.return_value = provider
    repos.model_profiles.get_all.return_value = []
    repos.model_cache.delete_by_provider.side_effect = RuntimeError("db delete failed")
    key_store = MagicMock()
    key_store.get_key.return_value = "existing-secret"
    service = ProviderService(repos, MagicMock(), key_store)
    with pytest.raises(RuntimeError, match="db delete failed"):
        service.delete_provider("prov_1")
    key_store.set_key.assert_called_once_with("prov_1", "openrouter", "existing-secret")


def test_fin_f022_provider_kind_transition_is_rejected() -> None:
    repos = MagicMock()
    repos.providers.get_by_id.return_value = SimpleNamespace(
        id="prov_1", provider_kind="openrouter", secret_ref="ref",
    )
    service = ProviderService(repos, MagicMock(), MagicMock())
    with pytest.raises(ValueError, match="변경할 수 없습니다"):
        service.save_provider(
            "Changed", "gemini", api_key="new", existing_id="prov_1",
        )
    repos.providers.upsert.assert_not_called()


def test_fin_f002_f003_live_state_and_continuity_reach_next_prompt() -> None:
    repos = _repos()
    repos.ai_personas.upsert(AIPersonaRow(
        id="ai_mira", name="미라", role_name="관리자", personality="신중함",
        speaking_style="존댓말",
    ))
    _seed_session_dependencies(repos)
    service = ChatService(repos, MagicMock(), MagicMock(), PromptService(repos))
    session_row = service.create_session("세션", "cp_1", "up_1")
    scene_row = repos.scene_states.get_by_session_id(session_row.id)
    assert scene_row is not None
    scene = SceneState(
        session_id=session_row.id,
        active_facts=["열쇠는 미라가 보관한다"],
        unresolved_hooks=["봉인된 문"],
        updated_at_iso="2026-08-28T00:00:00+00:00",
    )
    scene_row.state_blob = encode_scene_state(scene)
    repos.scene_states.upsert(scene_row)

    dynamic = DynamicStateEngine().create_initial_state("ai_mira", session_row.id)
    dynamic.current_emotional_state = "경계하지만 호기심이 있음"
    repos.dynamic_states.upsert(DynamicStateRow(
        id="ds_1", character_id="ai_mira", session_id=session_row.id,
        state_blob=DynamicStateEngine().compress_state(dynamic), version=1, turn_count=0,
    ))
    assembled = PromptService(repos).build_prompt(
        chat_profile_id="cp_1", user_persona_id="up_1", history_messages=[],
        current_input="문을 살핀다", context_budget=8192, max_output_tokens=1024,
        session_id=session_row.id,
    )
    system = assembled.messages[0].content
    assert "열쇠는 미라가 보관한다" in system
    assert "봉인된 문" in system
    assert "경계하지만 호기심이 있음" in system


@pytest.mark.asyncio
async def test_fin_f001_persona_api_lists_canonical_ai_personas() -> None:
    repos = _repos()
    repos.ai_personas.upsert(AIPersonaRow(
        id="ai_mira", name="미라", role_name="관리자", personality="신중함",
        speaking_style="존댓말", source_persona_json=json.dumps({
            "generation_summary": {"core_tension": "신뢰와 경계", "realism_level": "grounded"},
        }, ensure_ascii=False),
    ))
    items = await list_personas(repos)
    assert [item.id for item in items] == ["ai_mira"]
    assert items[0].core_tension == "신뢰와 경계"


@pytest.mark.asyncio
async def test_fin_f008_updates_only_attributed_character_and_rejects_unknown() -> None:
    repos = _repos()
    for character_id, name in (("ai_mira", "미라"), ("ai_yuna", "유나")):
        repos.ai_personas.upsert(AIPersonaRow(
            id=character_id, name=name, role_name="NPC", personality="신중함",
            speaking_style="존댓말",
        ))
    _seed_session_dependencies(repos)
    profile = repos.chat_profiles.get_by_id("cp_1")
    assert profile is not None
    profile.ai_persona_ids_json = '["ai_mira", "ai_yuna"]'
    repos.chat_profiles.upsert(profile)
    service = ChatService(repos, MagicMock(), MagicMock(), PromptService(repos))
    session_row = service.create_session("세션", "cp_1", "up_1")
    user = service.save_user_message(session_row.id, "미라에게 고맙다고 말한다")
    assistant = service.save_assistant_message(session_row.id, "미라가 미소 짓는다")

    payload = json.dumps({
        "summary": "미라가 감사 인사를 받음",
        "outcome": "dialogue",
        "player_commitments": [],
        "npc_actions": ["미라가 미소 지음"],
        "established_facts": [],
        "unresolved_hooks": [],
        "scene_patch": None,
        "character_updates": [{
            "character_id": "ai_mira",
            "relationship_changes": {"trust": 2},
            "memories": [],
            "emotional_state": "기쁨",
            "event": None,
        }],
    }, ensure_ascii=False)

    class Adapter:
        async def stream_chat(self, *_args: object) -> object:
            yield ChatStreamChunk(delta=payload, finish_reason="stop")

    registry = MagicMock()
    registry.get.return_value = Adapter()
    analyzer = PostTurnAnalyzer(repos, registry, MagicMock(), DynamicStateEngine())
    result, next_scene, updates = await analyzer.analyze_turn(
        session_row.id, user.id, assistant.id, user.content, assistant.content, 1,
    )
    assert result.analysis_status == "applied"
    assert next_scene is None
    assert [state.character_id for state in updates] == ["ai_mira"]
    assert updates[0].relationship_state.trust == 32

    payload = payload.replace('"ai_mira"', '"ai_ghost"')
    failed, _, failed_updates = await analyzer.analyze_turn(
        session_row.id, user.id, assistant.id, user.content, assistant.content, 1,
    )
    assert failed.analysis_status == "failed"
    assert failed_updates == []


@pytest.mark.parametrize(
    "user_text,commitment",
    [
        ("문을 열까?", "문을"),
        ("문을 열지 않는다.", "문을 열지 않는다"),
        ("문을 열려고 한다.", "문을 열려고 한다"),
        ("열쇠가 있으면 문을 연다.", "열쇠가 있으면 문을 연다"),
    ],
)
def test_fin_f008_non_declarative_commitments_are_rejected(
    user_text: str, commitment: str,
) -> None:
    with pytest.raises(ValueError, match="선언 절"):
        validate_player_commitments(user_text, [commitment])


def test_fin_f008_exact_declarative_commitment_is_accepted() -> None:
    assert validate_player_commitments("나는 문을 연다.", ["나는 문을 연다"]) == ["나는 문을 연다"]


def test_fin_f005_analysis_history_is_bounded_and_keeps_latest_pair() -> None:
    rows = [
        SimpleNamespace(role="assistant", content=f"OLD-{index}-" + "x" * (2 * 1024 * 1024))
        for index in range(8)
    ]
    rows.extend([
        SimpleNamespace(role="user", content="LATEST USER"),
        SimpleNamespace(role="assistant", content="LATEST ASSISTANT"),
    ])
    history = build_bounded_analysis_history(rows)
    assert len(history.encode("utf-8")) <= 64 * 1024
    assert "LATEST USER" in history
    assert "LATEST ASSISTANT" in history
    analyzer = PostTurnAnalyzer(MagicMock(), MagicMock(), MagicMock(), DynamicStateEngine())
    prompt = analyzer._build_prompt(
        SceneState(session_id="cs_1"),
        [DynamicStateEngine().create_initial_state("ai_1", "cs_1")],
        "AI", history,
    )
    assert len(prompt.encode("utf-8")) <= 256 * 1024


def test_fin_f021_known_dom_sinks_escape_external_values() -> None:
    root = Path(__file__).resolve().parent.parent
    composer = (root / "frontend/js/pages/chat_composer.js").read_text(encoding="utf-8")
    lorebooks = (root / "frontend/js/pages/lorebooks.js").read_text(encoding="utf-8")
    assert "${state.emotional_state}" not in composer
    assert "[${m.trigger}]" not in composer
    assert "[${e.activation_keys.join(', ')}]" not in lorebooks


def test_dbg_f005_session_history_uses_bounded_cursor_pages() -> None:
    repos = _repos()
    _seed_session_dependencies(repos)
    service = ChatService(repos, MagicMock(), MagicMock(), PromptService(repos))
    session_row = service.create_session("세션", "cp_1", "up_1")
    for index in range(120):
        service.save_user_message(session_row.id, f"message-{index:03d}")
    first, has_more = service.get_session_message_page(session_row.id, limit=50)
    assert has_more is True
    assert len(first) == 50
    assert first[0].content == "message-070"
    older, older_has_more = service.get_session_message_page(
        session_row.id, limit=50, before_id=first[0].id,
    )
    assert older_has_more is True
    assert older[0].content == "message-020"
    assert older[-1].content == "message-069"


@pytest.mark.parametrize("message_count", [1_000, 10_000, 100_000])
def test_fin_f012_scaled_multi_session_messages_use_indexed_hot_paths(
    message_count: int,
) -> None:
    repos = _repos()
    _seed_session_dependencies(repos)
    service = ChatService(repos, MagicMock(), MagicMock(), PromptService(repos))
    session_row = service.create_session("세션", "cp_1", "up_1")
    distractor_session = service.create_session("다른 세션", "cp_1", "up_1")
    with repos.chat_messages._session_factory() as db:
        for start in range(0, message_count, 5_000):
            stop = min(start + 5_000, message_count)
            rows = []
            for index in range(start, stop):
                rows.extend((
                    {
                        "id": f"msg_bulk_{message_count}_{index:06d}",
                        "session_id": session_row.id,
                        "role": "user",
                        "content": f"bulk-{index:06d}",
                        "prompt_snapshot_json": None,
                        "token_estimate": 3,
                        "created_at": "2026-08-28T00:00:00+00:00",
                    },
                    {
                        "id": f"msg_noise_{message_count}_{index:06d}",
                        "session_id": distractor_session.id,
                        "role": "assistant",
                        "content": f"noise-{index:06d}",
                        "prompt_snapshot_json": None,
                        "token_estimate": 3,
                        "created_at": "2026-08-28T00:00:00+00:00",
                    },
                ))
            db.execute(insert(ChatMessageRow), rows)
        db.commit()
    recent_started = perf_counter()
    recent = repos.chat_messages.get_recent_by_session(session_row.id, limit=64)
    recent_elapsed = perf_counter() - recent_started
    page_started = perf_counter()
    page, has_more = service.get_session_message_preview_page(session_row.id, limit=50)
    page_elapsed = perf_counter() - page_started
    count_started = perf_counter()
    count = repos.chat_messages.count_by_session_role(session_row.id, "user")
    count_elapsed = perf_counter() - count_started
    assert has_more is True
    assert len(recent) == 64
    assert len(page) == 50
    assert page[-1].content == f"bulk-{message_count - 1:06d}"
    assert count == message_count
    assert max(recent_elapsed, page_elapsed, count_elapsed) < 0.1

    with repos.chat_messages._session_factory() as db:
        connection = db.connection()
        recent_plan = connection.exec_driver_sql(
            "EXPLAIN QUERY PLAN SELECT * FROM chat_messages "
            "WHERE session_id=? ORDER BY created_at DESC, id DESC LIMIT 64",
            (session_row.id,),
        ).all()
        cursor_plan = connection.exec_driver_sql(
            "EXPLAIN QUERY PLAN SELECT id, session_id, role, "
            "substr(CAST(content AS BLOB), 1, 262144), "
            "length(CAST(content AS BLOB)), created_at "
            "FROM chat_messages WHERE session_id=? "
            "AND (created_at < ? OR (created_at = ? AND id < ?)) "
            "ORDER BY created_at DESC, id DESC LIMIT 51",
            (session_row.id, page[0].created_at, page[0].created_at, page[0].id),
        ).all()
        count_plan = connection.exec_driver_sql(
            "EXPLAIN QUERY PLAN SELECT count(*) FROM chat_messages "
            "WHERE session_id=? AND role=?",
            (session_row.id, "user"),
        ).all()
    plan_text = " ".join(str(row[3]) for row in recent_plan + cursor_plan + count_plan)
    assert "ix_chat_messages_session_created_id" in plan_text
    assert "ix_chat_messages_session_role" in plan_text
    assert "SCAN chat_messages" not in plan_text
    assert "USE TEMP B-TREE" not in plan_text


def test_dbg_f005_frontend_history_has_dom_bound_and_on_demand_snapshot() -> None:
    root = Path(__file__).resolve().parent.parent
    session_js = (root / "frontend/js/pages/chat_session.js").read_text(encoding="utf-8")
    utils_js = (root / "frontend/js/pages/chat_utils.js").read_text(encoding="utf-8")
    chat_route = (root / "src/chitchat/api/routes/chat.py").read_text(encoding="utf-8")
    assert "MAX_RENDERED_MESSAGES = 500" in utils_js
    assert "enforceMessageDomLimit(messagesEl)" in session_js
    assert "limit=50" in session_js
    session_detail = chat_route.split('@router.get("/sessions/{session_id}")', 1)[1].split(
        '@router.post("/sessions/{session_id}/ws-capability")', 1,
    )[0]
    assert '"prompt_snapshot_json"' not in session_detail


@pytest.mark.asyncio
async def test_fin_f005_legacy_oversized_first_row_is_bounded_preview() -> None:
    repos = _repos()
    _seed_session_dependencies(repos)
    service = ChatService(repos, MagicMock(), MagicMock(), PromptService(repos))
    session_row = service.create_session("세션", "cp_1", "up_1")
    repos.chat_messages.insert(ChatMessageRow(
        id="msg_old", session_id=session_row.id, role="user", content="OLDER",
        prompt_snapshot_json=None, token_estimate=2,
        created_at="2026-08-28T00:00:00+00:00",
    ))
    oversized = "가" * (3 * 1024 * 1024 // 3)
    for index in range(9):
        repos.chat_messages.insert(ChatMessageRow(
            id=f"msg_legacy_big_{index}", session_id=session_row.id, role="assistant",
            content=oversized, prompt_snapshot_json="{}", token_estimate=999999,
            created_at=f"2026-08-28T00:00:{index + 1:02d}+00:00",
        ))
    first = await get_session_route(
        session_row.id, limit=50, before=None, svc=service,
    )
    assert sum(
        len(message["content"].encode("utf-8")) for message in first["messages"]
    ) <= 2 * 1024 * 1024
    preview = next(
        message for message in first["messages"] if message["id"] == "msg_legacy_big_0"
    )
    assert len(preview["content"].encode("utf-8")) <= 256 * 1024
    assert preview["content_truncated"] is True
    assert preview["original_content_bytes"] == len(oversized.encode("utf-8"))
    assert first["has_more"] is True
    assert first["next_before"] == "msg_legacy_big_0"
    older = await get_session_route(
        session_row.id, limit=50, before=first["next_before"], svc=service,
    )
    assert [message["content"] for message in older["messages"]] == ["OLDER"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "payload_bytes",
    [2 * 1024 * 1024 - 1, 2 * 1024 * 1024, 2 * 1024 * 1024 + 1, 100 * 1024 * 1024],
    ids=["2mib-minus-1", "2mib", "2mib-plus-1", "100mib"],
)
async def test_fin_f005_legacy_boundaries_are_bounded_in_first_and_middle_positions(
    payload_bytes: int,
) -> None:
    repos = _repos()
    _seed_session_dependencies(repos)
    service = ChatService(repos, MagicMock(), MagicMock(), PromptService(repos))
    session_row = service.create_session("세션", "cp_1", "up_1")
    for message_id, content, created_at in (
        ("msg_old", "OLDER", "2026-08-28T00:00:00+00:00"),
        ("msg_target", "x" * payload_bytes, "2026-08-28T00:00:01+00:00"),
        ("msg_newer", "NEWER", "2026-08-28T00:00:02+00:00"),
    ):
        repos.chat_messages.insert(ChatMessageRow(
            id=message_id,
            session_id=session_row.id,
            role="assistant",
            content=content,
            prompt_snapshot_json=None,
            token_estimate=1,
            created_at=created_at,
        ))

    middle_page = await get_session_route(
        session_row.id, limit=3, before=None, svc=service,
    )
    target_in_middle = next(
        message for message in middle_page["messages"] if message["id"] == "msg_target"
    )
    first_page = await get_session_route(
        session_row.id, limit=1, before="msg_newer", svc=service,
    )
    target_as_first = first_page["messages"][0]

    for response, target in (
        (middle_page, target_in_middle),
        (first_page, target_as_first),
    ):
        assert target["id"] == "msg_target"
        assert len(target["content"].encode("utf-8")) <= 256 * 1024
        assert target["content_truncated"] is True
        assert target["original_content_bytes"] == payload_bytes
        assert sum(
            len(message["content"].encode("utf-8")) for message in response["messages"]
        ) <= 2 * 1024 * 1024


def test_build_script_uses_canonical_version() -> None:
    root = Path(__file__).resolve().parent.parent
    build_script = (root / "scripts/build.py").read_text(encoding="utf-8")
    assert 'from chitchat import __version__ as APP_VERSION' in build_script
    assert 'zip_name = f"chitchat-v{APP_VERSION}-' in build_script
    index = (root / "frontend/index.html").read_text(encoding="utf-8")
    app_js = (root / "frontend/js/app.js").read_text(encoding="utf-8")
    assert '<span class="app-version">v1.0.0</span>' not in index
    assert "versionEl.textContent = `v${data.version}`" in app_js
