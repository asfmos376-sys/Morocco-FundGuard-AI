"""Financial tools over independent weekly reports and monthly balance sheets."""
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from math import isfinite
from pathlib import Path
import re
from statistics import stdev

import pandas as pd

from src.data_loader import AMOUNT, ASSETS, COUNT, FLOWS, HOLDINGS, INDICES, REDS, SHARE, SUBS, VARIATIONS, WORKBOOK
from src.metrics import NET_FLOW, add_net_flows
from src.validation import CATEGORY, DATE
from src.stress_gemini import STRESS_FUNCTIONS, declarations as stress_declarations, prepare_prompt_request
from src.stress_scenarios import StressError, StressRequest, execute_request

HISTORY = WORKBOOK.parent / "processed" / "historical_opcvm.csv"
MAX_ROWS = 540
SOURCE_SCALE = "Original workbook scale (currency unspecified)"
WEEKLY_FIELDS = {
    "net_assets": (ASSETS, AMOUNT, SOURCE_SCALE),
    "fund_count": (ASSETS, COUNT, "funds"),
    "net_asset_share": (ASSETS, SHARE, "%"),
    "published_weekly_net_asset_change": (ASSETS, VARIATIONS[0], "%"),
    "published_monthly_net_asset_change": (ASSETS, VARIATIONS[1], "%"),
    "performance_index": (INDICES, "Indice", "index level (base unspecified)"),
    "published_weekly_index_change": (INDICES, VARIATIONS[0], "%"),
    "published_monthly_index_change": (INDICES, VARIATIONS[1], "%"),
    "subscriptions": (FLOWS, SUBS, SOURCE_SCALE),
    "redemptions": (FLOWS, REDS, SOURCE_SCALE),
    "net_subscriptions": (FLOWS, NET_FLOW, SOURCE_SCALE),
    "portfolio_assets": (HOLDINGS, AMOUNT, SOURCE_SCALE),
    "portfolio_share": (HOLDINGS, SHARE, "%"),
}
WEEKLY_COMPONENTS = ("Valeurs cotées (VC)", "Valeurs non cotées (VNC)", "Autres éléments d'Actif")
LEVELS = {"net_assets", "performance_index", "actif", "passif", "portfolio_assets", "fund_count"}


class ToolError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


@dataclass
class ToolResult:
    rows: list
    method: str = ""
    chart: str = ""
    tables: dict = field(default_factory=dict)

    @property
    def sources(self):
        distinct = {}
        for row in [*self.rows, *(row for rows in self.tables.values() for row in rows)]:
            for item in row.get("sources", []):
                distinct[tuple(item.items())] = item
        return list(distinct.values())


@lru_cache(maxsize=1)
def _load_monthly(_modified_at):
    columns = ["date", "frequency", "fund_category", "category_scope", "indicator_path",
               "parent_indicator", "value", "unit", "currency", "value_status", "source_file",
               "source_sheet", "source_cell", "source_date", "source_vintage"]
    data = pd.read_csv(HISTORY, usecols=columns, keep_default_na=False, dtype=str)
    if not data.frequency.eq("monthly").all():
        raise ValueError("Unexpected frequency")
    data["value"] = pd.to_numeric(data["value"], errors="coerce")
    data.loc[~data["value_status"].isin(["numeric", "formula_cached"]), "value"] = None
    return data.rename(columns={"fund_category": "category", "indicator_path": "indicator",
                                "category_scope": "scope"})


def load_monthly():
    try:
        return _load_monthly(HISTORY.stat().st_mtime_ns)
    except (OSError, ValueError):
        return None


def number(value):
    if pd.isna(value):
        return None
    value = float(value)
    return value if isfinite(value) else None


def iso(value, frequency):
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError
        parsed = date.fromisoformat(value)
        if frequency == "monthly" and parsed.day != 1:
            raise ValueError
    except ValueError as exc:
        raise ToolError("invalid_report_date") from exc
    return value


FREQUENCY = {"type": "string", "enum": ["weekly", "monthly"],
             "description": "Weekly consolidated reports or monthly balance sheets."}
NAME = {"type": "string", "maxLength": 250}
DAY = {"type": "string", "maxLength": 10,
       "description": "Exact ISO YYYY-MM-DD. Monthly report keys use day 01."}
CATEGORIES = {"type": "array", "items": NAME, "minItems": 1, "maxItems": 8, "uniqueItems": True}
KINDS = {"type": "string", "enum": ["line", "bar"]}
QUERY = {"frequency": FREQUENCY, "indicator": NAME, "categories": CATEGORIES,
         "start_date": DAY, "end_date": DAY}
WINDOW = ("frequency", "indicator", "categories", "start_date", "end_date")
SINGLE_SERIES = {**QUERY, "categories": {**CATEGORIES, "maxItems": 1}}
SPECS = {
    "get_data_coverage": ("List actual coverage by series and category, with missing counts.",
                          {"frequency": FREQUENCY}, ("frequency",)),
    "get_available_indicators": ("Find exact indicator IDs for a reporting frequency and optional category.",
                                 {"frequency": FREQUENCY, "category": NAME}, ("frequency",)),
    "get_financial_data": ("Read reported values over an inclusive range. Omit both dates for latest.",
                           QUERY, WINDOW[:3]),
    "calculate_growth": ("Compute endpoint percent change over two exact reports.",
                         SINGLE_SERIES, WINDOW),
    "compare_categories": ("Compare mutually exclusive categories for a single indicator at one report.",
                           {**{key: QUERY[key] for key in WINDOW[:3]}, "date": DAY}, WINDOW[:3]),
    "analyze_asset_composition": ("Show immediate asset components and shares. Weekly category is TOTAL.",
                                  {"frequency": FREQUENCY, "category": NAME, "date": DAY},
                                  ("frequency", "category")),
    "calculate_historical_volatility": ("Sample standard deviation of consecutive percentage changes per report. "
                                        "Use the weekly performance index for investment-return volatility.",
                                        SINGLE_SERIES, WINDOW),
    "generate_chart": ("Make an interactive chart from an earlier successful analytical result ID.",
                       {"result_id": {"type": "string", "pattern": "^r[1-6]$"}, "kind": KINDS},
                       ("result_id", "kind")),
}
ANOMALY_QUERY = {
    "category": NAME, "indicator": NAME,
    "sensitivity": {"type": "string", "enum": ["low", "medium", "high"]},
}
ANOMALY_WINDOW = {**ANOMALY_QUERY, "start_date": DAY, "end_date": DAY}
ANOMALY_SPECS = {
    "detect_historical_anomalies": ("Score monthly balances against an older archive. Historical signals are retrospective.",
                                    ANOMALY_WINDOW, ("category", "indicator")),
    "get_anomaly_evidence": ("Get observed feature evidence for one exact monthly reporting date.",
                             {**ANOMALY_QUERY, "date": DAY}, ("category", "indicator", "date")),
    "compare_detection_models": ("Summarize agreement on jointly scored months from one monthly balance series.",
                                 ANOMALY_WINDOW, ("category", "indicator")),
}
INTELLIGENCE_SPECS = {
    "get_available_categories": ("List published categories, scope and coverage for one frequency.",
                                 {"frequency": FREQUENCY}, ("frequency",)),
    "calculate_market_share": ("Calculate weekly category net assets as a share of published weekly TOTAL.",
                               {"frequency": FREQUENCY, "categories": CATEGORIES, "date": DAY},
                               ("frequency", "categories")),
    "analyze_capital_flows": ("Read gross subscriptions, redemptions and net flows per weekly report. "
                             "The source interval is unspecified, so totals over time are withheld.",
                             {key: QUERY[key] for key in WINDOW if key != "indicator"}, ("frequency", "categories")),
    "analyze_historical_trend": ("Compute indexed values, extrema and calendar-aligned percent changes for one series.",
                                 SINGLE_SERIES, WINDOW),
    "analyze_portfolio_concentration": ("Calculate HHI on reconciled immediate asset buckets.",
                                        {"frequency": FREQUENCY, "category": NAME, "date": DAY}, ("frequency", "category")),
    "generate_financial_report": ("Prepare a deterministic evidence-backed report for specified dates and sections.",
                                  {key: QUERY[key] for key in ("frequency", "categories", "start_date", "end_date")} | {
                                      "language": {"type": "string", "enum": ["en", "fr"]},
                                      "sections": CATEGORIES,
                                  }, ("frequency", "categories", "start_date", "end_date")),
    "calculate_correlations": ("Pairwise Pearson or Spearman correlations of aligned consecutive percentage changes. "
                               "Use two to four comparable fund categories in one dataset.",
                               QUERY | {
                                   "categories": CATEGORIES | {"minItems": 2, "maxItems": 4},
                                   "method": {"type": "string", "enum": ["pearson", "spearman"]},
                                   "rolling_window": {"type": "string", "enum": ["6", "12", "24"]},
                               }, WINDOW),
}
SPECS.update(ANOMALY_SPECS)
SPECS.update(INTELLIGENCE_SPECS)


def declarations():
    return [
        {"name": name, "description": description,
         "parameters_json_schema": {"type": "object", "properties": properties,
                                    "required": list(required), "additionalProperties": False}}
        for name, (description, properties, required) in SPECS.items()
    ] + stress_declarations()


def validate_value(value, spec):
    if spec["type"] == "array":
        if not isinstance(value, list) or not spec["minItems"] <= len(value) <= spec["maxItems"]:
            raise ToolError("invalid_arguments")
        for item in value:
            validate_value(item, spec["items"])
        if len(set(value)) != len(value):
            raise ToolError("invalid_arguments")
    elif (not isinstance(value, str) or not value.strip()
          or len(value) > spec.get("maxLength", 250)
          or ("enum" in spec and value not in spec["enum"])
          or ("pattern" in spec and not re.fullmatch(spec["pattern"], value))):
        raise ToolError("invalid_arguments")


class FinancialTools:
    def __init__(self, tables, monthly=None):
        self.tables = tables
        self.monthly = monthly

    def execute(self, name, args, evidence=None):
        if isinstance(name, str) and name in STRESS_FUNCTIONS:
            raise ToolError("confirmation_required")
        if not isinstance(name, str) or name not in SPECS:
            raise ToolError("unknown_tool")
        _, properties, required = SPECS[name]
        if not isinstance(args, dict) or set(args) - properties.keys() or set(required) - args.keys():
            raise ToolError("invalid_arguments")
        for key, value in args.items():
            validate_value(value, properties[key])
            if key in ("date", "start_date", "end_date"):
                iso(value, args.get("frequency", "monthly"))
        if name in ANOMALY_SPECS:
            from src.historical_anomaly_tools import run_anomaly_tool

            return run_anomaly_tool(name, **args)
        if name in INTELLIGENCE_SPECS:
            from src import financial_intelligence

            return getattr(financial_intelligence, name)(self, **args)
        if name == "generate_chart":
            return self.generate_chart(evidence or {}, **args)
        return getattr(self, name)(**args)

    def prepare_stress(self, name, args, question):
        return prepare_prompt_request(name, args, self.tables, self.monthly, question)

    def execute_confirmed_stress(self, request):
        if not isinstance(request, StressRequest) or request.name not in STRESS_FUNCTIONS:
            raise StressError("Confirm a validated stress proposal.")
        results = execute_request(request, self.tables, self.monthly)
        rows = []
        for index, result in enumerate(results, start=1):
            context = {key: value for key, value in result.items() if key != "exposures"}
            for exposure in result["exposures"]:
                rows.append(context | exposure | {"scenario": index})
        return ToolResult(rows, "stress_simulation")

    def _series(self, frequency, indicator=None):
        if frequency == "monthly":
            if self.monthly is None:
                raise ToolError("monthly_data_unavailable")
            data = self.monthly
            if indicator is not None:
                data = data.loc[data.indicator.eq(indicator)]
                if data.empty:
                    raise ToolError("unknown_indicator")
            return data
        if indicator is None:
            return pd.concat([self._series(frequency, item) for item in WEEKLY_FIELDS], ignore_index=True)
        if indicator not in WEEKLY_FIELDS:
            raise ToolError("unknown_indicator")
        sheet, field, unit = WEEKLY_FIELDS[indicator]
        data = self.tables[sheet]
        if field == NET_FLOW:
            data = add_net_flows(data)
        return pd.DataFrame({
            "date": data[DATE].dt.strftime("%Y-%m-%d"), "frequency": frequency,
            "category": data[CATEGORY], "indicator": indicator, "value": data[field],
            "scope": data[CATEGORY].map(lambda item: "aggregate" if item == "TOTAL" else "subgroup"),
            "unit": unit, "currency": "", "source_file": data["Fichier d’origine"],
            "source_sheet": sheet, "source_row": data["Ligne export"], "source_date": data[DATE].dt.strftime("%Y-%m-%d"),
            "parent_indicator": "", "source_repository": data.attrs.get("source_repository", WORKBOOK.name),
            "redemption_row": data["Ligne rachats"] if field in (REDS, NET_FLOW) else None,
        })

    @staticmethod
    def _source(row):
        keys = ("source_file", "source_sheet", "source_date", "source_cell", "source_vintage",
                "source_repository", "source_row", "redemption_row", "value_status")
        return {key: str(row[key]) for key in keys if key in row and pd.notna(row[key])}

    def _row(self, row):
        keys = ("date", "frequency", "category", "indicator", "unit", "currency")
        return {**{key: row[key] for key in keys}, "value": number(row["value"]), "sources": [self._source(row)]}

    def _metadata(self, frequency, groups, category=None):
        data = self._series(frequency)
        if category is not None:
            data = data.loc[data.category.eq(category)]
            if data.empty:
                raise ToolError("unknown_category")
        rows = []
        for keys, frame in data.groupby([*groups, "unit", "currency"], sort=True):
            frame = frame.sort_values("date")
            sources = frame.drop_duplicates(["source_file", "source_sheet"])
            if frequency == "weekly":
                sources = frame.drop_duplicates(["source_repository", "source_sheet"])
            rows.append({
                **dict(zip([*groups, "unit", "currency"], keys)), "frequency": frequency,
                "start_date": frame.date.iloc[0], "end_date": frame.date.iloc[-1],
                "observations": len(frame), "missing": int(frame.value.isna().sum()),
                "sources": [self._source(row) for row in sources.to_dict("records")],
            })
        return ToolResult(rows)

    def get_data_coverage(self, frequency):
        return self._metadata(frequency, ("category", "indicator"))

    def get_available_indicators(self, frequency, category=None):
        return self._metadata(frequency, ("indicator",), category)

    def _catalog_selection(self, frequency, indicator, categories):
        frame = self._series(frequency, indicator)
        if set(categories) - set(frame.category):
            raise ToolError("unknown_category")
        if indicator in {"portfolio_assets", "portfolio_share"} and len(categories) > 1:
            raise ToolError("incompatible_categories")
        frame = frame.loc[frame.category.isin(categories)]
        if len(frame[["unit", "currency"]].drop_duplicates()) != 1:
            raise ToolError("incompatible_units")
        if len(categories) > 1 and "aggregate" in set(frame.scope):
            raise ToolError("incompatible_categories")
        if frame.duplicated(["date", "category"]).any():
            raise ToolError("ambiguous_series")
        return frame

    def get_financial_data(self, frequency, indicator, categories, start_date=None, end_date=None):
        frame = self._catalog_selection(frequency, indicator, categories)
        if start_date is None and end_date is None:
            start_date = end_date = frame.date.max()
        start_date = start_date or end_date
        end_date = end_date or start_date
        if start_date > end_date:
            raise ToolError("date_order")
        dates = sorted(set(frame.loc[frame.date.between(start_date, end_date), "date"]) | {start_date, end_date})
        if frequency == "monthly":
            first, last = date.fromisoformat(start_date), date.fromisoformat(end_date)
            months = (last.year - first.year) * 12 + last.month - first.month + 1
            if months * len(categories) > MAX_ROWS:
                raise ToolError("row_limit")
            dates = [date(year, month + 1, 1).isoformat()
                     for year, month in (divmod(first.year * 12 + first.month - 1 + offset, 12)
                                         for offset in range(months))]
        if len(dates) * len(categories) > MAX_ROWS:
            raise ToolError("row_limit")
        lookup = {(row["date"], row["category"]): self._row(row)
                  for row in frame.loc[frame.date.isin(dates)].to_dict("records")}
        unit, currency = frame[["unit", "currency"]].iloc[0]
        return ToolResult([
            lookup.get((day, category), {
                "date": day, "frequency": frequency, "category": category, "indicator": indicator,
                "unit": unit, "currency": currency, "value": None, "sources": [],
            })
            for day in dates for category in categories
        ])

    def compare_categories(self, frequency, indicator, categories, date=None):
        if len(categories) < 2:
            raise ToolError("comparison_requires_categories")
        if indicator == "performance_index":
            raise ToolError("index_base_unspecified")
        return self.get_financial_data(frequency, indicator, categories, date, date)

    def _change_result(self, frequency, indicator, categories, start_date, end_date, volatility):
        if start_date >= end_date:
            raise ToolError("date_order")
        if frequency == "weekly" and indicator not in LEVELS:
            raise ToolError("incompatible_indicator")
        source = self.get_financial_data(frequency, indicator, categories, start_date, end_date)
        if volatility:
            rows = source.rows
        else:
            rows = [source.rows[0], source.rows[-1]]
        pairs = list(zip(rows, rows[1:]))
        if volatility and len(pairs) < 2:
            raise ToolError("insufficient_observations")
        changes = []
        for previous, current in pairs:
            if volatility:
                first, second = date.fromisoformat(previous["date"]), date.fromisoformat(current["date"])
                consecutive = ((second.year - first.year) * 12 + second.month - first.month == 1
                               if frequency == "monthly" else 4 <= (second - first).days <= 10)
                if not consecutive:
                    raise ToolError("nonconsecutive_reports")
            before, after = previous["value"], current["value"]
            changes.append(None if before is None or before <= 0 or after is None or after < 0
                           else number((after / before - 1) * 100))
        result = None if None in changes else stdev(changes) if volatility else changes[0]
        return ToolResult([{
            "start_date": start_date, "end_date": end_date, "frequency": frequency,
            "indicator": indicator, "category": categories[0], "value": number(result), "unit": "%",
            "observations": len(rows), "source_unit": rows[0]["unit"], "sources": ToolResult(rows).sources,
        }], "report_change_volatility" if volatility else "endpoint_growth")

    def calculate_growth(self, frequency, indicator, categories, start_date, end_date):
        return self._change_result(frequency, indicator, categories, start_date, end_date, False)

    def calculate_historical_volatility(self, frequency, indicator, categories, start_date, end_date):
        return self._change_result(frequency, indicator, categories, start_date, end_date, True)

    def analyze_asset_composition(self, frequency, category, date=None):
        if frequency == "weekly":
            if category != "TOTAL":
                raise ToolError("composition_market_only")
            frame = self._series(frequency, "portfolio_share")
            date = date or frame.date.max()
            return ToolResult([
                self.get_financial_data(frequency, "portfolio_share", [component], date, date).rows[0]
                | {"category": category, "component": component}
                for component in WEEKLY_COMPONENTS
            ], "published_asset_shares")

        root = self.get_financial_data(frequency, "actif", [category], date, date).rows[0]
        frame = self._series(frequency)
        components = frame.loc[frame.category.eq(category) & frame.parent_indicator.eq("actif"), "indicator"]
        rows = []
        for indicator in sorted(set(components)):
            row = self.get_financial_data(frequency, indicator, [category], root["date"], root["date"]).rows[0]
            if (row["unit"], row["currency"]) != (root["unit"], root["currency"]):
                raise ToolError("incompatible_units")
            amount, total = row["value"], root["value"]
            rows.append(row | {"component": indicator, "source_unit": row["unit"], "amount": amount,
                               "value": None if amount is None or total is None or total <= 0 else number(amount / total * 100),
                               "unit": "%", "sources": row["sources"] + root["sources"]})
        return ToolResult(rows, "asset_shares")

    @staticmethod
    def generate_chart(evidence, result_id, kind):
        result = evidence.get(result_id)
        if (result is None or result.chart or not result.rows
                or result.method == "change_correlation"
                or any("value" not in row or "feature" in row for row in result.rows)):
            raise ToolError("chart_requires_financial_result")
        if not any(row["value"] is not None for row in result.rows):
            raise ToolError("chart_requires_values")
        if kind == "line" and (result.method or len({row.get("date") for row in result.rows}) < 2):
            raise ToolError("line_requires_timeseries")
        if result.method == "report_change_volatility" and len(result.rows) == 1:
            raise ToolError("chart_requires_series")
        if (not result.method and result.rows[0]["indicator"] == "performance_index"
                and len({row["category"] for row in result.rows}) > 1):
            raise ToolError("index_base_unspecified")
        return ToolResult(result.rows, result.method, kind)
