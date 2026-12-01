from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from navigation_testing import open_view

from src.copilot_agent import respond
from src.copilot_tools import FinancialTools, ToolError, load_monthly
from src.data_loader import load_workbook
from src.historical_anomalies import (
    analyze, classifications, engineer_features, model_summary, score_features,
    synthetic_evaluation, window_sources,
)


def test_calendar_lags_zero_denominators_and_composition():
    dates = pd.date_range("2019-01", periods=16, freq="MS")
    amounts = pd.Series(np.arange(1., 17), index=dates)
    amounts.loc[dates[0]] = 0
    amounts = amounts.drop(dates[5])
    totals = pd.Series(20., index=dates)
    totals.loc[dates[2]] = 0
    features = engineer_features(amounts, totals)
    assert pd.isna(features.at[dates[1], "mom_growth"])
    assert pd.isna(features.at[dates[6], "mom_growth"])
    assert pd.isna(features.at[dates[12], "yoy_growth"])
    assert features.at[dates[13], "yoy_growth"] == pytest.approx(600)
    assert pd.isna(features.at[dates[2], "asset_share"])
    assert features.at[dates[4], "exposure_change"] == pytest.approx(5)
    assert (features.iloc[:9].median_deviation.isna()).all()
    assert "asset_share" not in engineer_features(amounts)


def test_prior_edition_and_future_observations_cannot_change_existing_scores():
    dates = pd.date_range("2014-01", periods=90, freq="MS")
    series = pd.Series(100 + np.arange(90) ** 1.3 + np.sin(np.arange(90)), index=dates)
    current = engineer_features(series)
    archive = current.iloc[:65].copy()
    target = dates[65]
    edition = str(dates[64].to_period("M"))
    prefix, evidence = score_features(current.loc[:target], archive, edition)
    changed = series.copy()
    changed.loc[dates[66:]] *= 99
    extended = engineer_features(changed)
    shifted_archive = archive.copy()
    shifted_archive.loc[target] = 9999
    full, _ = score_features(extended, shifted_archive, edition)
    pd.testing.assert_frame_equal(prefix, full.loc[:target], check_freq=False)
    assert prefix.loc[:dates[64], "training_end"].isna().all()
    assert prefix.at[target, "training_end"] == dates[64]
    assert evidence.loc[evidence.date.eq(target), "sample_count"].min() >= 24


def test_zero_mad_and_missing_data_are_explicit():
    dates = pd.date_range("2020-01", periods=26, freq="MS")
    features = pd.DataFrame({"mom_growth": 0., "yoy_growth": np.nan}, index=dates)
    current = features.iloc[[-1]].copy()
    current["mom_growth"] = 8.
    scores, evidence = score_features(current, features.iloc[:-1], str(dates[-2].to_period("M")))
    assert set(evidence.robust_status) == {"zero_mad", "missing_feature"}
    assert classifications(scores, "medium").classification.iloc[0] == "unscored"


def test_repository_archive_and_source_traceability():
    analysis = analyze("Actions", "actif/actions")
    assert analysis is analyze("Actions", "actif/actions")
    assert analysis.archive_vintage == "2023-09"
    assert analysis.scores.loc[:"2023-09", "training_end"].isna().all()
    assert analysis.scores.loc["2023-10":, "training_end"].max() == pd.Timestamp("2023-09-01")
    scores = classifications(analysis.scores, "medium")
    assert model_summary(scores)["jointly_scored"] == 35
    assert set(scores.classification) >= {"agreement", "statistical_only", "isolation_only", "unscored"}
    sources = window_sources(analysis, "2026-08-01", "2026-08-01")
    assert set(sources.source_vintage) == {"2023-09", "2026-08"}
    assert all(sources.source_cell)
    assert sources.loc[sources.role.str.startswith("training"), "date"].max() == pd.Timestamp("2023-09-01")
    assert sources.loc[sources.role.eq("evaluated asset denominator"), "date"].max() == pd.Timestamp("2026-08-01")


def test_synthetic_shocks_and_sensitivity():
    table = synthetic_evaluation()
    assert set(table.scenario) == {"clean", "+10% stock shock", "+35% stock shock"}
    assert table.seed_stability.between(0, 1).all()
    medium = table.loc[table.sensitivity.eq("medium")].set_index("scenario")
    assert medium.at["+35% stock shock", "both_signals"] > medium.at["clean", "both_signals"]
    for _, cohort in table.groupby("scenario"):
        assert (cohort.both_signals + cohort.statistical_only + cohort.isolation_only).is_monotonic_increasing


def test_copilot_tools_validate_and_ground_actual_results():
    tables, monthly = load_workbook(), load_monthly()
    tools = FinancialTools(tables, monthly)
    args = {"indicator": "actif/actions", "category": "Actions"}
    range_args = args | {"start_date": "2026-05-01", "end_date": "2026-08-01"}
    result = tools.execute("detect_historical_anomalies", range_args)
    assert len(result.rows) == 4 and result.sources
    evidence = tools.execute("get_anomaly_evidence", args | {"date": "2026-08-01"})
    assert {row["feature"] for row in evidence.rows} >= {"asset_share", "exposure_change"}
    assert tools.execute("compare_detection_models", range_args).rows[0]["jointly_scored"] == 4
    for name, extra in (
        ("get_anomaly_evidence", {"date": "2026-08-09"}),
        ("detect_historical_anomalies", {"frequency": "weekly"}),
        ("compare_detection_models", {"sensitivity": "anything"}),
        ("compare_detection_models", {"indicator": "../examples"}),
    ):
        with pytest.raises(ToolError):
            tools.execute(name, args | extra)
    response, _ = respond("Explain the historical anomaly evidence for Actions actif/actions in 2026-08.",
                          tables, monthly)
    assert response.steps[0]["tool"] == "get_anomaly_evidence"
    assert response.results["r1"].sources


@pytest.mark.parametrize(("language", "submit", "evaluation"), [
    ("English", "Analyze monthly history", "Synthetic stability and sensitivity evaluation"),
    ("Français", "Analyser l’historique mensuel", "Évaluation de stabilité et de sensibilité sur données simulées"),
])
def test_dashboard_renders_after_submission(language, submit, evaluation):
    app = open_view("Historical Anomalies", language=language)
    tab = app.main
    next(button for button in tab.button if button.label == submit).click().run(timeout=30)
    assert not app.exception
    tab = app.main
    assert len(tab.get("plotly_chart")) == 3
    assert any(item.label == evaluation for item in tab.expander)
