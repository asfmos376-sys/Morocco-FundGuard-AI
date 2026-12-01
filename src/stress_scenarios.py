"""Validated, deterministic stress tests on published OPCVM exposures."""
from dataclasses import dataclass
from datetime import date
from math import fsum, isfinite
from numbers import Real
import re

import pandas as pd

from src.data_loader import AMOUNT, ASSETS, PROVENANCE, WORKBOOK
from src.validation import CATEGORY, DATE

EXPOSURES = {
    "equity": "actif/actions",
    "bonds": "actif/titres autres qu'actions",
    "bank_deposits": "actif/depots aupres des banques",
}
LABELS = {
    "equity": "Equities",
    "bonds": "Published debt securities",
    "bank_deposits": "Bank deposits",
    "net_assets": "Net assets",
    "combined": "Combined exposures",
}
ROOT = "actif"
EXPECTED_COMPONENTS = set(EXPOSURES.values()) | {
    "actif/autres actifs", "actif/credits", "actif/titres d'opcvm",
}
ASSUMPTIONS = {
    "instant_repricing": "Selected positions reprice instantly by the specified percentage.",
    "other_balances_fixed": "Other asset positions and liabilities are held fixed.",
    "cash_paid_no_friction": "Illustrates gross cash demand and the balance after payment, assuming no fees or other flows.",
}
VALUATION_ASSUMPTIONS = ("instant_repricing", "other_balances_fixed")
REDEMPTION_ASSUMPTIONS = ("cash_paid_no_friction",)
SCALE = "Original workbook scale (currency unspecified)"
DISCLAIMER = "Hypothetical simulation for risk analysis. No forecast or investment recommendation."
LIMITATIONS = {
    "valuation": "Gross balance-sheet assets. The published debt bucket may include instruments besides bonds. "
                 "Shocks are direct percentage changes in value, with no rate, duration or maturity model.",
    "redemption": "Net assets are the outflow base. Cash availability, settlement, asset sales and execution costs "
                  "are outside this scenario. The cash flow does not represent a market valuation loss.",
}
RATE_TERMS = (
    "interest rate", "interest rates", "basis points", "basis point", "bps", "bp", "duration",
    "yield curve", "bond yield", "yields", "yield", "rate hike", "rate cut",
    "taux d interet", "taux directeur", "hausse des taux", "baisse des taux", "points de base", "rendement obligataire",
    "سعر الفائدة", "أسعار الفائدة", "نقطة أساس", "عائد السندات",
)


class StressError(ValueError):
    pass


@dataclass(frozen=True)
class ScenarioInput:
    category: str
    baseline_date: str
    financial_indicator: str
    shock_type: str
    shocks: tuple[tuple[str, float], ...]
    assumptions: tuple[str, ...]


@dataclass(frozen=True)
class StressRequest:
    name: str
    scenarios: tuple[ScenarioInput, ...]
    varying_indicator: str = ""
    percentages: tuple[float, ...] = ()


@dataclass(frozen=True)
class StressBaseline:
    scenario: ScenarioInput
    unit: str
    exposures: tuple[tuple[str, float], ...]
    total: float | None
    sources: tuple[dict, ...]
    total_status: str


def options(tables, monthly, shock_type):
    if shock_type == "redemption":
        assets = tables[ASSETS]
        return {category: sorted(frame[DATE].dt.strftime("%Y-%m-%d").unique())
                for category, frame in assets.groupby(CATEGORY)}
    if monthly is None:
        return {}
    assets = monthly.loc[monthly.frequency.eq("monthly") & monthly.indicator.isin(EXPOSURES.values())]
    return {category: sorted(frame.date.unique()) for category, frame in assets.groupby("category")}


def _percentage(value, shock_type):
    if type(value) not in (float, int) or not -100 <= value <= 100 or not isfinite(value):
        raise StressError("Enter a numeric shock between −100% and +100%.")
    if shock_type == "redemption" and value < 0:
        raise StressError("A redemption requires a nonnegative percentage of net assets.")
    return float(value)


def _fields(payload, required):
    if not isinstance(payload, dict) or set(payload) != set(required):
        raise StressError("Scenario fields are missing or unsupported.")


def validate_scenario(payload, tables, monthly):
    _fields(payload, ("category", "baseline_date", "financial_indicator", "shock_type", "shocks", "assumptions"))
    category, day = payload["category"], payload["baseline_date"]
    indicator, kind = payload["financial_indicator"], payload["shock_type"]
    shocks, assumptions = payload["shocks"], payload["assumptions"]
    if kind not in ("valuation", "redemption"):
        raise StressError("Choose a valuation shock or a redemption.")
    catalog = options(tables, monthly, kind)
    if not isinstance(category, str) or category not in catalog:
        raise StressError("Choose one published category compatible with this scenario.")
    if day == "latest":
        day = catalog[category][-1]
    if not isinstance(day, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", day):
        raise StressError("Choose an exact baseline report date or latest.")
    try:
        date.fromisoformat(day)
    except ValueError as exc:
        raise StressError("Choose a valid calendar date.") from exc
    if day not in catalog[category]:
        raise StressError("No compatible report for that category and date.")
    if not isinstance(shocks, list) or not 1 <= len(shocks) <= 3:
        raise StressError("Specify one to three distinct shocks.")
    legs = {}
    allowed = ("net_assets",) if kind == "redemption" else tuple(EXPOSURES)
    for leg in shocks:
        _fields(leg, ("financial_indicator", "shock_percentage"))
        key = leg["financial_indicator"]
        if not isinstance(key, str) or key not in allowed or key in legs:
            raise StressError("Use distinct, compatible exposures. Totals and subtotals cannot be combined.")
        legs[key] = _percentage(leg["shock_percentage"], kind)
    expected = next(iter(legs)) if len(legs) == 1 else "combined"
    if indicator != expected:
        raise StressError("The financial indicator must match the selected exposure or combined shocks.")
    defaults = REDEMPTION_ASSUMPTIONS if kind == "redemption" else VALUATION_ASSUMPTIONS
    if not isinstance(assumptions, list) or len(assumptions) > len(defaults) or any(
        not isinstance(value, str) or value not in defaults for value in assumptions
    ):
        raise StressError("The scenario contains unsupported assumptions.")
    return ScenarioInput(category, day, expected, kind, tuple(sorted(legs.items())), defaults)


def same_basis(scenarios):
    identities = {(case.category, case.baseline_date, case.shock_type) for case in scenarios}
    if len(identities) != 1:
        raise StressError("Comparison requires the same category, report date and valuation or liquidity basis.")


def prepare_request(name, args, tables, monthly):
    if name == "compare_stress_scenarios":
        _fields(args, ("scenarios",))
        cases = args["scenarios"]
        if not isinstance(cases, list) or not 2 <= len(cases) <= 4:
            raise StressError("Compare two to four scenarios on the same baseline.")
        scenarios = tuple(validate_scenario(case, tables, monthly) for case in cases)
        same_basis(scenarios)
        return StressRequest(name, scenarios)
    if name == "calculate_sensitivity":
        _fields(args, ("scenario", "financial_indicator", "shock_percentages"))
        case = validate_scenario(args["scenario"], tables, monthly)
        key, grid = args["financial_indicator"], args["shock_percentages"]
        if not isinstance(key, str) or key not in dict(case.shocks):
            raise StressError("Vary one exposure already present in the scenario.")
        if not isinstance(grid, list) or not 2 <= len(grid) <= 9:
            raise StressError("Enter two to nine sensitivity shock percentages.")
        values = tuple(sorted({_percentage(point, case.shock_type) for point in grid}))
        if len(values) != len(grid):
            raise StressError("Sensitivity percentages must be distinct.")
        return StressRequest(name, (case,), key, values)
    if name != "simulate_financial_shock":
        raise StressError("Unknown stress tool.")
    return StressRequest(name, (validate_scenario(args, tables, monthly),))


def _valid_amount(value):
    return isinstance(value, Real) and isfinite(value) and value >= 0


def _source(row):
    keys = ("indicator", "source_file", "source_sheet", "source_cell", "source_date", "source_vintage")
    return {key: str(row[key]) for key in keys}


def get_baseline(case, tables, monthly):
    if case.shock_type == "redemption":
        frame = tables[ASSETS]
        rows = frame.loc[frame[DATE].eq(pd.Timestamp(case.baseline_date)) & frame[CATEGORY].eq(case.category)]
        if len(rows) != 1:
            raise StressError("Net asset baseline is missing or ambiguous.")
        row = rows.iloc[0]
        if not _valid_amount(row[AMOUNT]) or row[AMOUNT] <= 0 or any(
            pd.isna(row[key]) or not str(row[key]).strip() for key in (PROVENANCE[2], PROVENANCE[3])
        ):
            raise StressError("Redemption requires positive published net assets and source provenance.")
        source = {"source_file": str(row[PROVENANCE[2]]), "source_row": str(row[PROVENANCE[3]]),
                  "source_sheet": ASSETS, "source_date": case.baseline_date,
                  "source_repository": frame.attrs.get("source_repository", WORKBOOK.name)}
        return StressBaseline(case, SCALE, (("net_assets", float(row[AMOUNT])),),
                              float(row[AMOUNT]), (source,), "published_net_assets")

    if monthly is None:
        raise StressError("The monthly exposure dataset is unavailable.")
    paths = [EXPOSURES[key] for key, _ in case.shocks]
    rows = monthly.loc[monthly.frequency.eq("monthly") & monthly.category.eq(case.category)
                       & monthly.date.eq(case.baseline_date)]
    selected = rows.loc[rows.indicator.isin(paths)]
    if len(selected) != len(paths) or set(selected.indicator) != set(paths) or not selected.parent_indicator.eq(ROOT).all():
        raise StressError("Each valuation shock requires one distinct immediate asset component.")
    identity = ["source_file", "source_sheet", "source_date", "source_vintage", "unit", "currency"]
    if (len(selected[identity].drop_duplicates()) != 1 or not selected.unit.eq("MDH").all()
            or not selected.currency.eq("MAD").all() or not selected.value.map(_valid_amount).all()
            or not selected.value_status.isin(["numeric", "formula_cached"]).all()
            or not selected.source_cell.str.fullmatch(r"[A-Z]+[1-9][0-9]*").all()):
        raise StressError("Selected exposures need compatible amounts, currency, units and workbook cells.")
    if any(not str(selected.iloc[0][key]).strip() for key in identity):
        raise StressError("Selected exposures are missing common source provenance.")
    values = selected.set_index("indicator").value
    exposures = tuple((key, float(values[EXPOSURES[key]])) for key, _ in case.shocks)
    sources = tuple(_source(row) for row in selected.to_dict("records"))
    total_rows = rows.loc[rows.indicator.eq(ROOT) | rows.parent_indicator.eq(ROOT)]
    total = None
    if (len(total_rows) == len(EXPECTED_COMPONENTS) + 1
            and set(total_rows.indicator) == EXPECTED_COMPONENTS | {ROOT}
            and len(total_rows[identity].drop_duplicates()) == 1
            and total_rows.value.map(_valid_amount).all()
            and total_rows.value_status.isin(["numeric", "formula_cached"]).all()
            and total_rows.source_cell.str.fullmatch(r"[A-Z]+[1-9][0-9]*").all()):
        components = total_rows.set_index("indicator").value
        candidate = float(components[ROOT])
        if candidate > 0 and abs(fsum(components[path] for path in EXPECTED_COMPONENTS) - candidate) <= .01:
            total = candidate
            sources = tuple(_source(row) for row in total_rows.to_dict("records"))
    return StressBaseline(case, "MDH", exposures, total, sources,
                          "reconciled_gross_assets" if total is not None else "gross_assets_unreconciled")


def simulate(baseline, shocks=None):
    case = baseline.scenario
    percentages = dict(case.shocks if shocks is None else shocks)
    rows = []
    for key, before in baseline.exposures:
        pct = percentages[key]
        delta = before * (pct / 100)
        if case.shock_type == "redemption":
            delta = -delta
        after = before + delta
        if not isfinite(after):
            raise StressError("The shocked balance exceeds the supported numeric range.")
        rows.append({"financial_indicator": key, "shock_percentage": pct,
                     "before": before, "change": delta, "after": after})
    combined = fsum(row["change"] for row in rows)
    remaining = baseline.total + combined if baseline.total is not None else None
    if remaining is not None and remaining < 0:
        remaining = None
    return {
        "category": case.category, "baseline_date": case.baseline_date, "shock_type": case.shock_type,
        "financial_indicator": case.financial_indicator, "unit": baseline.unit, "exposures": rows,
        "portfolio_before": baseline.total, "portfolio_after": remaining,
        "valuation_change": combined if case.shock_type == "valuation" else None,
        "gross_portfolio_impact": combined if case.shock_type == "valuation" and remaining is not None else None,
        "cash_outflow": -combined if case.shock_type == "redemption" else None,
        "total_status": baseline.total_status, "assumptions": list(case.assumptions),
        "limitation": LIMITATIONS[case.shock_type], "label": DISCLAIMER, "sources": list(baseline.sources),
    }


def execute_request(request, tables, monthly):
    baselines = [get_baseline(case, tables, monthly) for case in request.scenarios]
    if not request.varying_indicator:
        return [simulate(baseline) for baseline in baselines]
    baseline = baselines[0]
    return [simulate(baseline, dict(baseline.scenario.shocks) | {request.varying_indicator: point})
            | {"sensitivity_percentage": point} for point in request.percentages]


def effective_change(result):
    return result["cash_outflow"] if result["shock_type"] == "redemption" else result["valuation_change"]


def scenario_payload(category, day, kind, shocks):
    return {"category": category, "baseline_date": day, "shock_type": kind, "assumptions": [],
            "financial_indicator": next(iter(shocks)) if len(shocks) == 1 else "combined",
            "shocks": [{"financial_indicator": key, "shock_percentage": value} for key, value in shocks.items()]}


def request_preview(request):
    rows = [{"category": case.category, "baseline_date": case.baseline_date, "shock_type": case.shock_type,
             "financial_indicator": key, "shock_percentage": pct, "scenario": index}
            for index, case in enumerate(request.scenarios, start=1) for key, pct in case.shocks]
    if request.varying_indicator:
        for row in rows:
            if row["financial_indicator"] == request.varying_indicator:
                row["sensitivity_percentages"] = ", ".join(f"{value:g}" for value in request.percentages)
    return rows
