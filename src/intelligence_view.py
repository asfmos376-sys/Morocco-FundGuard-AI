"""Shared Market Intelligence views powered by FundCopilot tools."""
import json

import pandas as pd
import plotly.express as px
import streamlit as st

from src.copilot_tools import FinancialTools, ToolError
from src.financial_intelligence import AGGREGATES, BENCHMARKS


def _frame(rows):
    return pd.DataFrame(rows).drop(columns="sources", errors="ignore")


def _evidence(result, key):
    with st.expander("Source evidence"):
        st.dataframe(pd.DataFrame(result.sources), hide_index=True)
    st.download_button("Download analysis and sources", json.dumps({
        "method": result.method, "rows": result.rows, "tables": result.tables,
    }, ensure_ascii=False, allow_nan=False), file_name=f"{key}.json",
        mime="application/json", key=f"download-market-{key}")


def _history(result):
    frame = _frame(result.rows)
    metric = st.radio("Historical chart measure", ("Reported value", "Index (base 100)",
                      "Change per report (%)", "Year-over-year change (%)"), horizontal=True)
    key = {"Reported value": "value", "Index (base 100)": "indexed",
           "Change per report (%)": "period_growth_pct", "Year-over-year change (%)": "yoy_growth_pct"}[metric]
    if frame[key].notna().any():
        chart = px.line(frame, x="date", y=key, markers=True, labels={key: metric})
        chart.update_xaxes(type="date")
        chart.update_traces(connectgaps=False)
        st.plotly_chart(chart, width="stretch")
    else:
        st.info("No observations support this measure in the selected period.")
    extrema = result.tables["Extrema"]
    if extrema:
        for column, row in zip(st.columns(len(extrema)), extrema, strict=True):
            column.metric(row["extremum"].title(), f"{row['value']:,.2f}", help=f"{row['date']} · {row['unit']}")
    st.caption("Monthly year-over-year change requires both calendar-month observations inside the selected period.")
    st.dataframe(frame, hide_index=True)


def _portfolio(result, previous=None):
    row = result.rows[0]
    hhi = row["value"]
    st.metric("Asset bucket HHI", f"{hhi:.3f}" if hhi is not None else "Unavailable",
              help="Based on reconciled immediate asset groups.")
    frame = _frame(result.tables["Composition"])
    if previous is not None:
        past = _frame(previous.tables["Composition"])[["component", "value"]].rename(columns={"value": "prior_share"})
        frame = frame.merge(past, on="component", how="left", validate="one_to_one")
        frame["share_change_pp"] = frame.value - frame.prior_share
    if frame.value.notna().any():
        st.plotly_chart(px.bar(frame, x="value", y="component", orientation="h", labels={"value": "Share (%)"}),
                        width="stretch")
    st.caption("Concentration describes asset groups. Differences in published asset classifications can limit comparisons.")
    st.dataframe(frame, hide_index=True)


def _flows(result):
    frame = _frame(result.rows)
    day = frame.loc[frame[["subscriptions", "redemptions", "value"]].notna().any(axis=1), "date"].max()
    if isinstance(day, str):
        latest = frame.loc[frame.date.eq(day)]
        chart = px.bar(latest, x="category", y=["subscriptions", "redemptions", "value"], barmode="group",
                       labels={"value": "Reported amount", "variable": "Measure"}, title=day)
        chart.for_each_trace(lambda trace: trace.update(name="Net flows" if trace.name == "value" else trace.name))
        st.plotly_chart(chart, width="stretch")
    else:
        st.info("No flow observations are available in this period.")
    st.caption("Amounts are presented per report because the underlying measurement interval is unspecified. "
               "Cumulative flows are unavailable.")
    st.dataframe(frame.rename(columns={"value": "net_flow"}), hide_index=True)


def _correlations(result, categories):
    lookup = {}
    for row in result.rows:
        a, b = row["category"], row["comparison_category"]
        lookup[a, b] = lookup[b, a] = row
    matrix = [[lookup[a, b]["value"] for b in categories] for a in categories]
    counts = [[lookup[a, b]["sample_count"] for b in categories] for a in categories]
    heatmap = px.imshow(matrix, x=categories, y=categories, zmin=-1, zmax=1, aspect="auto",
                        color_continuous_scale="RdBu_r", labels={"color": "Correlation"})
    heatmap.update_traces(customdata=counts, hovertemplate="%{y} · %{x}<br>r=%{z:.3f}<br>n=%{customdata}<extra></extra>")
    st.plotly_chart(heatmap, width="stretch")
    points = _frame(result.tables["Paired changes"])
    if not points.empty:
        pairs = list(points[["category", "comparison_category"]].drop_duplicates().itertuples(index=False, name=None))
        left, right = st.selectbox("Inspect category pair", pairs, format_func=lambda pair: " · ".join(pair))
        points = points.loc[points.category.eq(left) & points.comparison_category.eq(right)]
        st.plotly_chart(px.scatter(points, x="left_change_pct", y="right_change_pct", hover_name="date",
                                    labels={"left_change_pct": f"{left} (%)", "right_change_pct": f"{right} (%)"}),
                        width="stretch")
        rolling = _frame(result.tables["Rolling correlation"])
        if not rolling.empty:
            rolling = rolling.loc[rolling.category.eq(left) & rolling.comparison_category.eq(right)]
            st.plotly_chart(px.line(rolling, x="date", y="value", labels={"value": "Rolling correlation"}),
                            width="stretch")
    st.dataframe(_frame(result.rows), hide_index=True)
    st.caption("Each pair uses common report intervals and at least six usable changes. Correlation does not establish causation.")


def render_market_intelligence(tables, monthly):
    st.subheader("Market Intelligence")
    selected = st.radio("Financial analysis", ("Choose an analysis", "Historical trends", "Portfolio exposure",
                        "Capital flows", "Correlations"), horizontal=True, key="market-intelligence-analysis")
    if selected == "Choose an analysis":
        return
    tools = FinancialTools(tables, monthly)
    frequency = "weekly" if selected == "Capital flows" else st.radio(
        "Intelligence dataset", ("monthly", "weekly") if monthly is not None else ("weekly",), horizontal=True,
    )
    coverage = tools.execute("get_available_categories", {"frequency": frequency}).rows
    catalog = {row["category"]: row for row in coverage}
    eligible = list(catalog)
    if selected == "Portfolio exposure" and frequency == "weekly":
        eligible = [AGGREGATES[frequency]]
    if selected in ("Capital flows", "Correlations"):
        subgroups = [name for name in eligible if name != AGGREGATES[frequency]]
        categories = st.multiselect("Intelligence categories", subgroups, default=subgroups[:2], max_selections=4)
        if not categories or (selected == "Correlations" and len(categories) < 2):
            st.info("Choose the categories for this analysis.")
            return
    else:
        preferred = st.session_state.get("workspace-category-focus")
        index = eligible.index(preferred) if preferred in eligible else 0
        categories = [st.selectbox("Intelligence category", eligible, index=index)]
    first = min(catalog[name]["start_date"] for name in categories)
    last = max(catalog[name]["end_date"] for name in categories)
    month_range = sorted(set(monthly.loc[monthly.category.isin(categories), "date"])) if frequency == "monthly" else []
    if not month_range:
        month_range = sorted(tables["Actif_Net_OPCVM"]["Date"].dt.strftime("%Y-%m-%d").unique())
    choices = [item for item in month_range if first <= item <= last]
    scope = {"frequency": frequency}
    try:
        if selected == "Portfolio exposure":
            days = st.select_slider("Exposure report comparison", options=choices, value=(choices[0], choices[-1]))
            result = tools.execute("analyze_portfolio_concentration", scope | {"category": categories[0], "date": days[-1]})
            prior = tools.execute("analyze_portfolio_concentration", scope | {"category": categories[0], "date": days[0]})
            _portfolio(result, prior)
            result.tables["Prior composition"] = prior.tables["Composition"]
            _evidence(result, "exposure")
            return
        quarters = 24 if frequency == "monthly" else 12
        days = st.select_slider("Intelligence reporting period", options=choices,
                                value=(choices[max(0, len(choices) - quarters)], choices[-1]))
        window = scope | {"categories": categories, "start_date": days[0], "end_date": days[-1]}
        if selected == "Capital flows":
            result = tools.execute("analyze_capital_flows", window)
            _flows(result)
        elif selected == "Historical trends":
            available = tools.execute("get_available_indicators", scope | {"category": categories[0]}).rows
            names = [row["indicator"] for row in available]
            indicator = st.selectbox("Intelligence indicator", names, index=names.index(BENCHMARKS[frequency]))
            result = tools.execute("analyze_historical_trend", window | {"indicator": indicator})
            _history(result)
        else:
            method = st.radio("Correlation method", ("pearson", "spearman"), horizontal=True)
            rolling = st.selectbox("Rolling reports", ("6", "12", "24"), index=1)
            result = tools.execute("calculate_correlations", window | {
                "indicator": BENCHMARKS[frequency], "method": method, "rolling_window": rolling,
            })
            _correlations(result, categories)
        _evidence(result, selected.replace(" ", "-").lower())
    except ToolError as error:
        st.info(f"This analysis is unavailable for the selected scope ({error.code}).")
