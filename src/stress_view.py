"""Scenario Studio's exposure and liquidity stress workflow."""
from math import fsum
import json

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.copilot_view import gemini_config
from src.premium_ui import kpi_cards
from src.stress_gemini import propose
from src.stress_scenarios import (
    ASSUMPTIONS, DISCLAIMER, EXPOSURES, LABELS, LIMITATIONS, StressError, StressRequest,
    effective_change, execute_request, options, prepare_request, request_preview, same_basis, scenario_payload,
)

EXAMPLE = "For Actions in August 2026, reduce equity values by 15% and debt security values by 5%."


def manual_input(tables, monthly):
    kind = st.radio("Stress type", ("valuation", "redemption"), horizontal=True,
                    format_func=lambda item: "Direct valuation shock" if item == "valuation" else "Redemption cash demand")
    catalog = options(tables, monthly, kind)
    if not catalog:
        st.info("No compatible monthly exposure dataset is available.")
        return None
    left, right = st.columns(2)
    category = left.selectbox("Stress category", sorted(catalog), key="stress-category")
    day = right.selectbox("Baseline report date", catalog[category][::-1], key="stress-baseline")
    if kind == "valuation":
        keys = st.multiselect("Exposures", list(EXPOSURES), default=["equity"], format_func=LABELS.get)
        shocks = {key: float(st.slider(f"{LABELS[key]} valuation shock (%)", -100, 100, -10, key=f"stress-{key}"))
                  for key in keys}
    else:
        shocks = {"net_assets": float(st.slider("Net assets redeemed (%)", 0, 100, 10))}
    if st.button("Review manual scenario", disabled=not shocks):
        payload = scenario_payload(category, day, kind, shocks)
        return prepare_request("simulate_financial_shock", payload, tables, monthly)
    return None


def _money(amount):
    return f"{amount:,.2f}" if amount is not None else "Unavailable"


def show_single(result):
    redemption = result["shock_type"] == "redemption"
    scope = "Weekly net assets" if redemption else "Monthly gross assets"
    st.caption(f"{result['category']} · {result['baseline_date']} · {scope} · {result['unit']}")
    kpi_cards([
        ("Reported baseline", _money(result["portfolio_before"]), scope),
        ("Hypothetical cash demand" if redemption else "Hypothetical exposure impact",
         _money(effective_change(result)), result["unit"]),
        ("After hypothetical payout" if redemption else "Hypothetical gross assets",
         _money(result["portfolio_after"]), scope),
    ])
    legs = pd.DataFrame(result["exposures"])
    legs.financial_indicator = legs.financial_indicator.map(LABELS)
    st.dataframe(legs, hide_index=True)
    if result["portfolio_before"] is None:
        st.info("A compatible gross asset total could not be reconciled. The chart covers selected exposures.")
        start = fsum(legs.before)
        end = fsum(legs.after)
        title = "Selected exposures"
    else:
        start, end = result["portfolio_before"], result["portfolio_after"]
        title = "Net assets and hypothetical cash payout" if redemption else "Gross asset valuation bridge"
    labels = ["Reported", *legs.financial_indicator, "Hypothetical"]
    chart = go.Figure(go.Waterfall(
        x=labels, y=[start, *legs.change, end], measure=["absolute", *(["relative"] * len(legs)), "total"],
    ))
    chart.update_layout(title=title, yaxis_title=result["unit"])
    st.plotly_chart(chart, width="stretch", key="stress-waterfall")
    with st.expander("Financial assumptions and workbook evidence"):
        for assumption in result["assumptions"]:
            st.write(ASSUMPTIONS[assumption])
        st.caption(result["limitation"])
        st.dataframe(pd.DataFrame(result["sources"]), hide_index=True)


def show_multiple(results, *, sensitivity=False):
    frame = pd.DataFrame([{
        "Scenario": index,
        "Shock (%)": result.get("sensitivity_percentage"),
        "Parameters": ", ".join(f"{LABELS[leg['financial_indicator']]} {leg['shock_percentage']:+g}%"
                                for leg in result["exposures"]),
        "Baseline": result["portfolio_before"], "Hypothetical balance": result["portfolio_after"],
        "Cash demand" if result["shock_type"] == "redemption" else "Valuation impact": effective_change(result),
    } for index, result in enumerate(results, start=1)])
    x = "Shock (%)" if sensitivity else "Scenario"
    impact = frame.columns[-1]
    chart_data = frame if sensitivity else frame.assign(Scenario=frame.Scenario.astype(str))
    if sensitivity:
        chart = px.line(chart_data, x=x, y=impact, markers=True)
    else:
        frame = frame.drop(columns="Shock (%)")
        chart = px.bar(chart_data, x=x, y=impact)
    chart.update_yaxes(title=f"{impact} ({results[0]['unit']})")
    st.plotly_chart(chart, width="stretch", key="stress-multiple")
    st.dataframe(frame, hide_index=True)
    st.caption(results[0]["limitation"])
    with st.expander("Comparison or sensitivity source evidence"):
        for assumption in results[0]["assumptions"]:
            st.write(ASSUMPTIONS[assumption])
        sources = pd.DataFrame([item for result in results for item in result["sources"]]).drop_duplicates()
        st.dataframe(sources, hide_index=True)


def _manual_sensitivity(case):
    key = st.selectbox("Exposure to vary", list(dict(case.shocks)), format_func=LABELS.get)
    lower = 0 if case.shock_type == "redemption" else -100
    bounds = (0, 20) if lower == 0 else (-20, 0)
    start, end = st.slider("Sensitivity range (%)", lower, 100, bounds)
    if st.button("Run sensitivity", disabled=start == end):
        points = tuple(start + index * (end - start) / 4 for index in range(5))
        return StressRequest("calculate_sensitivity", (case,), key, points)
    return None


def render_stress_tests(tables, monthly):
    st.divider()
    st.subheader("Hypothetical stress tests")
    st.caption(DISCLAIMER)
    work = st.session_state.setdefault("stress_studio", {"pending": None, "last": None, "saved": []})
    automatic, manual = st.tabs(["Describe a shock", "Manual controls"])
    with automatic:
        config = gemini_config()
        question = st.text_area("Describe a hypothetical scenario", placeholder=EXAMPLE, max_chars=750)
        if not config.enabled:
            st.caption("Manual controls are available without Gemini.")
        if st.button("Interpret scenario", disabled=not question.strip() or not config.enabled):
            work["pending"] = None
            try:
                with st.spinner("Interpreting scenario…"):
                    work["pending"] = propose(question, tables, monthly, config)
            except StressError as error:
                st.warning(str(error))
    with manual:
        try:
            request = manual_input(tables, monthly)
            if request is not None:
                work["pending"] = request
        except StressError as error:
            st.warning(str(error))
    pending = work["pending"]
    if pending is not None:
        st.markdown("**Review scenario parameters**")
        st.dataframe(pd.DataFrame(request_preview(pending)), hide_index=True)
        case = pending.scenarios[0]
        st.caption(LIMITATIONS[case.shock_type])
        for item in case.assumptions:
            st.write(ASSUMPTIONS[item])
        if pending.name == "simulate_financial_shock":
            with st.expander("Edit proposal"):
                catalog = options(tables, monthly, case.shock_type)
                categories = sorted(catalog)
                if case.category in categories:
                    category = st.selectbox("Proposed category", categories, index=categories.index(case.category))
                    dates = catalog[category][::-1]
                    date = st.selectbox("Proposed baseline", dates,
                                        index=dates.index(case.baseline_date) if case.baseline_date in dates else 0)
                    amounts = {
                        key: st.number_input(f"{LABELS[key]} proposed shock (%)",
                                             min_value=0.0 if case.shock_type == "redemption" else -100.0,
                                             max_value=100.0, value=pct, key=f"stress-edit-{key}-{pct}")
                        for key, pct in case.shocks
                    }
                    if st.button("Review edited proposal"):
                        payload = scenario_payload(category, date, case.shock_type, amounts)
                        work["pending"] = prepare_request(pending.name, payload, tables, monthly)
                        st.rerun()
        confirm, discard = st.columns(2)
        if discard.button("Discard proposal"):
            work["pending"] = None
            st.rerun()
        if confirm.button("Confirm and run stress test", type="primary"):
            try:
                results = execute_request(pending, tables, monthly)
                work["last"] = (pending, results)
                if len(results) == 1:
                    work["saved"] = (work["saved"] + list(pending.scenarios))[-8:]
                work["pending"] = None
                st.rerun()
            except StressError as error:
                st.warning(str(error))
    saved = work["saved"]
    request = None
    if saved:
        with st.expander("Compare confirmed scenarios or vary an exposure"):
            positions = list(range(len(saved)))

            def saved_label(index):
                case = saved[index]
                shocks = ", ".join(f"{LABELS[key]} {pct:+g}%" for key, pct in case.shocks)
                return f"{index + 1}. {case.category} · {case.baseline_date} · {shocks}"

            selected = st.selectbox("Confirmed scenario for sensitivity", positions, index=len(saved) - 1,
                                    format_func=saved_label)
            request = _manual_sensitivity(saved[selected])
            checked = st.multiselect("Confirmed scenarios to compare", positions, format_func=saved_label,
                                     max_selections=4)
            if st.button("Compare confirmed scenarios", disabled=len(checked) < 2):
                cases = tuple(saved[index] for index in checked)
                try:
                    same_basis(cases)
                    request = StressRequest("compare_stress_scenarios", cases)
                except StressError as error:
                    st.warning(str(error))
    if request is not None:
        try:
            work["last"] = (request, execute_request(request, tables, monthly))
        except StressError as error:
            st.warning(str(error))
    if work["last"] is not None:
        confirmed, results = work["last"]
        st.markdown("**Hypothetical results**")
        if len(results) == 1:
            show_single(results[0])
        else:
            show_multiple(results, sensitivity=bool(confirmed.varying_indicator))
        st.download_button("Download hypothetical results", json.dumps(results, ensure_ascii=False, allow_nan=False),
                           file_name="opcvm-stress-results.json", mime="application/json")
