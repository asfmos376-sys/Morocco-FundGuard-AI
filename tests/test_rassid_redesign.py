from datetime import date, datetime
import json
import re

from navigation_testing import navigate, open_view
from src.branding import ICON, LOGO, SUBTITLE, date_label, number
from src.executive_workspace import WORKSPACE_TAB
from src.workspace_navigation import LANDING, LABELS, SECTIONS


def test_french_default_brand_and_formatting():
    app = open_view(LANDING, language=None)
    assert not app.exception
    assert [button.label for button in app.sidebar.button] == [section[1] for section, _ in SECTIONS]
    body = " ".join(item.proto.body for item in app.get("html"))
    assert all(item in body for item in ("RASSID", "رصيد", SUBTITLE, "Actif net total", "Flux nets"))
    assert "<svg" in LOGO and "رصيد" in LOGO
    assert ICON.startswith("data:image/svg+xml;base64,")
    assert number(25843, 0) == "25 843"
    assert number(1250.5) == "1 250,50"
    assert date_label(date(2026, 11, 9)) == "09/11/2026"
    assert re.search(r"[+-]\d+,\d{2} %", body)


def test_french_quick_actions_and_submenus():
    app = open_view(LANDING, language=None)
    for label, destination in (("Explorer le marché", "Market Intelligence"),
                               ("Analyser les risques", "Risk Command Center"),
                               ("Interroger RASSID", "FundCopilot")):
        next(button for button in app.main.button if button.label == label).click().run(timeout=30)
        assert not app.exception
        assert app.session_state[WORKSPACE_TAB] == destination
        section = next(pages for _, pages in SECTIONS if destination in pages)
        assert [button.label for button in app.sidebar.button if button.key.startswith("nav-page-")] == [
            LABELS[page][1] for page in section
        ]
        navigate(app, LANDING)


def test_filters_and_language_survive_navigation():
    app = open_view("Overview", language=None)
    date_widget = app.sidebar.date_input(key="legacy-dates")
    first, last = date_widget.value
    date_widget.set_value((first, last.replace(day=1))).run(timeout=30)
    expected = app.sidebar.date_input(key="legacy-dates").value
    categories = app.sidebar.multiselect(key="legacy-categories")
    selected = categories.options[:1]
    categories.set_value(selected).run(timeout=30)
    navigate(app, LANDING)
    app.sidebar.radio(key="workspace-language").set_value("English").run(timeout=30)
    assert app.sidebar.button(key="nav-section-0").label == "Executive Overview"
    navigate(app, "Overview")
    assert not app.exception
    assert app.sidebar.date_input(key="legacy-dates").value == expected
    assert app.sidebar.multiselect(key="legacy-categories").value == selected


def test_french_assistant_suggestion_runs_locally(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    app = open_view("FundCopilot", language=None)
    question = "Comment évolue le marché des OPCVM ?"
    next(button for button in app.main.button if button.label == question).click().run(timeout=30)
    assert not app.exception
    prompt, response, mode = app.session_state["fundcopilot_history"][-1]
    assert mode == "Deterministic"
    assert "Tendance historique hebdomadaire" in prompt
    assert any(step["tool"] == "analyze_historical_trend" and step["status"] == "ok" for step in response.steps)
    assert app.main.get("plotly_chart") and app.main.get("download_button")


def test_french_correlations_render_all_canonical_results():
    app = open_view("Correlation analysis", language=None)
    for frequency, method in (("monthly", "pearson"), ("weekly", "spearman")):
        next(widget for widget in app.main.radio if widget.label == "Fréquence des données").set_value(frequency).run(timeout=30)
        if frequency == "weekly":
            period = next(widget for widget in app.main.select_slider if widget.label == "Période d’analyse")
            first = datetime.strptime(period.options[0], "%d/%m/%Y").date().isoformat()
            period.set_value((first, period.value[1]))
            next(widget for widget in app.main.selectbox if widget.label == "Nombre de rapports de la fenêtre glissante").set_value("6")
        next(widget for widget in app.main.radio if widget.label == "Méthode de corrélation").set_value(method)
        app.run(timeout=30)
        assert not app.exception
        charts = [json.loads(chart.proto.spec) for chart in app.main.get("plotly_chart")]
        assert [chart["data"][0]["type"] for chart in charts] == ["heatmap", "scatter", "scatter"]
        assert all(chart["data"][0]["y"] for chart in charts)
        assert charts[2]["layout"]["yaxis"]["title"]["text"] == "Corrélation glissante"
        assert charts[2]["layout"]["xaxis"]["title"]["text"] == "Date du rapport"
        matrix = app.main.dataframe[0].value
        assert matrix["Valeur"].notna().any()
        assert set(matrix["Méthode"]) == {method}
        assert app.main.get("download_button")

