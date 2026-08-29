"""Turn 4 독립 감사에서 재현된 residual의 failure-specific fixtures."""

from __future__ import annotations

import json
import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException

from chitchat.api.routes.chat import _stream_ai_response
from chitchat.api.routes.profiles import LoreVibeFillRequest, lore_vibe_fill
from chitchat.domain.vibe_fill import parse_vibe_response
from chitchat.services.post_turn_analyzer import validate_scene_mutation_evidence
from chitchat.services.vibe_fill_service import VibeReferenceValidationError


ROOT = Path(__file__).resolve().parent.parent
MAP_LIMIT = 2_000


def _persona_payload() -> dict[str, object]:
    return {
        "schema_version": "1.0",
        "generation_summary": {
            "input_vibe": "v", "interpretation": "i",
            "realism_level": "grounded", "core_tension": "t",
        },
        "fixed_canon": {
            "identity": {"name": "미라"}, "appearance": {}, "living": {}, "skills": {},
        },
        "core_dynamic": {},
        "social_model": {"relationship_state": {"topic_comfort": {}}},
        "behavior_rules": {}, "habits": {}, "emotional_dynamics": {},
        "memory_policy": {}, "response_rules": {}, "coherence_report": {},
    }


@pytest.mark.parametrize("key_size", [MAP_LIMIT - 1, MAP_LIMIT])
def test_fin_f002_dynamic_map_key_limit_minus_one_and_limit_pass(key_size: int) -> None:
    payload = _persona_payload()
    payload["social_model"]["relationship_state"]["topic_comfort"] = {  # type: ignore[index]
        "가" * key_size: 50,
    }
    assert parse_vibe_response(json.dumps(payload, ensure_ascii=False)).success is True


def test_fin_f002_dynamic_map_key_limit_plus_one_fails() -> None:
    payload = _persona_payload()
    payload["social_model"]["relationship_state"]["topic_comfort"] = {  # type: ignore[index]
        "가" * (MAP_LIMIT + 1): 50,
    }
    result = parse_vibe_response(json.dumps(payload, ensure_ascii=False))
    assert result.success is False
    assert "topic_comfort" in result.error


@pytest.mark.parametrize(("score", "valid"), [(-1, False), (0, True), (1, True), (99, True), (100, True), (101, False)])
def test_fin_f002_dynamic_map_value_limit_matrix(score: int, valid: bool) -> None:
    payload = _persona_payload()
    payload["social_model"]["relationship_state"]["topic_comfort"] = {"문": score}  # type: ignore[index]
    assert parse_vibe_response(json.dumps(payload, ensure_ascii=False)).success is valid


@pytest.mark.parametrize(("count", "valid"), [(31, True), (32, True), (33, False)])
def test_fin_f002_dynamic_map_count_limit_matrix(count: int, valid: bool) -> None:
    payload = _persona_payload()
    payload["social_model"]["relationship_state"]["topic_comfort"] = {  # type: ignore[index]
        f"topic_{index}": 50 for index in range(count)
    }
    assert parse_vibe_response(json.dumps(payload, ensure_ascii=False)).success is valid


def _flag_patch(operation: str, span: str, source_message: str = "assistant") -> dict[str, object]:
    patch: dict[str, object] = {
        "expected_revision": 1,
        "evidence": [{
            "operation": operation,
            "canonical_target": "door_locked",
            "normalized_claim": span,
            "source_message": source_message,
            "source_span": span,
        }],
    }
    if operation == "flag_set":
        patch["flags_set"] = {"door_locked": True}
    else:
        patch["flags_removed"] = ["door_locked"]
    return patch


def test_fin_f005_typed_flag_evidence_accepts_natural_exact_spans() -> None:
    validate_scene_mutation_evidence("문을 본다", "문이 잠겼다", _flag_patch("flag_set", "문이 잠겼다"))
    validate_scene_mutation_evidence("문을 본다", "문이 이제 열렸다", _flag_patch("flag_remove", "문이 이제 열렸다"))


@pytest.mark.parametrize(
    "evidence",
    [
        {"operation": "flag_set", "canonical_target": "other_flag", "normalized_claim": "문이 잠겼다", "source_message": "assistant", "source_span": "문이 잠겼다"},
        {"operation": "flag_set", "canonical_target": "door_locked", "normalized_claim": "없는 문장", "source_message": "assistant", "source_span": "없는 문장"},
        {"operation": "flag_set", "canonical_target": "door_locked", "normalized_claim": "문이 잠겼다", "source_message": "user", "source_span": "문이 잠겼다"},
    ],
)
def test_fin_f005_typed_flag_evidence_rejects_wrong_target_span_or_source(evidence: dict[str, str]) -> None:
    patch = {"expected_revision": 1, "flags_set": {"door_locked": True}, "evidence": [evidence]}
    with pytest.raises(ValueError, match="evidence"):
        validate_scene_mutation_evidence("문을 본다", "문이 잠겼다", patch)


@pytest.mark.asyncio
async def test_fin_f001_reference_validation_is_stable_422_before_provider() -> None:
    profile_service = MagicMock()
    profile_service.get_lorebook.return_value = SimpleNamespace(id="lb_1")
    vibe_service = MagicMock()
    vibe_service.generate_lore_entries = AsyncMock(
        side_effect=VibeReferenceValidationError("AIPersona를 찾을 수 없습니다."),
    )
    body = LoreVibeFillRequest(
        vibe_text="valid vibe", persona_ids=["ai_missing"],
        provider_profile_id="provider", model_id="model",
    )
    with pytest.raises(HTTPException) as caught:
        await lore_vibe_fill("lb_1", body, profile_service, vibe_service)
    assert caught.value.status_code == 422
    assert caught.value.detail == "선택한 참조가 유효하지 않습니다."
    vibe_service.generate_lore_entries.assert_awaited_once()


class _RecordingWebSocket:
    def __init__(self) -> None:
        self.sent: list[dict[str, object]] = []

    async def send_json(self, payload: dict[str, object]) -> None:
        self.sent.append(payload)


class _SecretErrorService:
    async def start_user_turn(self, _sid, _text, _on_chunk, _on_finish, on_error) -> None:
        on_error("provider secret body: TOKEN-DO-NOT-EXPOSE")


@pytest.mark.asyncio
async def test_fin_f019_websocket_error_is_allowlisted_and_secret_free() -> None:
    websocket = _RecordingWebSocket()
    await _stream_ai_response(websocket, _SecretErrorService(), "session", "hello")  # type: ignore[arg-type]
    assert websocket.sent == [{
        "type": "error",
        "code": "STREAM_FAILED",
        "content": "AI 스트리밍 처리에 실패했습니다.",
    }]
    assert "TOKEN-DO-NOT-EXPOSE" not in repr(websocket.sent)


def test_fin_f012_all_dialog_close_paths_use_controller() -> None:
    dialog = (ROOT / "frontend/js/dialog.js").read_text(encoding="utf-8")
    assert "export function closeDialog" in dialog
    assert "!modal.isConnected" in dialog
    for name in (
        "personas.js", "lorebooks.js", "worldbooks.js", "providers.js",
        "models.js", "chat_profiles.js", "chat_session.js", "chat_composer.js",
    ):
        source = (ROOT / "frontend/js/pages" / name).read_text(encoding="utf-8")
        if "activateDialog" in source:
            assert "closeDialog" in source, name
            assert re.search(r"\bmodal\.remove\(\)", source) is None, name


def test_fin_f013_whole_frontend_has_no_dynamic_attribute_interpolation() -> None:
    attribute_interpolation = re.compile(
        r"<[^>\n]*\b[\w:-]+=\"[^\"\n]*\$\{",
    )
    violations: list[str] = []
    for path in sorted((ROOT / "frontend/js").rglob("*.js")):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if attribute_interpolation.search(line):
                violations.append(f"{path.relative_to(ROOT)}:{number}: {line.strip()}")
    assert violations == []
