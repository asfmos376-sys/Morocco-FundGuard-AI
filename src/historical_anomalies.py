"""Monthly OPCVM anomaly detection using an archived training edition."""
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from src.copilot_tools import HISTORY, load_monthly

ARCHIVE = HISTORY.with_name("historical_revisions.csv")
WINDOW = 60
MIN_SAMPLES = 24
SENSITIVITY = {"low": (5.0, .025), "medium": (3.5, .05), "high": (2.5, .10)}
FEATURE_UNITS = {
    "mom_growth": "%", "yoy_growth": "%", "rolling_growth_volatility": "%",
    "median_deviation": "%", "asset_share": "%", "exposure_change": "pp",
}
LABELS = {
    "agreement": "Both methods flagged",
    "statistical_only": "Statistical signal only",
    "isolation_only": "Isolation Forest signal only",
    "statistical_unconfirmed": "Statistical signal · forest unavailable",
    "isolation_unconfirmed": "Isolation Forest signal · statistical method unavailable",
    "neither": "Neither method flagged",
    "partial_no_signal": "One method evaluated without a signal",
    "unscored": "Insufficient eligible history",
}


class AnomalyDataError(ValueError):
    """A requested series or its archive does not support analysis."""


@dataclass
class Analysis:
    scores: pd.DataFrame
    evidence: pd.DataFrame
    sources: pd.DataFrame
    category: str
    indicator: str
    archive_vintage: str
    evaluation_vintage: str


def repository_version():
    return (HISTORY.stat().st_mtime_ns, ARCHIVE.stat().st_mtime_ns)


@lru_cache(maxsize=1)
def _archive(_modified_at):
    columns = ["date", "frequency", "fund_category", "indicator_path", "parent_indicator",
               "value", "unit", "currency", "value_status", "source_file", "source_sheet",
               "source_cell", "source_date", "source_vintage"]
    data = pd.read_csv(ARCHIVE, usecols=columns, dtype=str, keep_default_na=False)
    return data.rename(columns={"fund_category": "category", "indicator_path": "indicator"})


def _select(data, category, indicator):
    rows = data.loc[data.frequency.eq("monthly") & data.category.eq(category)
                    & data.indicator.eq(indicator)].copy()
    if rows.empty or rows.duplicated("date").any():
        raise AnomalyDataError("missing_or_ambiguous_series")
    if set(zip(rows.unit, rows.currency)) != {("MDH", "MAD")}:
        raise AnomalyDataError("incompatible_series_units")
    rows["date"] = pd.to_datetime(rows.date, format="%Y-%m-%d")
    if not rows.date.dt.day.eq(1).all():
        raise AnomalyDataError("invalid_report_month")
    rows["value"] = pd.to_numeric(rows.value, errors="coerce")
    rows["value"] = rows.value.where(rows.value_status.isin(["numeric", "formula_cached"])
                                     & np.isfinite(rows.value))
    return rows.set_index("date").sort_index()


def _ratio(numerator, denominator):
    result = numerator.div(denominator.where(denominator.gt(0)))
    return result.where(np.isfinite(result))


def engineer_features(amount, total=None):
    """Reindex to calendar months so exact lags cannot bridge reporting gaps."""
    index = pd.date_range(amount.index.min(), amount.index.max(), freq="MS")
    amount = amount.reindex(index)
    mom = 100 * (_ratio(amount, amount.shift()) - 1)
    yoy = 100 * (_ratio(amount, amount.shift(12)) - 1)
    prior_median = amount.shift().rolling(12, min_periods=9).median()
    features = pd.DataFrame({
        "mom_growth": mom, "yoy_growth": yoy,
        "rolling_growth_volatility": mom.rolling(12, min_periods=9).std(ddof=1).where(mom.notna()),
        "median_deviation": 100 * (_ratio(amount, prior_median) - 1),
    })
    if total is not None:
        share = 100 * _ratio(amount, total.reindex(index))
        features["asset_share"] = share
        features["exposure_change"] = share.diff()
    return features.replace([np.inf, -np.inf], np.nan)


def _vintage_features(data, category, indicator):
    selected = _select(data, category, indicator)
    total = _select(data, category, "actif") if indicator.startswith("actif/") else None
    features = engineer_features(selected.value, None if total is None else total.value)
    return selected, total, features


def _forest(prior, seed):
    usable = prior.columns[(prior.count() >= MIN_SAMPLES) & (prior.nunique() > 1)].tolist()
    if not usable:
        return None
    fit = prior[usable].dropna(how="all")
    medians = fit.median()
    matrix = fit.fillna(medians).to_numpy(dtype=np.float64)
    model = IsolationForest(n_estimators=24, max_samples=min(48, len(matrix)),
                            random_state=seed, n_jobs=1)
    model.fit(matrix)
    return model, usable, medians, -model.score_samples(matrix)


def classifications(scores, sensitivity):
    z_threshold, tail = SENSITIVITY[sensitivity]
    result = scores.copy()
    result["statistical"] = result.max_robust_z.ge(z_threshold).where(result.max_robust_z.notna())
    result["isolation"] = result.isolation_tail.le(tail).where(result.isolation_tail.notna())
    stat = result.statistical.eq(True)
    forest = result.isolation.eq(True)
    available = result.statistical.notna() & result.isolation.notna()
    result["classification"] = np.select(
        [stat & forest, stat & available, forest & available, stat, forest,
         available, result.statistical.notna() | result.isolation.notna()],
        ["agreement", "statistical_only", "isolation_only", "statistical_unconfirmed",
         "isolation_unconfirmed", "neither", "partial_no_signal"], default="unscored",
    )
    return result


def score_features(current, archive, archive_vintage, seed=42):
    """Fit on report months strictly earlier than the target from an eligible edition."""
    scores, evidence = [], []
    models = {}
    for month, observed in current.iterrows():
        eligible = str(month.to_period("M")) > archive_vintage
        prior = archive.loc[archive.index < month].tail(WINDOW) if eligible else archive.iloc[:0]
        prior = prior.reindex(columns=current.columns)
        max_z, isolation_tail = None, None
        if not prior.empty:
            key = tuple(prior.index)
            if key not in models:
                models[key] = _forest(prior, seed)
            forest = models[key]
            if forest is not None:
                model, usable, medians, reference_scores = forest
                vector = observed[usable]
                if vector.notna().any():
                    raw = -model.score_samples(vector.fillna(medians).to_numpy().reshape(1, -1))[0]
                    isolation_tail = (1 + np.count_nonzero(reference_scores >= raw)) / (len(reference_scores) + 1)
        else:
            forest = None
        for name, value in observed.items():
            reference = prior[name].dropna()
            median = reference.median() if not reference.empty else np.nan
            mad = (reference - median).abs().median() if not reference.empty else np.nan
            z = np.nan
            if pd.isna(value):
                status = "missing_feature"
            elif len(reference) < MIN_SAMPLES:
                status = "insufficient_history"
            elif mad == 0:
                status = "zero_mad"
            else:
                status = "evaluated"
                z = .67448975 * (value - median) / mad
                max_z = max(abs(z), max_z or 0.0)
            evidence.append({
                "date": month, "feature": name, "value": value, "unit": FEATURE_UNITS[name],
                "prior_median": median, "prior_mad": mad, "robust_z": z, "sample_count": len(reference),
                "robust_status": status,
                "forest_input": ("observed" if pd.notna(value) else "prior_median_imputed")
                if isolation_tail is not None and name in forest[1] else "unused",
            })
        scores.append({"date": month, "max_robust_z": max_z, "isolation_tail": isolation_tail,
                       "training_start": prior.index.min(), "training_end": prior.index.max()})
    return pd.DataFrame(scores).set_index("date"), pd.DataFrame(evidence)


def _source_rows(rows, role):
    keys = ["value", "unit", "source_file", "source_sheet", "source_cell", "source_date", "source_vintage"]
    return rows[keys].rename_axis("date").reset_index().assign(role=role)


@lru_cache(maxsize=8)
def _analyze(category, indicator, version):
    canonical = load_monthly()
    if canonical is None:
        raise AnomalyDataError("monthly_data_unavailable")
    ledger = _archive(version[1])
    vintages = sorted(set(ledger.source_vintage))
    if len(vintages) != 2 or not canonical.source_vintage.eq(vintages[-1]).all():
        raise AnomalyDataError("unsupported_archive_editions")
    vintage = vintages[0]
    selected, total, current = _vintage_features(canonical, category, indicator)
    old_selected, old_total, prior = _vintage_features(
        ledger.loc[ledger.source_vintage.eq(vintage)], category, indicator,
    )
    scores, evidence = score_features(current, prior, vintage)
    scores["amount"] = selected.value
    source_sets = [_source_rows(selected, "evaluated series"), _source_rows(old_selected, "training series")]
    if total is not None:
        source_sets.extend([_source_rows(total, "evaluated asset denominator"),
                            _source_rows(old_total, "training asset denominator")])
    return Analysis(scores, evidence, pd.concat(source_sets, ignore_index=True), category, indicator, vintage,
                    vintages[-1])


def analyze(category, indicator):
    try:
        return _analyze(category, indicator, repository_version())
    except OSError as exc:
        raise AnomalyDataError("monthly_archive_unavailable") from exc
    except AnomalyDataError:
        raise
    except ValueError as exc:
        raise AnomalyDataError("invalid_archive_data") from exc


def window_sources(analysis, start, end):
    source = analysis.sources
    start = pd.Timestamp(start)
    end = pd.Timestamp(end)
    training = analysis.scores.loc[start:end, ["training_start", "training_end"]].dropna()
    archival = source.role.str.startswith("training")
    support = source.date.between(start - pd.DateOffset(months=12), end) & ~archival
    if not training.empty:
        support |= archival & source.date.between(training.training_start.min() - pd.DateOffset(months=12),
                                                   training.training_end.max())
    return source.loc[support]


def model_summary(scores):
    shared = scores.loc[scores.statistical.notna() & scores.isolation.notna()]
    a, b = shared.statistical.astype(bool), shared.isolation.astype(bool)
    overlap, union = int((a & b).sum()), int((a | b).sum())
    return {"months": len(scores), "jointly_scored": len(shared), "both_signals": overlap,
            "statistical_only": int((a & ~b).sum()), "isolation_only": int((~a & b).sum()),
            "neither": int((~a & ~b).sum()), "not_jointly_scored": len(scores) - len(shared),
            "signal_jaccard": overlap / union if union else None}


def synthetic_evaluation():
    """Evaluate isolated shocks on generated positive stock data; never mutates real data."""
    return _synthetic_evaluation().copy()


@lru_cache(maxsize=1)
def _synthetic_evaluation():
    rng = np.random.default_rng(42)
    dates = pd.date_range("2000-01-01", periods=108, freq="MS")
    amounts = pd.Series(1000 * np.cumprod(1 + rng.normal(.004, .015, len(dates))), index=dates)
    baseline = engineer_features(amounts)
    prior = baseline.iloc[:84]
    dates = dates[88::3]
    experiments = {"clean": baseline.loc[dates]}
    for shock in (.10, .35):
        targets = []
        for month in dates:
            shocked = amounts.copy()
            shocked.loc[month] *= 1 + shock
            targets.append(engineer_features(shocked).loc[month])
        experiments[f"+{shock:.0%} stock shock"] = pd.DataFrame(targets, index=dates)
    rows = []
    for scenario, target in experiments.items():
        scores, _ = score_features(target, prior, "2006-12", seed=42)
        alternate, _ = score_features(target, prior, "2006-12", seed=73)
        for sensitivity in SENSITIVITY:
            classified = classifications(scores, sensitivity)
            repeat = classifications(alternate, sensitivity)
            jointly_scored = classified.isolation.notna() & repeat.isolation.notna()
            rows.append({"scenario": scenario, "sensitivity": sensitivity,
                         **model_summary(classified),
                         "seed_stability": float(classified.isolation[jointly_scored].eq(
                             repeat.isolation[jointly_scored]).mean()) if jointly_scored.any() else None})
    return pd.DataFrame(rows)
