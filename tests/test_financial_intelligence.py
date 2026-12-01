from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from src.copilot_agent import respond
from src.copilot_tools import FinancialTools, ToolError, load_monthly
from src.data_loader import ASSETS, FLOWS, AMOUNT, REDS, SUBS, load_workbook
from src.financial_report import ReportConfig, generate_report
from src.report_exports import report_pdf
from src.validation import CATEGORY, DATE


@pytest.fixture(scope="module")
def tools():
    return FinancialTools(load_workbook(), load_monthly())


def test_report_share_and_flows_match_workbook(tools):
    week = "2026-11-09"
    record = tools.execute("calculate_market_share", {
        "frequency": "weekly", "categories": ["Actions"], "date": week,
    }).rows[0]
    source = tools.tables[ASSETS].loc[lambda data: data[DATE].eq(week)].set_index(CATEGORY)
    assert record["value"] == pytest.approx(100 * source.at["Actions", AMOUNT] / source.at["TOTAL", AMOUNT])
    assert len(record["sources"]) == 2
    with pytest.raises(ToolError, match="market_share_requires_weekly"):
        tools.execute("calculate_market_share", {"frequency": "monthly", "categories": ["Actions"]})
    source = tools.tables[FLOWS].loc[lambda data: data[DATE].eq(week)].set_index(CATEGORY)
    flow = tools.execute("analyze_capital_flows", {"frequency": "weekly", "categories": ["Actions"],
                                                  "end_date": week}).rows[0]
    assert flow["value"] == source.at["Actions", SUBS] - source.at["Actions", REDS]
    assert flow["cumulative_flow"] is None and flow["interval"] == "unspecified"
    assert flow["sources"][0]["redemption_row"]


def test_historical_bounds_and_concentration(tools):
    request = {"frequency": "monthly", "indicator": "actif", "categories": ["Actions"],
               "start_date": "2025-08-01", "end_date": "2026-08-01"}
    result = tools.execute("analyze_historical_trend", request)
    assert result.rows[0]["indexed"] == 100
    assert result.rows[0]["yoy_growth_pct"] is None
    assert result.rows[-1]["yoy_growth_pct"] == pytest.approx(
        100 * (result.rows[-1]["value"] / result.rows[0]["value"] - 1)
    )
    assert result.tables["Extrema"][0]["value"] == min(row["value"] for row in result.rows)
    composition = tools.execute("analyze_portfolio_concentration", {
        "frequency": "monthly", "category": "Actions", "date": "2026-08-01",
    })
    shares = [row["value"] for row in composition.tables["Composition"]]
    assert sum(shares) == pytest.approx(100, abs=.01)
    assert composition.rows[0]["value"] == pytest.approx(sum((value / 100) ** 2 for value in shares))


def test_correlations_use_aligned_intervals_and_trailing_windows(tools):
    query = {"frequency": "monthly", "indicator": "actif", "categories": ["Actions", "Obligations"],
             "start_date": "2024-01-01", "end_date": "2026-08-01", "rolling_window": "6"}
    pearson = tools.execute("calculate_correlations", query)
    spearman = tools.execute("calculate_correlations", query | {"method": "spearman"})
    coeff = pearson.rows[1]
    pairs = pd.DataFrame(pearson.tables["Paired changes"])
    assert coeff["sample_count"] == len(pairs)
    assert coeff["value"] == pytest.approx(pairs.left_change_pct.corr(pairs.right_change_pct))
    assert spearman.rows[1]["value"] == pytest.approx(pairs.left_change_pct.rank().corr(pairs.right_change_pct.rank()))
    first = pearson.tables["Rolling correlation"][0]
    assert first["date"] == pairs.iloc[5].date and first["start_date"] == pairs.iloc[0].start_date
    trimmed = tools.execute("calculate_correlations", query | {"end_date": first["date"]})
    assert trimmed.tables["Rolling correlation"] == [first]
    sparse = tools.execute("calculate_correlations", query | {"end_date": "2024-03-01"})
    assert all(row["value"] is None for row in sparse.rows)
    with pytest.raises(ToolError, match="distinct_subgroups"):
        tools.execute("calculate_correlations", query | {"categories": ["Actions", "Autres que monétaires"]})


def test_missing_month_cannot_form_a_correlation_interval(tools):
    data = tools.monthly
    drop = data.category.eq("Actions") & data.indicator.eq("actif") & data.date.eq("2025-04-01")
    result = FinancialTools(tools.tables, data.loc[~drop]).execute("calculate_correlations", {
        "frequency": "monthly", "indicator": "actif", "categories": ["Actions", "Obligations"],
        "start_date": "2025-01-01", "end_date": "2025-12-01", "rolling_window": "6",
    })
    pairs = result.tables["Paired changes"]
    assert all(row["date"] not in ("2025-04-01", "2025-05-01") for row in pairs)
    assert len(pairs) == 9
    assert all(row["start_date"] >= "2025-05-01" for row in result.tables["Rolling correlation"])


def test_report_and_agent_share_validated_analytics(tools):
    config = ReportConfig("weekly", "2026-10-02", "2026-11-09", ("Actions",), "en",
                          ("trends", "flows"), trend_indicator="fund_count")
    report = generate_report(config, tools.tables, tools.monthly)
    assert any(entry["role"] == "flows" for entry in report.evidence.values())
    assert any(entry["role"] == "series" and entry["section"] == "trends"
               and entry["rows"][-1]["indicator"] == "fund_count" for entry in report.evidence.values())
    assert report_pdf(report).startswith(b"%PDF")
    response, mode = respond("Weekly market share of Actions", tools.tables, tools.monthly)
    assert mode == "Deterministic" and response.steps[0]["tool"] == "calculate_market_share"
    result = tools.execute("generate_financial_report", {
        "frequency": "weekly", "categories": ["Actions"], "start_date": "2026-10-02",
        "end_date": "2026-11-09", "sections": ["flows", "trends"],
    })
    assert result.sources and result.rows and result.tables["Coverage"]


def test_market_and_risk_workflows_render():
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run(timeout=30)
    tab = next(tab for tab in app.tabs if tab.label == "Market Intelligence")
    next(widget for widget in tab.radio if widget.label == "Financial analysis").set_value("Correlations").run(timeout=30)
    assert not app.exception
    tab = next(tab for tab in app.tabs if tab.label == "Market Intelligence")
    assert tab.get("plotly_chart")
    risk = next(tab for tab in app.tabs if tab.label == "Risk Command Center")
    next(button for button in risk.button if button.label == "Open risk monitoring").click().run(timeout=30)
    risk = next(tab for tab in app.tabs if tab.label == "Risk Command Center")
    next(button for button in risk.button if button.label == "Review risk signals").click().run(timeout=30)
    assert not app.exception
    risk = next(tab for tab in app.tabs if tab.label == "Risk Command Center")
    assert risk.get("plotly_chart")
