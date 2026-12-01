"""FundCopilot chat and its local evidence, charts, and downloads."""
from dataclasses import asdict
from html import escape
import json
import os

import pandas as pd
import plotly.express as px
import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

from src.copilot_agent import AgentResponse, confirm_stress, respond
from src.copilot_gemini import DEFAULT_MODEL, GeminiConfig
from src.copilot_tools import load_monthly
from src.validation import DATE
from src.gemini_budget import GeminiBudget
from src.stress_scenarios import ASSUMPTIONS, DISCLAIMER, LIMITATIONS, request_preview

EXAMPLES = (
    ("Latest net assets", "What are the latest net assets by category?"),
    ("Historical growth", "Show monthly gross assets growth for Actions from 2025-08 to 2026-08 and chart it."),
    ("Asset composition", "Quelle est la composition mensuelle des actifs des Obligations en 2026-08 ?"),
    ("Data coverage", "ما هي تغطية التقارير الشهرية؟"),
)
METHODS = {
    "endpoint_growth": "Endpoint percentage change from the starting value",
    "report_change_volatility": "Sample standard deviation of consecutive report changes, unannualized. "
                                "Only changes in the performance index describe index returns.",
    "asset_shares": "Immediate asset components divided by the published total",
    "published_asset_shares": "Published shares of the weekly market portfolio",
    "historical_anomaly": "Retrospective monthly signals compared with the older training archive.",
    "anomaly_agreement": "Agreement summary uses months where both methods returned a score.",
    "stress_simulation": DISCLAIMER,
    "net_assets_market_share": "Category net assets divided by the same weekly report’s published TOTAL.",
    "reported_capital_flows": "Net flows subtract redemptions from subscriptions per report. "
                              "The source interval is unspecified, so cumulative flows are withheld.",
    "indexed_history": "Indexed to the first usable value in the requested period. Changes use calendar-aligned reports.",
    "asset_bucket_concentration": "HHI measures concentration across published asset buckets, with no issuer-level inference.",
    "grounded_report": "Verified report summary. The Financial Reports tab can export a PDF.",
    "change_correlation": "Paired percentage changes use common start and end dates. Correlation does not establish causation.",
}


def gemini_config():
    def value(name, default=""):
        environment = os.getenv(name)
        if environment is not None:
            return environment
        try:
            return str(st.secrets.get(name, default))
        except (StreamlitSecretNotFoundError, OSError):
            return default

    return GeminiConfig(
        key=value("GEMINI_API_KEY").strip(), model=value("GEMINI_MODEL", DEFAULT_MODEL).strip(),
        free_tier_confirmed=value("GEMINI_FREE_TIER_CONFIRMED").strip().lower() in {"true", "1"},
        budget=st.session_state.setdefault("fundguard-gemini-budget", GeminiBudget()),
    )


def show_chart(frame, kind, key):
    data = frame.copy()
    label = "component" if "component" in data else "category"
    data[label] = data[label].map(escape)
    if kind == "line":
        data["date"] = pd.to_datetime(data["date"], format="%Y-%m-%d")
        figure = px.line(data, x="date", y="value", color=label, markers=True)
    elif "date" in data and data["date"].nunique() > 1:
        figure = px.bar(data, x="date", y="value", color=label, barmode="group")
    else:
        figure = px.bar(data, x=label, y="value")
    figure.update_yaxes(title_text=escape(data["unit"].iloc[0]))
    st.plotly_chart(figure, width="stretch", key=key)


def show_agent_results(response, turn):
    for result_id, result in response.results.items():
        step = next(step for step in response.steps if step.get("result_id") == result_id)
        st.text(f"{result_id} · {step['tool'].replace('_', ' ')}")
        if result.method and not result.chart:
            st.caption(METHODS[result.method])
        frame = pd.DataFrame(result.rows).drop(columns="sources", errors="ignore")
        if result.chart:
            show_chart(frame, result.chart, f"fundcopilot-chart-{turn}-{result_id}")
        elif not frame.empty:
            st.dataframe(frame, hide_index=True)
        for caption, rows in result.tables.items():
            with st.expander(caption):
                st.dataframe(pd.DataFrame(rows).drop(columns="sources", errors="ignore"), hide_index=True)
    if response.steps:
        with st.expander("Tool execution steps"):
            st.dataframe(pd.DataFrame(response.steps), hide_index=True)
    if response.results:
        with st.expander("Source evidence"):
            for result_id, result in response.results.items():
                if result.sources and not result.chart:
                    st.text(result_id)
                    st.dataframe(pd.DataFrame(result.sources), hide_index=True)
        st.download_button(
            "Download analysis (JSON)", json.dumps(asdict(response), ensure_ascii=False, allow_nan=False, indent=2),
            file_name="fundcopilot-analysis.json", mime="application/json", key=f"fundcopilot-download-{turn}",
        )


def show_legacy_results(response, turn):
    if response.source:
        st.caption(
            f"Source · {response.source} | Reports · {', '.join(response.reports)} | "
            f"Category · {', '.join(response.categories)} | Metric · {response.metric} | Unit · {response.unit}"
        )
    if response.evidence is not None and not response.evidence.empty:
        with st.expander("Source evidence"):
            st.dataframe(response.evidence, hide_index=True,
                         column_config={DATE: st.column_config.DateColumn("Report date", format="YYYY-MM-DD")})
        st.download_button(
            "Download analysis (JSON)", response.evidence.to_json(orient="records", date_format="iso"),
            file_name="fundcopilot-analysis.json", mime="application/json", key=f"fundcopilot-download-{turn}",
        )


def show_answer(response, mode, turn, tables):
    with st.chat_message("assistant"):
        st.write(response.answer)
        if response.limitation:
            st.caption(response.limitation)
        if isinstance(response, AgentResponse):
            if response.pending_stress:
                st.caption(DISCLAIMER)
                for request in response.pending_stress:
                    st.dataframe(pd.DataFrame(request_preview(request)), hide_index=True)
                    st.caption(LIMITATIONS[request.scenarios[0].shock_type])
                    for assumption in request.scenarios[0].assumptions:
                        st.write(ASSUMPTIONS[assumption])
                if st.button("Confirm and run Copilot stress test", key=f"copilot-stress-{turn}"):
                    confirm_stress(response, tables, load_monthly())
                    st.rerun()
            show_agent_results(response, turn)
            if response.legacy is not None:
                show_legacy_results(response.legacy, turn)
        else:
            show_legacy_results(response, turn)
        st.caption(mode)


def render_fundcopilot(tables):
    st.subheader("FundCopilot")
    st.caption("Explore weekly OPCVM reports, monthly balance sheets, and SmartFlow alerts in French, English, Arabic or Darija.")
    config = gemini_config()
    history = st.session_state.setdefault("fundcopilot_history", [])
    selected = None
    for column, (label, example) in zip(st.columns(len(EXAMPLES)), EXAMPLES):
        if column.button(label, key=f"copilot-example-{label}", width="stretch"):
            selected = example
    for turn, (question, response, mode) in enumerate(history):
        with st.chat_message("user"):
            st.text(question)
        show_answer(response, mode, turn, tables)

    question = st.chat_input(
        "Ask about a financial indicator, reporting period or SmartFlow alert", key="fundcopilot_input", max_chars=750,
    ) or selected
    if question:
        with st.chat_message("user"):
            st.text(question)
        with st.spinner("Collecting report evidence…"):
            response, mode = respond(question, tables, load_monthly(), config,
                                     previous=tuple(item[0] for item in history[-2:]))
        turn = len(history)
        history.append((question, response, mode))
        del history[:-12]
        show_answer(response, mode, turn, tables)
