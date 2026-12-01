"""Convert archived anomaly outputs into validated FundCopilot evidence."""
import json

from src.copilot_tools import ToolError, ToolResult
from src.historical_anomalies import (
    AnomalyDataError, analyze, classifications, model_summary, window_sources,
)


def run_anomaly_tool(name, category, indicator, sensitivity="medium", date=None,
                     start_date=None, end_date=None):
    try:
        analysis = analyze(category, indicator)
    except AnomalyDataError as exc:
        raise ToolError(str(exc)) from exc
    scores = classifications(analysis.scores, sensitivity)
    if date is not None:
        start_date = end_date = date
    start = start_date or scores.index.min().strftime("%Y-%m-%d")
    end = end_date or scores.index.max().strftime("%Y-%m-%d")
    if start > end:
        raise ToolError("date_order")
    scores = scores.loc[start:end]
    if scores.empty:
        raise ToolError("no_reports_in_range")
    start, end = (stamp.strftime("%Y-%m-%d") for stamp in (scores.index.min(), scores.index.max()))
    provenance = window_sources(analysis, start, end)
    sources = json.loads(provenance.to_json(orient="records", date_format="iso"))
    metadata = {"category": category, "indicator": indicator, "frequency": "monthly",
                "sensitivity": sensitivity, "training_vintage": analysis.archive_vintage,
                "evaluation_vintage": analysis.evaluation_vintage}
    if name == "compare_detection_models":
        return ToolResult([metadata | model_summary(scores) | {
            "start_date": start, "end_date": end, "unit": "months", "sources": sources,
        }], "anomaly_agreement")

    fields = ["classification", "statistical", "isolation", "max_robust_z", "isolation_tail",
              "training_start", "training_end", "amount"]
    table = scores[fields].reset_index()
    if name == "get_anomaly_evidence":
        table = table.merge(analysis.evidence, on="date", how="left")
    else:
        table["unit"] = "MDH"
    table["date"] = table.date.dt.strftime("%Y-%m-%d")
    rows = json.loads(table.to_json(orient="records", date_format="iso"))
    # Keep one shared provenance list while each record remains identifiable by report month.
    rows = [metadata | row for row in rows]
    rows[0]["sources"] = sources
    return ToolResult(rows, "historical_anomaly")
