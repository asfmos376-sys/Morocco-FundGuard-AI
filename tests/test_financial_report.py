import csv
from io import StringIO
import json
from pathlib import Path
import re

import pytest
from navigation_testing import open_view

from src.copilot_gemini import GeminiConfig
from src.copilot_tools import load_monthly
from src.data_loader import ASSETS, AMOUNT, load_workbook
from src.financial_report import ReportConfig, generate_report
from src.report_exports import chart_series, evidence_json, financial_csv, report_pdf
from src.stress_scenarios import scenario_payload, validate_scenario
from src.validation import CATEGORY, DATE


@pytest.fixture(scope="module")
def repository():
    return load_workbook(), load_monthly()


def weekly(**changes):
    options = dict(frequency="weekly", start_date="2026-10-02", end_date="2026-11-09",
                   categories=("Actions", "Monétaire"), language="en",
                   sections=("market", "trends", "comparison", "exposure", "anomalies"))
    return ReportConfig(**(options | changes))


def test_weekly_sources_numeric_consistency_and_exports(repository):
    report = generate_report(weekly(), *repository)
    data = json.loads(evidence_json(report))
    csv_data = list(csv.DictReader(StringIO(financial_csv(report).decode("utf-8-sig"))))
    csv_rows = {row["row_id"]: row for row in csv_data}
    assert len(csv_rows) == sum(len(evidence["rows"]) for evidence in data["evidence"].values())
    assert "OPCVM_2026_Consolide (1).xlsx" in data["source_index"]
    assert all(claim["evidence_ids"][0] in data["evidence"] for claim in data["claims"])
    _, name, _, rows = chart_series(report, "market")[0]
    baseline = repository[0][ASSETS]
    latest = baseline.loc[baseline[CATEGORY].eq(name) & baseline[DATE].eq("2026-11-09"), AMOUNT].item()
    assert rows[-1]["value"] == latest == float(csv_rows[rows[-1]["row_id"]]["value"])
    assert rows[-1]["sources"][0]["source_row"]
    assert not any(entry["kind"] == "signal" for entry in data["evidence"].values())
    assert any("monthly balance sheets" in note["text"] for note in data["limitations"])
    assert data["model"]["narrative"] == "deterministic"
    pdf = report_pdf(report)
    assert pdf.startswith(b"%PDF-") and pdf.rstrip().endswith(b"%%EOF")
    assert len(re.findall(rb"/Type /Page\b", pdf)) >= 3
    assert b"Executive summary" in pdf and b"Source references" in pdf
    assert b"stat_opcvm_hebdo_ammc_09-11-2026.xlsx" in pdf


def test_monthly_anomaly_and_confirmed_stress_with_full_evidence(repository):
    case = validate_scenario(scenario_payload("Actions", "2026-08-01", "valuation", {"equity": -15}), *repository)
    report = generate_report(ReportConfig(
        "monthly", "2023-10-01", "2026-08-01", ("Actions",), "fr",
        ("trends", "anomalies", "exposure", "stress"), (case,),
    ), *repository)
    data = json.loads(evidence_json(report))
    stress = next(entry["rows"][0] for entry in data["evidence"].values() if entry["kind"] == "hypothetical")
    assert stress["after"] == pytest.approx(stress["before"] * .85)
    assert stress["portfolio_after"] == pytest.approx(stress["portfolio_before"] + stress["gross_portfolio_impact"])
    assert stress["cash_outflow"] is None and stress["unit"] == "MDH"
    assert all(row["source_cell"] for row in stress["sources"])
    assert any(entry["role"] == "features" for entry in data["evidence"].values())
    assert {source["source_vintage"] for entry in data["evidence"].values() if entry["kind"] == "signal"
            for row in entry["rows"] for source in row.get("sources", [])} >= {"2023-09", "2026-08"}
    assert data["model"]["anomaly"]["seed"] == 42
    assert b"Rapport financier" in report_pdf(report)


def test_missing_rows_and_overlap_are_not_imputed_or_compared(repository):
    report = generate_report(weekly(start_date="2026-10-03", end_date="2026-10-04",
                                    categories=("TOTAL", "Actions"), sections=("comparison", "trends")), *repository)
    raw = json.loads(evidence_json(report))
    assert not report.claims
    assert all(row["first_report"] is None and row["usable_observations"] == 0 for row in report.coverage)
    assert all(row["value"] is None for entry in raw["evidence"].values() for row in entry["rows"])
    csv_rows = list(csv.DictReader(StringIO(financial_csv(report).decode("utf-8-sig"))))
    assert all(row["value"] == "" for row in csv_rows)
    assert any("non-overlapping" in entry["text"] for entry in report.limitations)
    assert report_pdf(report).startswith(b"%PDF-")


def test_gemini_accepts_only_verbatim_linked_claims_and_falls_back(repository):
    config = GeminiConfig("dummy", free_tier_confirmed=True)

    def valid(_, payload, *_args, **_kwargs):
        return {"claims": [json.loads(payload)[0]]}

    def invented(_, payload, *_args, **_kwargs):
        claim = json.loads(payload)[0]
        return {"claims": [claim | {"text": claim["text"] + " The gain was 999% due to fraud."}]}

    def wrong_evidence(_, payload, *_args, **_kwargs):
        claim = json.loads(payload)[0]
        return {"claims": [claim | {"evidence_ids": ["E9999"]}]}

    report = generate_report(weekly(), *repository, config, valid)
    assert report.model["narrative"] == "gemini_validated" and len(report.claims) == 1
    local = generate_report(weekly(), *repository)
    for callback in (invented, wrong_evidence, lambda *_args, **_kwargs: None):
        fallback = generate_report(weekly(), *repository, config, callback)
        assert fallback.model["narrative"] == "deterministic_fallback"
        assert fallback.claims == local.claims
        assert financial_csv(fallback) == financial_csv(local)
    report.claims[0]["text"] = "A fabricated conclusion."
    with pytest.raises(ValueError, match="Unverified"):
        report_pdf(report)


def test_invalid_config_and_off_scope_stress(repository):
    with pytest.raises(ValueError, match="published categories"):
        generate_report(weekly(categories=("Unknown",)), *repository)
    case = validate_scenario(scenario_payload("Actions", "2026-11-09", "redemption", {"net_assets": 10}), *repository)
    with pytest.raises(ValueError, match="outside"):
        generate_report(weekly(categories=("Monétaire",), sections=("stress",), stress=(case,)), *repository)


@pytest.mark.parametrize(("language", "generate", "report_language"), [
    ("English", "Generate report", "en"), ("Français", "Générer le rapport", "fr"),
])
def test_streamlit_preview_and_downloads_without_gemini(monkeypatch, language, generate, report_language):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    app = open_view("Financial Reports", language=language)
    assert not app.exception
    next(button for button in app.button if button.label == generate).click().run(timeout=30)
    assert not app.exception
    tab = app.main
    assert tab.get("plotly_chart") and len(tab.get("download_button")) == 3
    report, (pdf, csv_bytes, json_bytes) = app.session_state["financial_report"]
    assert report.model["narrative"] == "deterministic"
    assert report.config.language == report_language
    assert tab.dataframe[0].value.shape[0] > 0
    assert pdf and csv_bytes and json_bytes
