"""Consolidated evidence view using existing weekly and historical detectors."""
import pandas as pd
import plotly.express as px
import streamlit as st

from src.anomalies import ANOMALY, DEFAULT_THRESHOLD, SCORE, STATUS
from src.copilot_tools import FinancialTools, ToolError
from src.data_loader import ASSETS, PROVENANCE
from src.data_quality import inventory
from src.financial_intelligence import BENCHMARKS
from src.historical_anomalies import LABELS
from src.risk_radar import heatmap, radar_grid, score_radar
from src.smartflow import CALCULATED
from src.validation import CATEGORY, DATE


def _show(rows):
    st.dataframe(pd.DataFrame(rows).drop(columns="sources", errors="ignore"), hide_index=True)


def render_risk_command(tables, monthly):
    st.subheader("Risk Command Center")
    if st.button("Open risk monitoring", key="risk-command-open"):
        st.session_state["risk-command-opened"] = True
    if not st.session_state.get("risk-command-opened"):
        return
    mode = st.radio("Risk monitoring basis", ("Weekly", "Monthly") if monthly is not None else ("Weekly",),
                    horizontal=True, key="risk-command-mode")
    frequency = mode.lower()
    registry = FinancialTools(tables, monthly)
    coverage = registry.execute("get_available_categories", {"frequency": frequency}).rows
    categories = [row["category"] for row in coverage if row["scope"] != "aggregate"]
    if not categories:
        st.info("No comparable fund categories are available.")
        return
    preferred = st.session_state.get("workspace-category-focus")
    index = categories.index(preferred) if preferred in categories else 0
    category = st.selectbox("Risk monitoring category", categories, index=index)
    latest = next(row["end_date"] for row in coverage if row["category"] == category)
    case = registry.execute("get_financial_data", {
        "frequency": frequency, "indicator": BENCHMARKS[frequency], "categories": [category], "start_date": latest,
    }).rows[0]
    left, right = st.columns(2)
    left.metric("Latest report", latest)
    right.metric("Net assets" if frequency == "weekly" else "Gross assets",
                 f"{case['value']:,.2f}" if case["value"] is not None else "Unavailable")
    st.caption(f"{category} · {case['unit']}")
    with st.expander("Data quality and observation evidence"):
        _show(inventory(tables, monthly).query("frequency == @frequency").to_dict("records"))
        _show(case["sources"])
    if st.button("Review risk signals", key=f"risk-command-run-{frequency}-{category}"):
        st.session_state["risk-command-reviewed"] = (frequency, category)
    if st.session_state.get("risk-command-reviewed") != (frequency, category):
        return

    if frequency == "weekly":
        assets = tables[ASSETS]
        scores = score_radar(assets, CALCULATED, DEFAULT_THRESHOLD)
        dates = sorted(scores[DATE].unique())[-12:]
        grid = radar_grid(scores, dates[0], dates[-1], categories)
        st.plotly_chart(heatmap(grid, categories), width="stretch")
        flagged = grid.loc[grid[CATEGORY].eq(category) & grid[STATUS].eq(ANOMALY)]
        st.dataframe(flagged[[DATE, SCORE, STATUS, PROVENANCE[2], PROVENANCE[3]]],
                     hide_index=True)
        flows = registry.execute("analyze_capital_flows", {
            "frequency": frequency, "categories": [category], "start_date": latest,
        }).rows
        st.markdown("**Reported flows**")
        _show(flows)
        _show([source for row in flows for source in row["sources"]])
        st.caption("Negative net flow indicates reported net redemptions. The workbook does not specify the measurement interval.")
    else:
        args = {"category": category, "indicator": "actif"}
        try:
            rows = registry.execute("detect_historical_anomalies", args).rows
            eligible = [row for row in rows if row["training_end"] is not None][-24:]
            flags = [row for row in eligible if row["classification"] in LABELS
                     and row["classification"] not in ("unscored", "neither", "partial_no_signal")]
            if eligible:
                frame = pd.DataFrame(eligible)
                frame["classification"] = frame.classification.map(LABELS)
                st.plotly_chart(px.scatter(frame, x="date", y="max_robust_z", color="classification",
                                           labels={"max_robust_z": "Absolute robust Z-score"}), width="stretch")
            if flags:
                last = flags[-1]
                evidence = registry.execute("get_anomaly_evidence", args | {"date": last["date"]})
                st.markdown("**Latest flagged month and feature evidence**")
                _show(evidence.rows)
                with st.expander("Anomaly workbook references"):
                    _show(evidence.sources)
            else:
                st.info("No flagged months in the displayed scoring window.")
            concentration = registry.execute("analyze_portfolio_concentration", {
                "frequency": frequency, "category": category, "date": latest,
            })
            st.markdown("**Asset bucket concentration**")
            _show(concentration.rows)
            _show(concentration.tables["Composition"])
        except ToolError as error:
            st.info(f"Some monthly evidence is unavailable ({error.code}).")
    state = st.session_state.get("stress_studio", {})
    if state.get("last") is not None:
        _, results = state["last"]
        expected = "redemption" if frequency == "weekly" else "valuation"
        relevant = [item for item in results if item["category"] == category and item["shock_type"] == expected]
        if relevant:
            st.markdown("**Confirmed hypothetical scenarios**")
            _show([{key: row[key] for key in ("baseline_date", "portfolio_before", "portfolio_after", "unit")}
                   for row in relevant])
    st.caption("Use the source rows to review any signal, then compare the same category in Market Intelligence. "
               "Statistical signals do not establish wrongdoing.")
