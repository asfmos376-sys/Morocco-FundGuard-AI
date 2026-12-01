import pytest

from navigation_testing import navigate, open_view
from src.executive_workspace import MODULES, WORKSPACE_TAB
from src.workspace_navigation import CONTEXT, LANDING, PAGE_SECTION, SECTIONS


@pytest.mark.parametrize("language", ["English", "Français"])
def test_six_sections_first_and_only_active_subnavigation(language):
    app = open_view(LANDING, language=language)
    assert not app.exception
    assert len(SECTIONS) == 6
    assert set(PAGE_SECTION) == set(MODULES) | {LANDING}
    assert sum(len(pages) for _, pages in SECTIONS) == len(PAGE_SECTION) - len(CONTEXT)
    assert [button.key for button in app.sidebar.button] == [f"nav-section-{i}" for i in range(6)]
    for index, (_, pages) in enumerate(SECTIONS):
        next(button for button in app.sidebar.button if button.key == f"nav-section-{index}").click().run(timeout=30)
        assert not app.exception
        assert app.session_state[WORKSPACE_TAB] == pages[0]
        children = [button for button in app.sidebar.button if button.key.startswith("nav-page-")]
        assert [button.key.removeprefix("nav-page-") for button in children] == (list(pages) if len(pages) > 1 else [])
        for page in pages[1:]:
            next(button for button in app.sidebar.button if button.key == f"nav-page-{page}").click().run(timeout=30)
            assert not app.exception
            assert app.session_state[WORKSPACE_TAB] == page


def test_workspace_dark_theme_is_absent_from_protected_routes():
    app = open_view(LANDING)
    assert any('id="fg-unprotected-theme"' in item.proto.body for item in app.main.get("html"))
    for page in ("Explainable AI", "SmartFlow"):
        navigate(app, page)
        assert not app.exception
        assert all("fg-unprotected-theme" not in item.proto.body for item in app.get("html"))


def test_home_actions_and_risk_handoff_open_existing_workspaces():
    app = open_view(LANDING)
    for label, destination in (("Explore Market", "Market Intelligence"),
                               ("Investigate Risk", "Risk Command Center"),
                               ("Ask RASSID", "FundCopilot")):
        next(button for button in app.main.button if button.label == label).click().run(timeout=30)
        assert not app.exception and app.session_state[WORKSPACE_TAB] == destination
        navigate(app, LANDING)
    alert = next(button for button in app.main.button if button.key.startswith("home-alert-"))
    alert.click().run(timeout=30)
    assert not app.exception and app.session_state[WORKSPACE_TAB] == "AI Investigation Center"
    evidence, scope = app.session_state["workspace-investigation"]
    assert evidence.category and evidence.report_date and scope["frequency"] == "weekly"
    assert any(button.label == "Generate investigation brief" for button in app.main.button)
