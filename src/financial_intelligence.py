"""Independent historical, portfolio, flow and correlation analytics."""
from datetime import date
from itertools import combinations_with_replacement
from math import fsum, isclose

import pandas as pd

from src.copilot_tools import LEVELS, ToolError, ToolResult, number

AGGREGATES = {"weekly": "TOTAL", "monthly": "Autres que monétaires"}
BENCHMARKS = {"weekly": "net_assets", "monthly": "actif"}
MIN_CORRELATION = 6


def get_available_categories(tools, frequency):
    rows = tools.get_data_coverage(frequency).rows
    return ToolResult([
        row | {"scope": "aggregate" if row["category"] == AGGREGATES[frequency] else "published subgroup"}
        for row in rows if row["indicator"] == BENCHMARKS[frequency]
    ])


def generate_financial_report(tools, frequency, categories, start_date, end_date,
                              language="en", sections=None):
    from src.financial_report import ReportConfig, generate_report

    if len(categories) > 4:
        raise ToolError("too_many_report_categories")
    selected = ("market", "trends", "comparison", "exposure") if sections is None else tuple(sections)
    if "stress" in selected:
        raise ToolError("report_stress_requires_confirmed_scenario")
    config = ReportConfig(frequency, start_date, end_date, tuple(categories), language, selected)
    try:
        report = generate_report(config, tools.tables, tools.monthly)
    except ValueError as exc:
        raise ToolError("invalid_report_scope") from exc
    tables = {f"{key} · {entry['section']}": entry["rows"] for key, entry in report.evidence.items()}
    tables.update(Coverage=report.coverage, Limitations=report.limitations)
    return ToolResult(report.claims, "grounded_report", tables=tables)


def calculate_market_share(tools, frequency, categories, date=None):
    if frequency != "weekly" or AGGREGATES[frequency] in categories:
        raise ToolError("market_share_requires_weekly_categories")
    total = tools.get_financial_data(frequency, "net_assets", ["TOTAL"], date, date).rows[0]
    rows = tools.get_financial_data(frequency, "net_assets", categories, total["date"], total["date"]).rows
    for row in rows:
        numerator, denominator = row["value"], total["value"]
        same_source = row["sources"] and total["sources"] and (
            row["sources"][0]["source_file"] == total["sources"][0]["source_file"]
        )
        share = (100 * numerator / denominator
                 if same_source and numerator is not None and denominator is not None
                 and row["unit"] == total["unit"] and 0 <= numerator <= denominator and denominator > 0 else None)
        row.update(value=number(share), unit="%", indicator="net_assets_market_share",
                   numerator=numerator, denominator=denominator, sources=row["sources"] + total["sources"])
    return ToolResult(rows, "net_assets_market_share")


def analyze_capital_flows(tools, frequency, categories, start_date=None, end_date=None):
    if frequency != "weekly":
        raise ToolError("flows_require_weekly_reports")
    query = (frequency, categories, start_date, end_date)
    by_indicator = {
        indicator: tools.get_financial_data(query[0], indicator, *query[1:]).rows
        for indicator in ("subscriptions", "redemptions", "net_subscriptions")
    }
    lookups = {key: {(row["date"], row["category"]): row for row in values}
               for key, values in by_indicator.items()}
    previous = {}
    rows = []
    for key, net in lookups["net_subscriptions"].items():
        subs, reds = (lookups[indicator].get(key, {}) for indicator in ("subscriptions", "redemptions"))
        change = {}
        for metric, row in (("subscriptions", subs), ("redemptions", reds)):
            value = row.get("value")
            prev_date, prev_value, prior_sources = previous.get((metric, key[1]), (None, None, []))
            consecutive = prev_date is not None and _consecutive(prev_date, key[0], frequency)
            change[f"{metric}_report_change_pct"] = (number(100 * (value / prev_value - 1))
                                                      if consecutive and prev_value and prev_value > 0
                                                      and value is not None and value >= 0 else None)
            if change[f"{metric}_report_change_pct"] is not None:
                net = net | {"sources": net["sources"] + prior_sources}
            previous[(metric, key[1])] = (key[0], value, row.get("sources", []))
        rows.append(net | change | {"subscriptions": subs.get("value"), "redemptions": reds.get("value"),
                                   "interval": "unspecified", "cumulative_flow": None})
    return ToolResult(rows, "reported_capital_flows")


def _consecutive(start, end, frequency):
    a, b = map(date.fromisoformat, (start, end))
    if frequency == "monthly":
        return (b.year - a.year) * 12 + b.month - a.month == 1
    return 4 <= (b - a).days <= 10


def analyze_historical_trend(tools, frequency, indicator, categories, start_date, end_date):
    data = tools.get_financial_data(frequency, indicator, categories, start_date, end_date).rows
    observed = [row for row in data if row["value"] is not None]
    base = observed[0] if observed else None
    low = min(observed, key=lambda row: row["value"]) if observed else None
    high = max(observed, key=lambda row: row["value"]) if observed else None
    by_date = {row["date"]: row for row in data}
    result = []
    previous = None
    for row in data:
        value = row["value"]
        sources = list(row["sources"])
        indexed = None
        if value is not None and base["value"] > 0 and value >= 0:
            indexed = number(100 * value / base["value"])
            sources.extend(base["sources"])
        period_growth = None
        if previous and _consecutive(previous["date"], row["date"], frequency):
            period_growth = _growth(previous, row)
            if period_growth is not None:
                sources.extend(previous["sources"])
        stamp = date.fromisoformat(row["date"])
        year_prior = by_date.get(f"{stamp.year - 1:04d}-{stamp.month:02d}-01") if frequency == "monthly" else None
        yoy = _growth(year_prior, row) if year_prior else None
        if yoy is not None:
            sources.extend(year_prior["sources"])
        result.append(row | {"indexed": indexed, "period_growth_pct": period_growth, "yoy_growth_pct": yoy,
                             "base_date": base["date"] if base else None, "sources": sources})
        previous = row
    extrema = ToolResult([row | {"extremum": key} for key, row in (("minimum", low), ("maximum", high)) if row])
    return ToolResult(result, "indexed_history", tables={"Extrema": extrema.rows})


def _growth(previous, current):
    a, b = previous["value"], current["value"]
    return number(100 * (b / a - 1)) if a is not None and a > 0 and b is not None and b >= 0 else None


def analyze_portfolio_concentration(tools, frequency, category, date=None):
    composition = tools.analyze_asset_composition(frequency, category, date)
    values = [row["value"] for row in composition.rows]
    sources = composition.sources
    compatible = len({tuple(item.get(key) for key in ("source_file", "source_sheet", "source_date", "source_vintage"))
                      for item in sources}) == 1
    complete = bool(values) and all(value is not None and 0 <= value <= 100 for value in values)
    hhi = (fsum((value / 100) ** 2 for value in values)
           if complete and compatible and isclose(fsum(values), 100, abs_tol=.01) else None)
    report_date = composition.rows[0]["date"] if composition.rows else date
    return ToolResult([{"date": report_date, "frequency": frequency, "category": category,
                        "indicator": "asset_bucket_hhi", "unit": "0–1",
                        "value": hhi, "sources": sources}],
                      "asset_bucket_concentration", tables={"Composition": composition.rows})


def _coefficient(points, method):
    if len(points) < MIN_CORRELATION:
        return None
    pair = pd.DataFrame(points)[["left_change_pct", "right_change_pct"]]
    if pair.nunique().min() < 2:
        return None
    if method == "spearman":
        pair = pair.rank(method="average")
    return number(pair.left_change_pct.corr(pair.right_change_pct))


def calculate_correlations(tools, frequency, indicator, categories, start_date, end_date,
                           method="pearson", rolling_window="12"):
    if len(categories) < 2 or AGGREGATES[frequency] in categories:
        raise ToolError("correlation_requires_distinct_subgroups")
    if frequency == "weekly" and indicator not in LEVELS | {"performance_index"}:
        raise ToolError("correlation_requires_stock_or_index")
    histories = {}
    units = set()
    for category in categories:
        rows = tools.get_financial_data(frequency, indicator, [category], start_date, end_date).rows
        units.update((row["unit"], row["currency"]) for row in rows)
        changes = {}
        for a, b in zip(rows, rows[1:]):
            if _consecutive(a["date"], b["date"], frequency):
                growth = _growth(a, b)
                if growth is not None:
                    changes[(a["date"], b["date"])] = (growth, a["sources"] + b["sources"])
        histories[category] = changes
    if len(units) != 1:
        raise ToolError("incompatible_units")
    matrix, points, rolling = [], [], []
    for left, right in combinations_with_replacement(categories, 2):
        first, second = histories[left], histories[right]
        scope = {"category": left, "comparison_category": right, "method": method, "frequency": frequency}
        pairs = [
            scope | {"start_date": a, "date": b, "left_change_pct": first[a, b][0], "right_change_pct": second[a, b][0],
                     "unit": "%", "sources": first[a, b][1] + second[a, b][1]}
            for a, b in sorted(first.keys() & second.keys())
        ]
        matrix.append(scope | {"indicator": indicator, "start_date": start_date, "end_date": end_date,
                               "value": _coefficient(pairs, method), "sample_count": len(pairs), "unit": "−1 to 1",
                               "sources": ToolResult(pairs).sources})
        if left == right:
            continue
        points.extend(pairs)
        window = int(rolling_window)
        run = []
        for point in pairs:
            if run and run[-1]["date"] != point["start_date"]:
                run = []
            run = (run + [point])[-window:]
            if len(run) == window:
                rolling.append(scope | {"date": point["date"], "start_date": run[0]["start_date"],
                                        "value": _coefficient(run, method), "sample_count": window,
                                        "unit": "−1 to 1", "sources": ToolResult(run).sources})
    return ToolResult(matrix, "change_correlation", tables={"Paired changes": points, "Rolling correlation": rolling})
