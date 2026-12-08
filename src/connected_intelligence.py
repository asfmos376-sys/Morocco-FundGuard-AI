"""Deterministic interpretation of verified weekly observations."""
from dataclasses import dataclass
from math import isfinite

import pandas as pd

from src.anomalies import calculated_weekly_change
from src.data_loader import AMOUNT, ASSETS, FLOWS, PROVENANCE, REDS, SUBS
from src.metrics import NET_FLOW, TOTAL, add_net_flows
from src.scenario import RECONCILIATION_TOLERANCE, validate_snapshot
from src.validation import CATEGORY, DATE


def finite(value):
    return None if pd.isna(value) or not isfinite(value) else float(value)


def category_contributions(assets, market):
    """Reconcile both dates before attributing any net asset change."""
    if market.previous_date is None:
        return None
    expected = sorted(set(assets[CATEGORY].dropna()) - {TOTAL})
    try:
        previous, current = (
            validate_snapshot(assets.loc[assets[DATE].eq(day)], expected)
            for day in (market.previous_date, market.date)
        )
    except ValueError:
        return None
    net = current.market_total - previous.market_total
    # Suppress unstable shares near zero or the precision of reconciliation.
    floor = max(2 * RECONCILIATION_TOLERANCE, max(previous.market_total, current.market_total) * 1e-8)
    before = dict(previous.categories)
    movements = [(name, value - before[name]) for name, value in current.categories]
    return tuple((name, delta, 100 * delta / net if abs(net) > floor else None)
                 for name, delta in sorted(movements, key=lambda row: (-abs(row[1]), row[0])))


@dataclass(frozen=True)
class Movement:
    category: str
    date: pd.Timestamp
    previous_date: pd.Timestamp | None
    current: float | None
    previous: float | None
    absolute: float | None
    relative: float | None
    sources: tuple


@dataclass(frozen=True)
class FinancialClaim:
    text: str
    kind: str
    evidence_ids: tuple[str, ...]
    sources: tuple
    start: pd.Timestamp
    end: pd.Timestamp
    frequency: str
    units: tuple[str, ...]
    complete: bool


def market_summary(tables):
    assets = tables[ASSETS]
    totals = assets.loc[assets[CATEGORY].eq(TOTAL), DATE]
    if totals.empty:
        return None
    day = totals.max()
    records = calculated_weekly_change(assets)
    source_keys = records.set_index([CATEGORY, DATE])
    movements = []
    for _, row in records.loc[records[DATE].eq(day)].iterrows():
        category = row[CATEGORY]
        previous_date = row["Previous report date"]
        # Same allowable publication interval as the weekly historical trend tool.
        compatible = 4 <= row["Days since previous report"] <= 10
        current = finite(row[AMOUNT])
        previous = finite(row["Previous net assets"]) if compatible else None
        sources = [(row[PROVENANCE[2]], row[PROVENANCE[3]])]
        if compatible:
            prior = source_keys.loc[(category, previous_date)]
            sources.append((prior[PROVENANCE[2]], prior[PROVENANCE[3]]))
        absolute = current - previous if current is not None and previous is not None else None
        relative = (100 * (current / previous - 1)
                    if current is not None and current >= 0 and previous is not None and previous > 0 else None)
        movements.append(Movement(category, day, previous_date if compatible else None,
                                  current, previous, absolute, relative, tuple(sources)))
    total = next(row for row in movements if row.category == TOTAL)
    ranked = sorted((row for row in movements if row.category != TOTAL and row.absolute not in (None, 0)),
                    key=lambda row: (-abs(row.absolute), row.category))
    flows = add_net_flows(tables[FLOWS])
    flows = flows.loc[flows[DATE].eq(day)]
    total_flow = flows.loc[flows[CATEGORY].eq(TOTAL)]
    flow_record = total_flow.iloc[0] if len(total_flow) == 1 else None
    values = tuple(finite(flow_record[key]) if flow_record is not None else None
                   for key in (SUBS, REDS, NET_FLOW))
    category_flows = flows.loc[flows[CATEGORY].ne(TOTAL)].dropna(subset=[NET_FLOW])
    extremes = tuple((row[CATEGORY], float(row[NET_FLOW]), row[PROVENANCE[2]], row[PROVENANCE[3]])
                     for _, row in category_flows.assign(_magnitude=category_flows[NET_FLOW].abs())
                     .sort_values(["_magnitude", CATEGORY], ascending=[False, True]).head(2).iterrows())
    return total, tuple(ranked[:2]), values, extremes, (
        (flow_record[PROVENANCE[2]], flow_record[PROVENANCE[3]]) if flow_record is not None else None)


def supported_claims(claims, candidates, *, limit):
    """Validate complete structured records against an evidence-derived allowlist."""
    if not isinstance(claims, list) or not 1 <= len(claims) <= limit:
        return False
    if not all(isinstance(claim, dict) and claim in candidates for claim in claims):
        return False
    return len({tuple(claim["evidence_ids"]) for claim in claims}) == len(claims)


def movement_claim(movement, format_number, format_date):
    label = f"Actif net · {movement.category} · {format_date(movement.date)}"
    current = "indisponible" if movement.current is None else format_number(movement.current)
    units = ("Échelle du classeur",)
    if movement.absolute is None:
        text = f"{label} : {current}. Comparaison hebdomadaire indisponible."
    else:
        direction = "baisse" if movement.absolute < 0 else "hausse" if movement.absolute > 0 else "stable"
        relative = "variation relative indisponible"
        if movement.relative is not None:
            relative = f"{format_number(movement.relative)} %"
            units += ("%",)
        elapsed = (movement.date - movement.previous_date).days
        text = (f"{label} : {direction} par rapport au {format_date(movement.previous_date)} ({elapsed} jours). "
                f"{format_number(movement.previous)} → {current} "
                f"(écart : {format_number(movement.absolute)} · {relative}).")
    return FinancialClaim(text, "calculated" if movement.absolute is not None else "observed",
                          (f"net_assets:{movement.category}:{movement.date.date()}",), movement.sources,
                          movement.previous_date or movement.date, movement.date, "weekly", units,
                          movement.absolute is not None)
