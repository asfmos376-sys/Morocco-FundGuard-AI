import json
from pathlib import Path

from navigation_testing import navigate, open_view
from src.workspace_design import BACKGROUND
from src.workspace_navigation import PAGE_SECTION


def test_premium_components_are_scoped_to_overview_and_radar():
    app = open_view("Overview")
    overview_markup = [item.proto.body for item in app.main.get("html")]
    for name in PAGE_SECTION:
        tab = navigate(app, name).main
        assert not app.exception
        markup = [item.proto.body for item in tab.get("html")]
        palettes = [
            json.loads(chart.proto.spec)["layout"].get("paper_bgcolor")
            for chart in tab.get("plotly_chart")
        ]
        if name in {"Overview", "Risk Radar", "Forecast Lab", "Scenario Studio"}:
            assert any("fg-v2-banner" in body and "aria-label=" in body for body in markup)
            assert any("fg-v2-tag" in body and "<strong>Source" in body for body in markup)
            assert palettes and all(color == BACKGROUND for color in palettes)
        elif name != "AI Investigation Center":
            assert not any("fg-v2-" in body for body in markup)
            assert "#0B1220" not in palettes
    assert any("grid-template-columns: repeat(auto-fit" in body and ":focus-visible" in body
               for body in overview_markup)
    assert any('id="fg-overview-snapshot"' in body for body in overview_markup)
