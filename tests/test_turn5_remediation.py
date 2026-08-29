"""Turn 5 FIN-F005/F012 failure-specific regression fixtures."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from chitchat.domain.scene import SceneState, SceneStatePatch
from chitchat.services.post_turn_analyzer import validate_scene_mutation_evidence


ROOT = Path(__file__).resolve().parent.parent


def _evidence(
    operation: str,
    target: str,
    claim: str,
    *,
    source: str = "assistant",
    span: str | None = None,
) -> dict[str, str]:
    return {
        "operation": operation,
        "canonical_target": target,
        "normalized_claim": claim,
        "source_message": source,
        "source_span": span if span is not None else claim,
    }


@pytest.mark.parametrize(
    ("operation", "patch_field", "target"),
    [
        ("location_set", "location", "북문"),
        ("time_set", "time_label", "자정"),
        ("summary_set", "situation_summary", "북문 앞에서 경비가 교대했다"),
        ("event_add", "events_added", "경비 교대"),
        ("event_resolve", "events_resolved", "경비 교대"),
        ("fact_add", "facts_added", "왕은 살아 있다"),
        ("fact_remove", "facts_removed", "왕은 살아 있다"),
        ("hook_add", "hooks_added", "사라진 열쇠"),
        ("hook_resolve", "hooks_resolved", "사라진 열쇠"),
    ],
)
def test_fin_f005_text_operations_require_target_bound_exact_span(
    operation: str, patch_field: str, target: str,
) -> None:
    value: object = target if patch_field in {"location", "time_label", "situation_summary"} else [target]
    patch = {
        "expected_revision": 1,
        patch_field: value,
        "evidence": [_evidence(operation, target, target, span=f"확정: {target}")],
    }
    validate_scene_mutation_evidence("안녕", f"확정: {target}", patch)


@pytest.mark.parametrize(
    ("operation", "patch_field"),
    [("character_enter", "characters_entered"), ("character_leave", "characters_left")],
)
def test_fin_f005_character_operations_require_canonical_name(
    operation: str, patch_field: str,
) -> None:
    patch = {
        "expected_revision": 1,
        patch_field: ["ai_1"],
        "evidence": [_evidence(operation, "ai_1", "미라", span="미라가 북문을 지났다")],
    }
    validate_scene_mutation_evidence(
        "안녕", "미라가 북문을 지났다", patch, character_names={"ai_1": "미라"},
    )


def test_fin_f005_flag_operations_use_code_owned_state_aliases() -> None:
    locked = {
        "expected_revision": 1,
        "flags_set": {"door_locked": True},
        "evidence": [
            _evidence("flag_set", "door_locked", "문이 잠겼다", span="문이 잠겼다"),
        ],
    }
    unlocked = {
        "expected_revision": 1,
        "flags_removed": ["door_locked"],
        "evidence": [
            _evidence("flag_remove", "door_locked", "문이 이제 열렸다", span="문이 이제 열렸다"),
        ],
    }
    validate_scene_mutation_evidence("문을 본다", "문이 잠겼다", locked)
    validate_scene_mutation_evidence("문을 본다", "문이 이제 열렸다", unlocked)


@pytest.mark.parametrize(
    "patch",
    [
        {
            "expected_revision": 1,
            "facts_added": ["왕은 죽었다"],
            "evidence": [_evidence("fact_add", "왕은 죽었다", "안녕")],
        },
        {
            "expected_revision": 1,
            "flags_set": {"door_locked": True},
            "evidence": [_evidence("flag_set", "door_locked", "안녕")],
        },
    ],
)
def test_fin_f005_unrelated_existing_span_keeps_canon_and_revision_unchanged(
    patch: dict[str, Any],
) -> None:
    scene = SceneState(session_id="session", active_facts=["왕은 살아 있다"], revision=1)
    before = scene.model_dump()
    with pytest.raises(ValueError, match="evidence"):
        validate_scene_mutation_evidence("안녕", "미라가 웃었다", patch)
    assert scene.model_dump() == before


@pytest.mark.parametrize(
    ("field", "limit"),
    [("location", 200), ("time_label", 100), ("situation_summary", 2_000)],
)
def test_fin_f005_scalar_patch_and_evidence_max_bounds(field: str, limit: int) -> None:
    operation = {
        "location": "location_set",
        "time_label": "time_set",
        "situation_summary": "summary_set",
    }[field]
    target = "가" * limit
    patch = {
        "expected_revision": 1,
        field: target,
        "evidence": [_evidence(operation, target, target)],
    }
    validate_scene_mutation_evidence("", target, patch)
    with pytest.raises(ValueError):
        SceneStatePatch.model_validate({"expected_revision": 1, field: target + "가"})


@pytest.mark.parametrize(
    ("field", "operation"),
    [
        ("characters_entered", "character_enter"), ("characters_left", "character_leave"),
        ("events_added", "event_add"), ("events_resolved", "event_resolve"),
        ("facts_added", "fact_add"), ("facts_removed", "fact_remove"),
        ("hooks_added", "hook_add"), ("hooks_resolved", "hook_resolve"),
    ],
)
def test_fin_f005_list_operation_item_max_bound(field: str, operation: str) -> None:
    target = "가" * 500
    names = {target: target} if operation.startswith("character_") else None
    patch = {
        "expected_revision": 1,
        field: [target],
        "evidence": [_evidence(operation, target, target)],
    }
    validate_scene_mutation_evidence("", target, patch, character_names=names)
    with pytest.raises(ValidationError):
        SceneStatePatch.model_validate({"expected_revision": 1, field: [target + "가"]})


@pytest.mark.parametrize(
    ("field", "limit"),
    [
        ("characters_entered", 16), ("characters_left", 16),
        ("events_added", 16), ("events_resolved", 16),
        ("facts_added", 16), ("facts_removed", 16),
        ("hooks_added", 16), ("hooks_resolved", 16),
        ("flags_removed", 32),
    ],
)
def test_fin_f005_list_operation_count_max_bound(field: str, limit: int) -> None:
    values = [f"item_{index}" for index in range(limit)]
    SceneStatePatch.model_validate({"expected_revision": 1, field: values})
    with pytest.raises(ValidationError):
        SceneStatePatch.model_validate({"expected_revision": 1, field: values + ["overflow"]})


def test_fin_f005_flag_and_evidence_capacity_match_patch_maximum() -> None:
    flags = {f"flag_{index}": index for index in range(64)}
    SceneStatePatch.model_validate({"expected_revision": 1, "flags_set": flags})
    with pytest.raises(ValueError):
        SceneStatePatch.model_validate({
            "expected_revision": 1, "flags_set": {**flags, "flag_overflow": 65},
        })

    evidence = [
        _evidence("fact_add", f"target_{index}", f"target_{index}")
        for index in range(227)
    ]
    SceneStatePatch.model_validate({"expected_revision": 1, "evidence": evidence})
    with pytest.raises(ValidationError):
        SceneStatePatch.model_validate({
            "expected_revision": 1,
            "evidence": evidence + [_evidence("fact_add", "overflow", "overflow")],
        })


@pytest.mark.parametrize("visits", [1, 2, 10])
def test_fin_f012_route_scoped_listener_contract_is_applied_to_every_spa_page(
    visits: int,
) -> None:
    app = (ROOT / "frontend/js/app.js").read_text(encoding="utf-8")
    assert "new AbortController()" in app
    assert ".abort()" in app
    assert "signal" in app

    delegated_pages = {
        "personas.js", "lorebooks.js", "worldbooks.js", "providers.js",
        "models.js", "chat_profiles.js", "prompt_order.js",
    }
    for name in delegated_pages:
        source = (ROOT / "frontend/js/pages" / name).read_text(encoding="utf-8")
        assert "{ signal }" in source, (visits, name)
        assert re_count(source, "container.addEventListener") == 1, (visits, name)


def re_count(source: str, needle: str) -> int:
    return source.count(needle)
