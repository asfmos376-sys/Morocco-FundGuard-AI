from dataclasses import replace
from datetime import date

import pandas as pd
import pytest
from navigation_testing import open_view

from src.connected_intelligence import category_contributions, market_summary, movement_claim, supported_claims
from src.connected_view import JOURNEYS, Journey
from src.data_loader import AMOUNT, ASSETS, FLOWS, PROVENANCE, REDS, SUBS, load_workbook
from src.dataset_status import weekly_freshness
from src.detection_coverage import coverage, monthly_audit, weekly_audit
from src.risk_radar import score_radar
from src.scenario import apply_category_shocks, latest_baseline, simulate_flows
from src.smartflow import CALCULATED
from src.validation import CATEGORY, DATE
from src.workspace_navigation import PAGE_SECTION


@pytest.fixture(scope="module")
def tables():
    return load_workbook()


def test_market_summary_uses_published_total_and_same_date_flows(tables):
    market, movements, values, _, source = market_summary(tables)
    assets = tables[ASSETS]
    total = assets.loc[assets[CATEGORY].eq("TOTAL")].sort_values(DATE).iloc[-1]
    flows = tables[FLOWS].loc[tables[FLOWS][CATEGORY].eq("TOTAL") & tables[FLOWS][DATE].eq(total[DATE])].iloc[0]
    assert market.current == total[AMOUNT]
    assert market.date == total[DATE]
    assert values == (flows[SUBS], flows[REDS], flows[SUBS] - flows[REDS])
    assert source == (flows[PROVENANCE[2]], flows[PROVENANCE[3]])
    assert all(abs(a.absolute) >= abs(b.absolute) for a, b in zip(movements, movements[1:]))
    assert market_summary(tables)[0] == market


def test_contributions_reconcile_and_preserve_negative_offsets(tables):
    market, *_ = market_summary(tables)
    assets = tables[ASSETS]
    result = category_contributions(assets, market)
    assert sum(delta for _, delta, _ in result) == pytest.approx(market.absolute, abs=.1)
    assert sum(share for _, _, share in result) == pytest.approx(100)
    assert any(delta < 0 and share < 0 for _, delta, share in result)
    missing_category = assets[DATE].eq(market.previous_date) & assets[CATEGORY].eq(result[0][0])
    assert category_contributions(assets.loc[~missing_category], market) is None
    stable = assets.copy()
    latest = stable.loc[stable[DATE].eq(market.date)].set_index(CATEGORY)
    prior = stable[DATE].eq(market.previous_date)
    stable.loc[prior, AMOUNT] = stable.loc[prior, CATEGORY].map(latest[AMOUNT])
    assert all(share is None for _, _, share in category_contributions(stable, market))


def test_freshness_keeps_active_pending_and_known_dates_separate(tables, tmp_path, monkeypatch):
    (tmp_path / "manifest.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr("src.dataset_status._staged_status", lambda *_: (
        ("2026-11-09", "duplicate"), ("2026-11-13", "new")))
    status = {"observation": "2026-11-09"}
    freshness = weekly_freshness(tables, status, status, staging=tmp_path, today=date(2026, 12, 8))
    assert freshness == {"official": "2026-11-13", "age": 29, "pending": ("2026-11-13",), "staging": "verified"}


def test_comparison_missing_zero_and_nonweekly(tables):
    market, *_ = market_summary(tables)
    assets = tables[ASSETS].copy()
    prior = assets[CATEGORY].eq("TOTAL") & assets[DATE].eq(market.previous_date)
    assets.loc[prior, AMOUNT] = 0
    zero, *_ = market_summary(tables | {ASSETS: assets})
    assert zero.previous == 0 and zero.relative is None and zero.absolute == zero.current
    assert "hausse" in movement_claim(zero, str, str).text
    assert "baisse" in movement_claim(replace(zero, absolute=-100), str, str).text
    missing, *_ = market_summary(tables | {ASSETS: assets.loc[~prior]})
    assert missing.previous is missing.relative is missing.absolute is None
    assert "indisponible" in movement_claim(missing, str, str).text


@pytest.mark.parametrize("unsafe", [
    "Une fraude est confirmée.", "La baisse a provoqué des rachats.", "Le marché va augmenter de 5 %.",
    "Le scénario garantit une hausse.", "Aucun flux (0 MDH).", "Toutes les catégories sont en crise.",
    "10 MDH", "2 %", "2026-12-07",
])
def test_only_exact_evidence_backed_claims_are_accepted(unsafe):
    verified = {"evidence_ids": ["observation"], "kind": "observed", "text": "10 % au 2026-06-05"}
    assert supported_claims([verified], [verified], limit=4)
    assert not supported_claims([verified | {"text": unsafe}], [verified], limit=4)
    assert not supported_claims([verified | {"kind": "forecast"}], [verified], limit=4)


def test_weekly_coverage_reconciles(tables):
    scored = score_radar(tables[ASSETS], CALCULATED, 3.5)
    audit = weekly_audit(scored, "reference", 3.5)
    metrics = coverage(audit)
    assert metrics["Périmètre"] == len(scored)
    assert metrics["Analysées"] + metrics["Détection indisponible"] == len(scored)
    assert metrics["Signaux retenus"] + metrics["Analysées sans signal"] == metrics["Analysées"]
    assert metrics["Couverture d’analyse"] == audit.analyse.mean()
    assert coverage(audit.iloc[:0])["Taux de signalement"] is None
    assert weekly_audit(scored, "reference", 3.5).to_csv(index=False) == audit.to_csv(index=False)


def test_monthly_coverage_deduplicates_detector_events():
    dates = pd.to_datetime(["2025-01-01", "2025-02-01", "2025-03-01"])
    scores = pd.DataFrame({"statistical": [True, False, None], "isolation": [True, None, None],
                           "amount": [2., 3., None], "max_robust_z": [4., 0., None],
                           "isolation_tail": [.02, None, None], "training_end": [dates[0], dates[0], pd.NaT]}, index=dates)
    evidence = pd.DataFrame({"date": dates, "robust_status": ["evaluated", "evaluated", "missing_feature"]})
    sources = pd.DataFrame({"date": dates, "source_file": "source.xlsx", "source_sheet": "Bilan", "source_cell": "B2"})
    audit = monthly_audit(scores, evidence, sources, "Actions", "Actif", "medium", "archive")
    result = coverage(audit)
    assert len(audit) == 6 and audit.signal.sum() == 2
    assert result["Signaux retenus"] == 1 and result["Analysées"] == 2 and result["Périmètre"] == 3


def test_scenario_reconciles_current_and_replacement_without_mutation(tables):
    assets = tables[ASSETS]
    original = assets.copy(deep=True)
    baseline, _ = latest_baseline(assets)
    prior, _ = latest_baseline(assets.loc[assets[DATE].lt(baseline.report_date)])
    first, second = list(dict(baseline.categories))[:2]
    shocks = {first: -10, second: 5}
    results = apply_category_shocks(baseline, shocks)
    total = baseline.market_total + sum(results[name].change for name in shocks)
    assert results[first].market_after == pytest.approx(total)
    assert results[second].share_after == pytest.approx(results[second].category_after / total)
    replaced = apply_category_shocks(baseline, shocks, prior=prior)
    assert replaced[first].category_after == pytest.approx(dict(prior.categories)[first] * .9)
    for bad in (float("nan"), -101, True):
        with pytest.raises(ValueError):
            apply_category_shocks(baseline, {first: bad})
    with pytest.raises(ValueError):
        apply_category_shocks(baseline, {"TOTAL": 5})
    assert simulate_flows(100, 40, -10, 50) == (90, 60, 30)
    pd.testing.assert_frame_equal(original, assets)


def test_journey_scope_and_routes():
    assert all(set(steps) <= PAGE_SECTION.keys() for steps in JOURNEYS.values())
    journey = Journey("decline", "release", "Actions", "2026-01-02", "2026-01-09")
    assert journey.frequency == "weekly"
    with pytest.raises(ValueError):
        replace(journey, frequency="monthly")


def test_real_signal_travels_to_investigation_and_quality():
    app = open_view("Executive Dashboard", "Français")
    next(button for button in app.button if button.label == "Examiner Monétaire").click().run(timeout=30)
    assert not app.exception
    assert app.session_state["rassid-journey"].category == "Monétaire"
    next(button for button in app.button if button.label == "Vérifier les sources et la couverture").click().run(timeout=30)
    assert not app.exception
    assert app.session_state["rassid-journey"].end == "2026-10-09"
    assert app.session_state["rassid-journey-completed"] == ("Executive Dashboard", "AI Investigation Center")
