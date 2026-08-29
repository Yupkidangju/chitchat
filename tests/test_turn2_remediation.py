"""Multi-audit Turn 2 FIN-F001~FIN-F020 결정적 회귀."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from chitchat.api.routes.chat import _stream_ai_response
from chitchat.db.models import (
    AIPersonaRow, Base, ChatProfileRow, LorebookRow, ModelCacheRow,
    ModelProfileRow, ProviderProfileRow, UserPersonaRow, WorldbookRow,
)
from chitchat.db.repositories import RepositoryRegistry
from chitchat.domain.provider_contracts import ChatStreamChunk
from chitchat.services.chat_service import ChatService
from chitchat.services.dynamic_state_engine import DynamicStateEngine, StateBlobError
from chitchat.services.post_turn_analyzer import validate_scene_mutation_evidence
from chitchat.services.post_turn_analyzer import PostTurnAnalyzer
from chitchat.services.profile_service import ProfileService
from chitchat.services.prompt_service import PromptService


def _repos() -> RepositoryRegistry:
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def enable_fk(connection: object, _record: object) -> None:
        cursor = connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    return RepositoryRegistry(sessionmaker(bind=engine, expire_on_commit=False))


def _seed_runtime(repos: RepositoryRegistry, *, source: dict[str, object] | None = None) -> None:
    now = datetime.now(timezone.utc).isoformat()
    repos.providers.upsert(ProviderProfileRow(
        id="prov_1", name="Provider", provider_kind="gemini", enabled=1,
        timeout_seconds=5,
    ))
    repos.model_cache.upsert(ModelCacheRow(
        id="mc_1", provider_profile_id="prov_1", model_id="model",
        display_name="Model", context_window_tokens=8192, max_output_tokens=2048,
        supported_parameters_json=json.dumps(["max_output_tokens"]),
        supports_streaming=1, supports_system_prompt=1, supports_json_mode=0,
        raw_json="{}", fetched_at=now,
    ))
    repos.model_profiles.upsert(ModelProfileRow(
        id="mp_1", name="Model", provider_profile_id="prov_1",
        model_id="model", settings_json='{"max_output_tokens": 1024}',
    ))
    repos.user_personas.upsert(UserPersonaRow(
        id="up_1", name="User", description="탐험가", boundaries="내 행동을 대신 확정하지 않는다",
    ))
    repos.ai_personas.upsert(AIPersonaRow(
        id="ai_1", name="미라", role_name="관리자", personality="신중함",
        speaking_style="존댓말", source_persona_json=json.dumps(source or {}), enabled=1,
    ))
    repos.chat_profiles.upsert(ChatProfileRow(
        id="cp_1", name="Chat", model_profile_id="mp_1",
        ai_persona_ids_json='["ai_1"]', lorebook_ids_json="[]",
        worldbook_ids_json="[]", prompt_order_json="[]", system_base="system",
    ))


class _Registry:
    def __init__(self, adapter: object) -> None:
        self.adapter = adapter

    def get(self, _kind: str) -> object:
        return self.adapter


@pytest.mark.asyncio
async def test_fin_f002_f009_source_policy_and_initial_relationship_reach_first_prompt() -> None:
    source = {
        "social_model": {"relationship_state": {"trust": 91}},
        "behavior_rules": {"when_uncertain": "POLICY_SENTINEL"},
    }
    repos = _repos()
    _seed_runtime(repos, source=source)
    service = ChatService(repos, _Registry(MagicMock()), MagicMock(), PromptService(repos))  # type: ignore[arg-type]
    session = service.create_session("S", "cp_1", "up_1")
    row = repos.dynamic_states.get_by_character_session("ai_1", session.id)
    assert row is not None
    state = DynamicStateEngine().decompress_state(
        row.state_blob, expected_character_id="ai_1", expected_session_id=session.id,
    )
    assert state.relationship_state.trust == 91
    prompt = service.build_prompt_preview(session.id, "안녕")
    assert "POLICY_SENTINEL" in prompt.messages[0].content
    assert "신뢰: 91/100" in prompt.messages[0].content


def test_fin_f006_blob_identity_fails_closed() -> None:
    engine = DynamicStateEngine()
    state = engine.create_initial_state("ai_1", "cs_1")
    blob = engine.compress_state(state)
    with pytest.raises(StateBlobError, match="identity"):
        engine.decompress_state(blob, expected_character_id="ai_other", expected_session_id="cs_1")


def test_fin_f003_batch_is_idempotent_atomic_and_world_category_is_persisted() -> None:
    repos = _repos()
    repos.lorebooks.upsert(LorebookRow(id="lb_1", name="Lore", description=""))
    repos.worldbooks.upsert(WorldbookRow(id="wb_1", name="World", description=""))
    service = ProfileService(repos)
    lore = [{
        "title": "유물", "activation_keys": ["유물", "artifact"],
        "content": "고대 유물", "priority": 200,
    }]
    first = service.save_lore_entries_batch("lb_1", lore, "request-1234")
    retry = service.save_lore_entries_batch("lb_1", lore, "request-1234")
    assert [row.id for row in first] == [row.id for row in retry]
    world = [{"title": "[역사] 전쟁", "category": "history", "content": "전쟁", "priority": 400}]
    saved = service.save_world_entries_batch("wb_1", world, "request-5678")
    assert saved[0].category == "history"
    with pytest.raises((KeyError, ValueError)):
        service.save_world_entries_batch(
            "wb_1", world + [{"title": "broken"}], "request-broken",
        )
    assert len(service.get_world_entries("wb_1")) == 1


def test_fin_f005_ungrounded_scene_mutation_is_rejected() -> None:
    with pytest.raises(ValueError, match="evidence"):
        validate_scene_mutation_evidence(
            "오늘 날씨가 좋다", "미라가 고개를 끄덕였다",
            {"expected_revision": 1, "facts_added": ["사용자가 왕위에 올랐다"]},
        )
    validate_scene_mutation_evidence(
        "나는 북문을 연다", "북문이 열렸다",
        {
            "expected_revision": 1,
            "facts_added": ["북문이 열렸다"],
            "evidence": [{
                "operation": "fact_add", "canonical_target": "북문이 열렸다",
                "normalized_claim": "북문이 열렸다",
                "source_message": "assistant", "source_span": "북문이 열렸다",
            }],
        },
    )


class _JsonAdapter:
    def __init__(self, payload: dict[str, object]) -> None:
        self.payload = payload

    async def stream_chat(self, _profile: object, _request: object, _key: object):
        yield ChatStreamChunk(delta=json.dumps(self.payload), finish_reason="stop")


@pytest.mark.asyncio
async def test_fin_f005_semantic_noop_character_update_is_no_change() -> None:
    repos = _repos()
    _seed_runtime(repos)
    chat = ChatService(repos, _Registry(MagicMock()), MagicMock(), PromptService(repos))  # type: ignore[arg-type]
    session = chat.create_session("S", "cp_1", "up_1")
    user = chat.save_user_message(session.id, "안녕")
    assistant = chat.save_assistant_message(session.id, "안녕하세요")
    payload: dict[str, object] = {
        "summary": "대화", "outcome": "no_state_change", "player_commitments": [],
        "npc_actions": [], "established_facts": [], "unresolved_hooks": [],
        "scene_patch": None,
        "character_updates": [{
            "character_id": "ai_1", "relationship_changes": {"trust": 0},
            "memories": [], "emotional_state": "neutral", "event": None,
        }],
    }
    analyzer = PostTurnAnalyzer(
        repos, _Registry(_JsonAdapter(payload)), MagicMock(), DynamicStateEngine(),
    )
    result, next_scene, updates = await analyzer.analyze_turn(
        session.id, user.id, assistant.id, user.content, assistant.content, 1,
    )
    assert result.analysis_status == "no_change"
    assert next_scene is None and updates == []
    row = repos.dynamic_states.get_by_character_session("ai_1", session.id)
    assert row is not None and row.version == 1


class _EmptyAdapter:
    async def stream_chat(self, _profile: object, _request: object, _key: object):
        yield ChatStreamChunk(delta="", finish_reason="stop")


@pytest.mark.asyncio
async def test_fin_f004_empty_provider_stream_never_persists_assistant_success() -> None:
    repos = _repos()
    _seed_runtime(repos)
    service = ChatService(
        repos, _Registry(_EmptyAdapter()), MagicMock(), PromptService(repos),
    )  # type: ignore[arg-type]
    session = service.create_session("S", "cp_1", "up_1")
    errors: list[str] = []
    await service.start_user_turn(
        session.id, "안녕", lambda _delta: None, lambda *_args: None, errors.append,
    )
    assert errors == ["AI 스트리밍 처리에 실패했습니다."]
    assert repos.chat_messages.count_by_session_role(session.id, "assistant") == 0
    assert repos.chat_sessions.get_by_id(session.id).status == "failed"  # type: ignore[union-attr]


class _SlowWebSocket:
    def __init__(self) -> None:
        self.sent: list[dict[str, object]] = []

    async def send_json(self, payload: dict[str, object]) -> None:
        import asyncio
        await asyncio.sleep(0.01)
        self.sent.append(payload)


class _CallbackChatService:
    async def start_user_turn(self, _session: str, _content: str, on_chunk, on_finish, _on_error) -> None:
        on_chunk("A")
        on_finish("A", None, "msg_1", "no_change", 1)


@pytest.mark.asyncio
async def test_fin_f004_websocket_sender_is_awaited_and_ordered() -> None:
    websocket = _SlowWebSocket()
    await _stream_ai_response(websocket, _CallbackChatService(), "cs_1", "hello")  # type: ignore[arg-type]
    assert [item["type"] for item in websocket.sent] == ["chunk", "done"]


def test_fin_f012_f013_frontend_accessibility_and_dom_guards() -> None:
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    index = (root / "frontend/index.html").read_text(encoding="utf-8")
    app = (root / "frontend/js/app.js").read_text(encoding="utf-8")
    chat = (root / "frontend/js/pages/chat.js").read_text(encoding="utf-8")
    session = (root / "frontend/js/pages/chat_session.js").read_text(encoding="utf-8")
    persona = (root / "frontend/js/pages/personas.js").read_text(encoding="utf-8")
    assert '<button type="button" class="nav-item' in index
    assert "err.stack || err.message" not in app
    assert 'role="tablist"' in chat and 'role="tabpanel"' in chat
    assert "historyLoading" in session and "renderedMessageIds" in session
    assert "${p.realism_level}" not in persona
