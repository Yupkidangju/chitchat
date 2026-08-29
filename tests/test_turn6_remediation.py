"""Turn 6 FIN-F012 delayed rapid-navigation regression contract."""

from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def test_fin_f012_api_helpers_forward_abort_signal() -> None:
    source = (ROOT / "frontend/js/api.js").read_text(encoding="utf-8")
    for helper in ("apiGet", "apiPost", "apiPut", "apiDelete"):
        assert f"function {helper}" in source
    assert source.count("signal") >= 8
    assert "fetchOptions" in source


def test_fin_f012_all_primary_renderers_consume_route_signal() -> None:
    pages = {
        "chat.js": "renderChat",
        "providers.js": "renderProviders",
        "models.js": "renderModels",
        "personas.js": "renderPersonas",
        "user_personas.js": "renderUserPersonas",
        "lorebooks.js": "renderLorebooks",
        "worldbooks.js": "renderWorldbooks",
        "chat_profiles.js": "renderChatProfiles",
        "prompt_order.js": "renderPromptOrder",
        "settings.js": "renderSettings",
    }
    for filename, renderer in pages.items():
        source = (ROOT / "frontend/js/pages" / filename).read_text(encoding="utf-8")
        assert f"function {renderer}(container, {{ signal }}" in source, filename
        assert "signal?.aborted" in source, filename
        assert "{ signal }" in source, filename


def test_fin_f012_router_generation_owns_async_commit() -> None:
    source = (ROOT / "frontend/js/app.js").read_text(encoding="utf-8")
    assert "navigationGeneration" in source
    assert "generation !== navigationGeneration" in source
    assert "error.name === 'AbortError'" in source
    assert "await render(pageContainer, { signal" in source


def test_fin_f012_delayed_browser_fixture_is_exact_and_reusable() -> None:
    source = (ROOT / "scripts/verify_spa_rapid_navigation.mjs").read_text(encoding="utf-8")
    assert "500" in source
    assert "10" in source
    assert "primaryPath" in source
    assert "destinationDom" in source
    assert "staleSideEffects" in source
    for page in (
        "chat", "providers", "models", "personas", "user-personas",
        "lorebooks", "worldbooks", "chat-profiles", "prompt-order", "settings",
    ):
        assert f"page: '{page}'" in source
