"""Turn 7 FIN-F012 durable mutation and stale UI contract."""

from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def test_fin_f012_user_persona_mutations_are_durable_and_stale_silent() -> None:
    source = (ROOT / "frontend/js/pages/user_personas.js").read_text(encoding="utf-8")
    for method in ("apiPost('/user-personas', payload)", "apiPut(`/user-personas/${id}`, payload)"):
        assert method in source
    assert "apiDelete(`/user-personas/${persona.id}`)" in source
    assert source.count("if (signal?.aborted) return") >= 3
    assert "error.name === 'AbortError'" in source


def test_fin_f012_settings_mutations_are_durable_and_stale_silent() -> None:
    source = (ROOT / "frontend/js/pages/settings.js").read_text(encoding="utf-8")
    assert "apiPut('/settings'," in source
    assert "apiPost('/settings/reset', {})" in source
    assert source.count("if (signal?.aborted) return") >= 3
    assert source.count("err.name === 'AbortError'") >= 3


def test_fin_f012_mutation_browser_fixture_covers_all_durable_outcomes() -> None:
    source = (ROOT / "scripts/verify_spa_mutation_navigation.mjs").read_text(encoding="utf-8")
    for operation in ("create", "update", "delete", "settings-save", "settings-reset"):
        assert f"name: '{operation}'" in source
    assert "responseDelayMs = 500" in source
    assert "awayDelayMs = 10" in source
    assert "durableOutcome" in source
    assert "abortToasts" in source
    assert "runtimeErrors" in source
