from pathlib import Path

from google import genai
from google.genai import errors, types
import pandas as pd
import pytest
from navigation_testing import open_view

from src.copilot_agent import confirm_stress, respond
from src.copilot_gemini import GeminiConfig
from src.copilot_tools import FinancialTools, ToolError, load_monthly
from src.data_loader import AMOUNT, ASSETS, load_workbook
from src.stress_gemini import propose
from src.stress_scenarios import EXPOSURES, StressError, execute_request, prepare_request, scenario_payload
from src.validation import CATEGORY, DATE

SIMULATE = "simulate_financial_shock"
CONFIG = GeminiConfig("test-api-key", free_tier_confirmed=True)


@pytest.fixture(scope="module")
def repository():
    return load_workbook(), load_monthly()


def monthly_case(shocks, category="Actions", date="2026-08-01"):
    return scenario_payload(category, date, "valuation", shocks)


def execute(name, args, repo):
    return execute_request(prepare_request(name, args, *repo), *repo)


@pytest.mark.parametrize("shocks", [
    {"equity": -15}, {"bonds": -100}, {"bank_deposits": 25},
    {"equity": -15, "bonds": -5, "bank_deposits": 10},
])
def test_real_monthly_amounts_reconcile(shocks, repository):
    result, = execute(SIMULATE, monthly_case(shocks), repository)
    _, monthly = repository
    baseline = monthly.query('category == "Actions" and date == "2026-08-01"').set_index("indicator")
    assert result["portfolio_before"] == baseline.at["actif", "value"]
    assert result["unit"] == "MDH"
    changes = []
    for exposure in result["exposures"]:
        indicator = exposure["financial_indicator"]
        original = baseline.at[EXPOSURES[indicator], "value"]
        delta = original * shocks[indicator] / 100
        changes.append(delta)
        assert exposure["before"] == original
        assert exposure["change"] == pytest.approx(delta)
        assert exposure["after"] == pytest.approx(original + delta)
    assert result["portfolio_after"] == pytest.approx(result["portfolio_before"] + sum(changes))
    assert result["cash_outflow"] is None
    assert len(result["sources"]) == 7 and all(row["source_cell"] for row in result["sources"])


@pytest.mark.parametrize("percent", [0, 12.5, 100])
def test_redemption_is_cash_demand_only(percent, repository):
    case = scenario_payload("Actions", "2026-11-09", "redemption", {"net_assets": percent})
    result, = execute(SIMULATE, case, repository)
    assets = repository[0][ASSETS]
    net = assets.loc[assets[DATE].eq(pd.Timestamp("2026-11-09")) & assets[CATEGORY].eq("Actions"), AMOUNT].item()
    assert result["portfolio_before"] == net
    assert result["cash_outflow"] == pytest.approx(net * percent / 100)
    assert result["portfolio_after"] == pytest.approx(net * (1 - percent / 100), abs=1e-6)
    assert result["valuation_change"] is None
    assert result["sources"][0]["source_row"]


@pytest.mark.parametrize("change", [
    {"category": ["Actions", "Obligations"]}, {"category": "TOTAL"}, {"baseline_date": "2026-08-02"},
    {"baseline_date": "2026-02-30"}, {"financial_indicator": "net_assets"},
    {"assumptions": ["invent duration"]}, {"shock_type": "interest_rate"},
    {"shocks": [{"financial_indicator": "equity", "shock_percentage": -101}]},
    {"shocks": [{"financial_indicator": "equity", "shock_percentage": float("nan")}]},
    {"shocks": [{"financial_indicator": "equity", "shock_percentage": True}]},
    {"shocks": [{"financial_indicator": "equity", "shock_percentage": "-10"}]},
    {"shocks": [{"financial_indicator": "actif", "shock_percentage": -10}]},
    {"shocks": [{"financial_indicator": "equity", "shock_percentage": -10}] * 2},
])
def test_rejects_unvalidated_inputs(change, repository):
    with pytest.raises(StressError):
        prepare_request(SIMULATE, monthly_case({"equity": -10}) | change, *repository)


def test_incomplete_and_mixed_baselines(repository):
    tables, monthly = repository
    data = monthly.copy()
    report = data.category.eq("Actions") & data.date.eq("2026-08-01")
    total = report & data.indicator.eq("actif")
    equity = report & data.indicator.eq(EXPOSURES["equity"])
    case = monthly_case({"equity": -10})
    data.loc[total, "value"] += 10
    result, = execute(SIMULATE, case, (tables, data))
    assert result["portfolio_before"] is None and result["portfolio_after"] is None
    assert result["gross_portfolio_impact"] is None
    assert len(result["sources"]) == 1
    assert result["valuation_change"] < 0
    data.loc[equity, "value"] = 0
    zero, = execute(SIMULATE, case, (tables, data))
    assert zero["exposures"][0]["after"] == 0
    data.loc[equity, "value"] = None
    with pytest.raises(StressError, match="compatible amounts"):
        execute(SIMULATE, case, (tables, data))
    data.loc[equity, "value"] = 100
    data.loc[equity, "source_file"] = "other-edition.xlsx"
    with pytest.raises(StressError, match="compatible amounts"):
        execute(SIMULATE, monthly_case({"equity": -10, "bonds": -10}), (tables, data))


def test_comparison_and_sensitivity_reconcile(repository):
    base = monthly_case({"equity": -10, "bank_deposits": -5})
    low = monthly_case({"equity": -20, "bank_deposits": -5})
    compared = execute("compare_stress_scenarios", {"scenarios": [base, low]}, repository)
    curve = execute("calculate_sensitivity", {
        "scenario": base, "financial_indicator": "equity", "shock_percentages": [-20, -10, 0],
    }, repository)
    assert curve[0]["portfolio_after"] == compared[1]["portfolio_after"]
    assert curve[1]["portfolio_after"] == compared[0]["portfolio_after"]
    assert curve[0]["exposures"][0] == curve[-1]["exposures"][0]  # bank deposits stay fixed
    with pytest.raises(StressError, match="same category"):
        execute("compare_stress_scenarios", {"scenarios": [base, low | {"category": "Obligations"}]}, repository)
    with pytest.raises(StressError, match="distinct"):
        execute("calculate_sensitivity", {
            "scenario": base, "financial_indicator": "equity", "shock_percentages": [-20, -20],
        }, repository)


def mocked_gemini(monkeypatch, result):
    class Client:
        def __init__(self, **_):
            self.models = self

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def generate_content(self, **_):
            if isinstance(result, Exception):
                raise result
            part = types.Part(function_call=types.FunctionCall(name=SIMULATE, args=result))
            return types.GenerateContentResponse(candidates=[
                types.Candidate(content=types.Content(role="model", parts=[part])),
            ])

    monkeypatch.setattr(genai, "Client", Client)


def test_gemini_proposal_and_fundcopilot_confirmation(monkeypatch, repository):
    case = monthly_case({"equity": -15})
    mocked_gemini(monkeypatch, case)
    question = "Simulate a 15% equity value shock for Actions in August 2026."
    proposal = propose(question, *repository, CONFIG)
    assert proposal.scenarios[0].shocks == (("equity", -15),)
    response, mode = respond(question, *repository, CONFIG)
    assert mode == "Gemini function calling" and response.pending_stress == [proposal]
    assert not response.results and response.steps[-1]["status"] == "awaiting_confirmation"
    with pytest.raises(ToolError, match="confirmation_required"):
        FinancialTools(*repository).execute(SIMULATE, case)
    confirm_stress(response, *repository)
    assert not response.pending_stress and response.results["r1"].rows[0]["valuation_change"] < 0
    confirm_stress(response, *repository)
    assert list(response.results) == ["r1"]


def test_rate_shock_and_gemini_errors_fail_closed(monkeypatch, repository):
    mocked_gemini(monkeypatch, monthly_case({"bonds": -5}))
    with pytest.raises(StressError, match="Rate, yield"):
        propose("What if interest rates rise 5%?", *repository, CONFIG)
    with pytest.raises(StressError, match="exact shock percentages"):
        propose("Actions bond valuation falls 10%.", *repository, CONFIG)
    with pytest.raises(StressError, match="exact shock percentages"):
        propose("Actions bond valuation changes by +5%.", *repository, CONFIG)
    with pytest.raises(StressError, match="requested report month"):
        propose("Actions bond valuation falls 5% in 2026-07.", *repository, CONFIG)
    mocked_gemini(monkeypatch, errors.ClientError(429, {"error": {"message": "test-api-key"}}))
    with pytest.raises(StressError, match="manual scenario controls") as error:
        propose("Actions bond valuation falls 5%.", *repository, CONFIG)
    assert "test-api-key" not in str(error.value)


@pytest.mark.parametrize(("language", "review", "confirm"), [
    ("English", "Review manual scenario", "Confirm and run stress test"),
    ("Français", "Examiner le scénario manuel", "Confirmer et lancer le test de résistance"),
])
def test_streamlit_manual_proposal_requires_confirmation(monkeypatch, language, review, confirm):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    app = open_view("Stress tests", language=language)
    assert not app.exception
    next(button for button in app.button if button.label == review).click().run(timeout=30)
    assert not app.exception
    state = app.session_state["stress_studio"]
    assert state["pending"] is not None and state["last"] is None
    next(button for button in app.button if button.label == confirm).click().run(timeout=30)
    assert not app.exception
    state = app.session_state["stress_studio"]
    assert state["pending"] is None and state["last"][1][0]["portfolio_after"] is not None
    tab = app.main
    assert len(tab.get("plotly_chart")) == 1
