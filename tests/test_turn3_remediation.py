"""Independent Turn 3 residual failure fixtures."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from chitchat.api.routes.chat import _stream_ai_response
from chitchat.api.routes.personas import VibeFillRequest
from chitchat.api.routes.profiles import UserPersonaCreateRequest
from chitchat.db.models import (
    AIPersonaRow, Base, ChatProfileRow, LorebookRow,
    ModelCacheRow, ModelProfileRow, ProviderProfileRow, UserPersonaRow,
)
from chitchat.db.repositories import RepositoryRegistry
from chitchat.domain.provider_contracts import (
    ChatStreamChunk, ModelCapability, ProviderHealth,
)
from chitchat.domain.scene import TurnResult
from chitchat.domain.vibe_fill import parse_vibe_response
from chitchat.services.chat_service import ChatService
from chitchat.services.dynamic_state_engine import DynamicStateEngine
from chitchat.services.post_turn_analyzer import validate_scene_mutation_evidence
from chitchat.services.prompt_service import PromptService
from chitchat.services.provider_service import ProviderService
from chitchat.services.vibe_fill_service import VibeFillService


def _repos() -> RepositoryRegistry:
    engine = create_engine("sqlite:///:memory:")
    @event.listens_for(engine, "connect")
    def fk_on(connection: object, _record: object) -> None:
        cursor = connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()
    Base.metadata.create_all(engine)
    return RepositoryRegistry(sessionmaker(bind=engine, expire_on_commit=False))


def _persona_payload() -> dict[str, object]:
    return {
        "schema_version": "1.0",
        "generation_summary": {"input_vibe": "v", "interpretation": "i", "realism_level": "grounded", "core_tension": "t"},
        "fixed_canon": {"identity": {"name": "미라"}, "appearance": {}, "living": {}, "skills": {}},
        "core_dynamic": {}, "social_model": {}, "behavior_rules": {"when_uncertain": "wait"},
        "habits": {}, "emotional_dynamics": {}, "memory_policy": {}, "response_rules": {},
        "coherence_report": {},
    }


def _seed_sessions(repos: RepositoryRegistry) -> tuple[ChatService, str, str]:
    repos.providers.upsert(ProviderProfileRow(id="prov_seed", name="Provider", provider_kind="gemini"))
    repos.model_profiles.upsert(ModelProfileRow(
        id="mp_1", name="Model", provider_profile_id="prov_seed", model_id="m", settings_json="{}",
    ))
    repos.user_personas.upsert(UserPersonaRow(id="up_1", name="U", description="u"))
    repos.ai_personas.upsert(AIPersonaRow(
        id="ai_1", name="미라", role_name="R", personality="P", speaking_style="S",
        source_persona_json="{}",
    ))
    repos.chat_profiles.upsert(ChatProfileRow(
        id="cp_1", name="C", model_profile_id="mp_1", ai_persona_ids_json='["ai_1"]',
        lorebook_ids_json="[]", worldbook_ids_json="[]", prompt_order_json="[]", system_base="s",
    ))
    service = ChatService(repos, MagicMock(), MagicMock(), PromptService(repos), DynamicStateEngine())
    first = service.create_session("one", "cp_1", "up_1")
    second = service.create_session("two", "cp_1", "up_1")
    return service, first.id, second.id


def test_fin_f002_nested_wrong_type_is_rejected() -> None:
    payload = _persona_payload()
    payload["behavior_rules"] = {"when_uncertain": ["wrong", "type"]}
    result = parse_vibe_response(json.dumps(payload, ensure_ascii=False))
    assert result.success is False
    assert "behavior_rules" in result.error


def test_fin_f001_missing_disabled_persona_and_lore_reference_fail_closed() -> None:
    repos = _repos()
    service = VibeFillService(repos, MagicMock(), MagicMock())
    with pytest.raises(ValueError, match="AIPersona"):
        service._build_persona_sheet(["ai_missing"])
    repos.lorebooks.upsert(LorebookRow(id="lb_1", name="L", description=""))
    from chitchat.db.models import LoreEntryRow
    repos.lore_entries.upsert(LoreEntryRow(
        id="le_1", lorebook_id="lb_1", title="disabled", activation_keys_json='["a","b"]',
        content="SHOULD_NOT_LEAK", priority=100, enabled=0,
    ))
    with pytest.raises(ValueError, match="활성 Lore"):
        service._build_lore_summaries(["lb_1"])


class _HealthModelsAdapter:
    async def validate_connection(self, _profile, _key):
        return ProviderHealth(ok=True, provider_kind="gemini", checked_at_iso="now", message="ok")
    async def list_models(self, _profile, _key):
        return [
            ModelCapability(provider_kind="gemini", model_id="new1", display_name="new1", supported_parameters=set(), supports_streaming=True, supports_system_prompt=True, supports_json_mode=False, raw={}),
            ModelCapability(provider_kind="gemini", model_id="new2", display_name="new2", supported_parameters=set(), supports_streaming=True, supports_system_prompt=True, supports_json_mode=False, raw={}),
        ]


class _Registry:
    def __init__(self, adapter: object) -> None: self.adapter = adapter
    def get(self, _kind: str): return self.adapter


@pytest.mark.asyncio
async def test_fin_f003_model_cache_refresh_is_atomic(monkeypatch: pytest.MonkeyPatch) -> None:
    repos = _repos(); now = datetime.now(timezone.utc).isoformat()
    repos.providers.upsert(ProviderProfileRow(id="prov_1", name="P", provider_kind="gemini", enabled=1))
    repos.model_cache.upsert(ModelCacheRow(
        id="old", provider_profile_id="prov_1", model_id="old", display_name="old",
        supported_parameters_json="[]", supports_streaming=1, supports_system_prompt=1,
        supports_json_mode=0, raw_json="{}", fetched_at=now,
    ))
    original = repos.model_cache.replace_for_provider
    def fail_second(provider_id, rows):
        rows[1].id = rows[0].id
        return original(provider_id, rows)
    monkeypatch.setattr(repos.model_cache, "replace_for_provider", fail_second)
    svc = ProviderService(repos, _Registry(_HealthModelsAdapter()), MagicMock())  # type: ignore[arg-type]
    from sqlalchemy.exc import IntegrityError
    with pytest.raises(IntegrityError):
        await svc.fetch_models("prov_1")
    assert [row.model_id for row in repos.model_cache.get_by_provider("prov_1")] == ["old"]


class _NeverCloseStream:
    def __aiter__(self): return self
    async def __anext__(self):
        if getattr(self, "sent", False): raise StopAsyncIteration
        self.sent = True; return ChatStreamChunk(delta="{}", finish_reason="stop")
    async def aclose(self): await asyncio.Event().wait()


class _NeverCloseAdapter:
    def stream_chat(self, *_args): return _NeverCloseStream()


@pytest.mark.asyncio
async def test_fin_f004_stream_close_is_inside_deadline() -> None:
    svc = VibeFillService(MagicMock(), MagicMock(), MagicMock())
    profile = SimpleNamespace(timeout_seconds=0.02)
    started = asyncio.get_running_loop().time()
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(svc._collect_stream(_NeverCloseAdapter(), profile, MagicMock(), None), 0.2)  # type: ignore[arg-type]
    assert asyncio.get_running_loop().time() - started < 0.1


class _FailingWebSocket:
    async def send_json(self, _payload): raise RuntimeError("raw sender secret")


class _CallbackService:
    async def start_user_turn(self, _sid, _text, on_chunk, on_finish, _on_error):
        on_chunk("x"); on_finish("x", None, "msg", "no_change", 1)


@pytest.mark.asyncio
async def test_fin_f004_sender_failure_terminates_without_deadlock() -> None:
    with pytest.raises(RuntimeError, match="stable websocket send failure"):
        await asyncio.wait_for(_stream_ai_response(_FailingWebSocket(), _CallbackService(), "cs", "u"), 0.2)  # type: ignore[arg-type]
    main_source = (Path(__file__).resolve().parent.parent / "src/chitchat/main.py").read_text()
    assert "ws_max_size=32 * 1024" in main_source


def test_fin_f005_destructive_grounding_and_name_mapping() -> None:
    with pytest.raises(ValueError, match="evidence"):
        validate_scene_mutation_evidence(
            "안녕", "미라가 웃었다", {"expected_revision": 1, "facts_removed": ["왕은 살아 있다"]},
            character_names={"ai_1": "미라"},
        )
    validate_scene_mutation_evidence(
        "미라가 들어왔다", "미라가 인사했다",
        {
            "expected_revision": 1,
            "characters_entered": ["ai_1"],
            "evidence": [{
                "operation": "character_enter", "canonical_target": "ai_1",
                "normalized_claim": "미라",
                "source_message": "user", "source_span": "미라가 들어왔다",
            }],
        },
        character_names={"ai_1": "미라"},
    )


def test_fin_f006_failed_compensation_rejects_cross_session_messages() -> None:
    repos = _repos(); service, first, second = _seed_sessions(repos)
    user = service.save_user_message(first, "u")
    assistant = service.save_assistant_message(second, "a")
    failed = TurnResult(
        session_id=first, user_message_id=user.id, assistant_message_id=assistant.id,
        turn_number=1, summary="failed", outcome="no_state_change", analysis_status="failed",
        analysis_error="fixture", dynamic_state_mode="unchanged",
    )
    with pytest.raises(ValueError, match="attribution"):
        repos.record_failed_turn_result(failed)
    assert repos.turn_results.get_by_assistant_message_id(assistant.id) is None


def test_fin_f010_f012_f013_compact_recovery_dialog_and_dom_property_contract() -> None:
    root = Path(__file__).resolve().parent.parent
    layout = (root / "frontend/css/layout.css").read_text(encoding="utf-8")
    composer = (root / "frontend/js/pages/chat_composer.js").read_text(encoding="utf-8")
    modules = ["personas.js", "lorebooks.js", "worldbooks.js", "providers.js", "chat_session.js"]
    assert ".sidebar-footer" in layout and "display: none" not in layout.split(".sidebar-footer", 2)[-1][:100]
    assert ".onclose =" in composer and "다시 연결" in composer
    for module in modules:
        text = (root / "frontend/js/pages" / module).read_text(encoding="utf-8")
        assert "activateDialog" in text, module
        assert 'value="${escapeHtml(' not in text, module


def test_fin_f016_f019_language_fallback_and_utf8_bounds() -> None:
    assert VibeFillRequest(vibe_text="ok", provider_profile_id="p", model_id="m").output_language is None
    with pytest.raises(ValidationError):
        UserPersonaCreateRequest(name="U", description="가" * 30_000)
    chat_route = (Path(__file__).resolve().parent.parent / "src/chitchat/api/routes/chat.py").read_text()
    assert "reason=str(exc)" not in chat_route
