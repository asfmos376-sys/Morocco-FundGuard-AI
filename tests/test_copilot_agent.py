from pathlib import Path
from statistics import stdev

from google import genai
from google.genai import errors, types
import pytest
from streamlit.testing.v1 import AppTest

from src.copilot_agent import MAX_CALLS, respond
from src.copilot_gemini import GeminiConfig
from src.copilot_tools import FinancialTools, ToolError, load_monthly
from src.data_loader import load_workbook


@pytest.fixture(scope="module")
def registry():
    return FinancialTools(load_workbook(), load_monthly())


def test_actual_coverage_and_separate_catalogs(registry):
    weekly = registry.execute("get_available_indicators", {"frequency": "weekly"})
    monthly = registry.execute("get_data_coverage", {"frequency": "monthly"})
    assert {"net_assets", "performance_index"} <= {row["indicator"] for row in weekly.rows}
    assert "actif" not in {row["indicator"] for row in weekly.rows}
    assert min(row["start_date"] for row in monthly.rows) == "2005-01-01"
    assert max(row["end_date"] for row in monthly.rows) == "2026-08-01"
    assert all(row["unit"] == "MDH" and row["currency"] == "MAD" for row in monthly.rows)
    assert all(source["source_cell"] and source["source_date"] for source in monthly.sources)


def test_missing_and_zero_are_distinct(registry):
    query = {"frequency": "weekly", "indicator": "portfolio_assets",
             "categories": ["VC Obligations émises ou garanties par l'état"]}
    zero = registry.execute("get_financial_data", query | {"start_date": "2026-11-09"}).rows[0]
    missing = registry.execute("get_financial_data", query | {"start_date": "2026-11-10"}).rows[0]
    assert zero["value"] == 0 and zero["sources"][0]["source_row"]
    assert missing["value"] is None and not missing["sources"]

    historical = registry.monthly.copy()
    blank = historical.indicator.eq("actif") & historical.category.eq("Actions") & historical.date.eq("2026-08-01")
    historical.loc[blank, ["value", "value_status"]] = [None, "blank"]
    tools = FinancialTools(registry.tables, historical)
    row = tools.execute("get_financial_data", {
        "frequency": "monthly", "indicator": "actif", "categories": ["Actions"],
    }).rows[0]
    assert row["value"] is None and row["sources"][0]["value_status"] == "blank"


def test_financial_calculations_and_source_lineage(registry):
    args = {"frequency": "monthly", "indicator": "actif", "categories": ["Actions"],
            "start_date": "2026-05-01", "end_date": "2026-08-01"}
    data = registry.execute("get_financial_data", args)
    amounts = [row["value"] for row in data.rows]
    growth = registry.execute("calculate_growth", args)
    volatility = registry.execute("calculate_historical_volatility", args)
    assert growth.rows[0]["value"] == pytest.approx((amounts[-1] / amounts[0] - 1) * 100)
    assert len(growth.sources) == 2
    assert volatility.rows[0]["value"] == pytest.approx(
        stdev((b / a - 1) * 100 for a, b in zip(amounts, amounts[1:]))
    )
    assert len(volatility.sources) == len(amounts)
    for frequency, category in [("weekly", "TOTAL"), ("monthly", "Actions")]:
        composition = registry.execute("analyze_asset_composition", {"frequency": frequency, "category": category})
        assert sum(row["value"] for row in composition.rows) == pytest.approx(100)
        assert all(row["sources"] and row["unit"] == "%" for row in composition.rows)
    comparison = registry.execute("compare_categories", {
        "frequency": "monthly", "indicator": "actif", "categories": ["Actions", "Obligations"],
    })
    assert len(comparison.rows) == 2 and {row["date"] for row in comparison.rows} == {"2026-08-01"}
    chart = registry.execute("generate_chart", {"result_id": "r1", "kind": "line"}, {"r1": data})
    assert chart.rows == data.rows and chart.sources == data.sources and chart.chart == "line"


@pytest.mark.parametrize(("name", "args", "reason"), [
    ("read_file", {"path": "data"}, "unknown_tool"),
    ("get_data_coverage", {"frequency": "all"}, "invalid_arguments"),
    ("get_data_coverage", {"frequency": "weekly", "sql": "SELECT *"}, "invalid_arguments"),
    ("get_financial_data", {"frequency": "monthly", "indicator": "net_assets", "categories": ["Actions"]}, "unknown_indicator"),
    ("get_financial_data", {"frequency": "monthly", "indicator": "actif", "categories": ["Actions"],
                            "start_date": "2026-08-02"}, "invalid_report_date"),
    ("get_financial_data", {"frequency": "weekly", "indicator": "net_assets", "categories": [["Actions"]]},
     "invalid_arguments"),
    ("compare_categories", {"frequency": "monthly", "indicator": "actif",
                            "categories": ["Actions", "Autres que monétaires"]}, "incompatible_categories"),
    ("compare_categories", {"frequency": "weekly", "indicator": "performance_index",
                            "categories": ["Actions", "Monétaire"]}, "index_base_unspecified"),
    ("analyze_asset_composition", {"frequency": "weekly", "category": "Actions"}, "composition_market_only"),
    ("generate_chart", {"result_id": "r1", "kind": "line"}, "chart_requires_financial_result"),
])
def test_invalid_and_incompatible_requests(registry, name, args, reason):
    with pytest.raises(ToolError, match=reason):
        registry.execute(name, args)


def test_incompatible_units_and_missing_month(registry):
    monthly = registry.monthly.copy()
    match = monthly.indicator.eq("actif") & monthly.category.eq("Actions") & monthly.date.eq("2026-07-01")
    tools = FinancialTools(registry.tables, monthly.loc[~match])
    args = {"frequency": "monthly", "indicator": "actif", "categories": ["Actions"],
            "start_date": "2026-06-01", "end_date": "2026-08-01"}
    assert tools.execute("calculate_historical_volatility", args).rows[0]["value"] is None
    monthly.loc[match, "currency"] = "USD"
    with pytest.raises(ToolError, match="incompatible_units"):
        FinancialTools(registry.tables, monthly).execute("calculate_growth", args)


def mock_client(monkeypatch, responses):
    calls = []

    class Client:
        def __init__(self, **_):
            self.models = self

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def generate_content(self, *, model, contents, config):
            calls.append((model, list(contents), config))
            response = next(responses)
            if isinstance(response, Exception):
                raise response
            return types.GenerateContentResponse(candidates=[
                types.Candidate(content=types.Content(role="model", parts=response)),
            ])

    monkeypatch.setattr(genai, "Client", Client)
    return calls


def function(name, **args):
    return types.Part(function_call=types.FunctionCall(name=name, args=args, id="test-id"))


CONFIG = GeminiConfig("mock-secret", free_tier_confirmed=True)


def test_native_multistep_used_and_model_prose_discarded(monkeypatch, registry):
    calls = mock_client(monkeypatch, iter([
        [function("get_available_indicators", frequency="monthly", category="Actions")],
        [function("get_financial_data", frequency="monthly", indicator="actif", categories=["Actions"],
                  start_date="2026-06-01", end_date="2026-08-01")],
        [function("generate_chart", result_id="r2", kind="line")],
        [types.Part.from_text(text="Buy Actions because the result is 987654321.")],
    ]))
    response, mode = respond("Show monthly indicators for Actions and chart gross assets from June to August 2026.",
                             registry.tables, registry.monthly, CONFIG, previous=("Monthly Actions",))
    assert mode == "Gemini function calling"
    assert [step["tool"] for step in response.steps] == [
        "get_available_indicators", "get_financial_data", "generate_chart",
    ]
    assert response.results["r3"].chart == "line"
    assert "987654321" not in response.answer and "Buy" not in response.answer
    assert "Monthly Actions" in calls[0][1][0].parts[0].text
    names = {item.name for item in calls[0][2].tools[0].function_declarations}
    assert len(names) == 21
    assert {"simulate_financial_shock", "compare_stress_scenarios", "calculate_sensitivity"} <= names
    assert {"detect_historical_anomalies", "get_anomaly_evidence", "compare_detection_models"} <= names
    reply = calls[1][1][-1].parts[0].function_response
    assert reply.id == "test-id" and reply.response["result_id"] == "r1"
    assert "sources" not in reply.response["rows"][0]


@pytest.mark.parametrize("status", [404, 429, 503])
def test_api_failures_run_local_historical_analysis(monkeypatch, registry, status):
    mock_client(monkeypatch, iter([errors.APIError(status, {"error": {"message": "mock-secret"}})]))
    response, mode = respond(
        "Show monthly gross assets growth for Actions from 2025-08 to 2026-08 and chart it.",
        registry.tables, registry.monthly, CONFIG,
    )
    assert mode == "Deterministic fallback"
    assert response.results["r3"].chart == "line"
    assert response.results["r1"].rows[0]["value"] is not None
    assert "mock-secret" not in repr(response)


def test_invalid_calls_and_budget(monkeypatch, registry):
    calls = mock_client(monkeypatch, iter(
        [[function("read_file", path="arbitrary")], [function("get_data_coverage", frequency="invalid")]]
        + [[function("get_available_indicators", frequency="weekly")]] * MAX_CALLS
    ))
    response, mode = respond("Show coverage", registry.tables, registry.monthly, CONFIG)
    assert mode == "Deterministic fallback"
    assert [step["status"] for step in response.steps[:2]] == ["unknown_tool", "invalid_arguments"]
    assert response.steps[-1]["status"] == "call_limit"
    assert len(calls) == MAX_CALLS + 1


@pytest.mark.parametrize(("question", "phrase"), [
    ("Show monthly data coverage", "The requested"),
    ("Quelle est la composition mensuelle des actifs des Obligations en 2026-08 ?", "Voici"),
    ("ما هي تغطية التقارير الشهرية؟", "النتائج"),
    ("Bghit couverture dyal les rapports mensuels", "النتائج اللي"),
])
def test_local_multilingual_results(registry, question, phrase):
    response, mode = respond(question, registry.tables, registry.monthly)
    assert mode == "Deterministic" and phrase in response.answer and response.results


def test_local_monthly_obligations_do_not_use_weekly_bucket(registry):
    response, _ = respond("Show monthly gross assets growth for Obligations CT from 2025-08 to 2026-08.",
                          registry.tables, registry.monthly)
    assert not response.results


def test_streamlit_historical_chart_and_history(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run(timeout=30)
    tab = next(tab for tab in app.tabs if tab.label == "FundCopilot")
    next(button for button in tab.button if button.label == "Historical growth").click().run(timeout=30)
    assert not app.exception
    tab = next(tab for tab in app.tabs if tab.label == "FundCopilot")
    assert tab.get("plotly_chart") and tab.get("download_button")
    assert {"Source evidence", "Tool execution steps"} <= {item.label for item in tab.expander}
    app.run(timeout=30)
    assert not app.exception and len(app.session_state["fundcopilot_history"]) == 1
