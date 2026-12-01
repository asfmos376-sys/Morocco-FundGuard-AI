"""Streamlit configuration, preview and local downloads for financial reports."""
from datetime import date, timedelta
from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.copilot_tools import FinancialTools, ToolError
from src.copilot_view import gemini_config
from src.financial_report import (
    KINDS, MEASURES, METHODOLOGY, QUESTIONS, REPORT_INDICATORS, SECTIONS, ReportConfig,
    available_categories, generate_report, phrase,
)
from src.report_exports import chart_series, evidence_json, financial_csv, label, report_pdf
from src.stress_scenarios import LABELS


@st.cache_data(max_entries=4, show_spinner=False)
def _catalog(tables, monthly, frequency):
    return available_categories(FinancialTools(tables, monthly), frequency)


def report_controls(tables, monthly):
    frequency = st.radio("Reporting dataset", ("weekly", "monthly"), horizontal=True, key="financial-report-frequency",
                         format_func=lambda item: "Weekly consolidated reports" if item == "weekly" else "Monthly balance sheets")
    try:
        catalog = _catalog(tables, monthly if frequency == "monthly" else None, frequency)
    except ToolError:
        st.info("This reporting dataset is unavailable.")
        return None
    if not catalog:
        st.info("No reporting categories are available.")
        return None
    language = st.selectbox("Report language", ("en", "fr"), format_func=lambda item: {"en": "English", "fr": "Français"}[item])
    left, right = st.columns(2)
    first = date.fromisoformat(min(start for start, _ in catalog.values()))
    last = date.fromisoformat(max(end for _, end in catalog.values()))
    default_start = max(first, last - timedelta(days=365 if frequency == "monthly" else 90))
    if frequency == "monthly":
        default_start = default_start.replace(day=1)
    start = left.date_input("Reporting start", default_start, min_value=first, max_value=last,
                            key=f"financial-report-start-{frequency}")
    end = right.date_input("Reporting end", last, min_value=first, max_value=last,
                          key=f"financial-report-end-{frequency}")
    monthly_dates_valid = frequency != "monthly" or start.day == end.day == 1
    if not monthly_dates_valid:
        st.info("Use the first day of each month for monthly reports.")
    categories = st.multiselect("Report fund categories", sorted(catalog), default=sorted(catalog)[:2],
                                key=f"financial-report-categories-{frequency}")
    sections = st.multiselect("Analysis sections", list(SECTIONS), default=list(SECTIONS)[:-1],
                              format_func=lambda key: phrase(SECTIONS[key], language), key="financial-report-sections")
    trend = ""
    if "trends" in sections:
        indicators = REPORT_INDICATORS[frequency]
        trend = st.selectbox("Report trend indicator", indicators, format_func=lambda key: phrase(MEASURES[key], language))
    stress = ()
    if "stress" in sections:
        cases = st.session_state.get("stress_studio", {}).get("saved", [])
        kind = "redemption" if frequency == "weekly" else "valuation"
        eligible = [case for case in cases if case.shock_type == kind and case.category in categories
                    and start.isoformat() <= case.baseline_date <= end.isoformat()]
        if not eligible:
            st.info("Confirm a compatible scenario in Scenario Studio to include it in this report.")
        else:
            def case_label(index):
                case = eligible[index]
                details = " · ".join(f"{LABELS[key]} {pct:+g}%" for key, pct in case.shocks)
                return f"{case.category} · {case.baseline_date} · {details}"

            indexes = st.multiselect("Confirmed scenarios", range(len(eligible)), max_selections=4, format_func=case_label)
            stress = tuple(eligible[index] for index in indexes)
    config = ReportConfig(frequency, start.isoformat(), end.isoformat(), tuple(categories), language, tuple(sections), stress, trend)
    enabled = bool(categories and sections and monthly_dates_valid and start <= end)
    if st.button("Generate report", disabled=not enabled, key="financial-report-generate", type="primary"):
        return config
    return None


def show_preview(report):
    st.markdown(f"### {label(report, 'title')}")
    st.caption(f"{label(report, report.config.frequency)} · {report.config.start_date} → {report.config.end_date} "
               f"· {label(report, 'date')} {report.generated_date}")
    st.markdown(f"#### {label(report, 'summary')}")
    st.caption(label(report, "ai" if report.model["narrative"] == "gemini_validated" else "local"))
    for claim in report.claims:
        st.text(f"{phrase(KINDS[claim['kind']], report.config.language)} · {claim['text']} "
                f"[{', '.join(claim['evidence_ids'])}]")
    if not report.claims:
        st.info(label(report, "empty"))
    with st.expander(label(report, "coverage")):
        st.dataframe(pd.DataFrame(report.coverage), hide_index=True)
    for section in report.config.sections:
        with st.expander(phrase(SECTIONS[section], report.config.language)):
            entries = [(key, entry) for key, entry in report.evidence.items() if entry["section"] == section]
            if not entries:
                st.caption(label(report, "empty"))
            for note in (item["text"] for item in report.limitations if item["section"] == section):
                st.caption(note)
            for evidence_id, category, unit, rows in chart_series(report, section):
                figure = go.Figure(go.Scatter(
                    x=[row["date"] for row in rows], y=[row["value"] for row in rows],
                    mode="lines+markers", connectgaps=False,
                ))
                figure.update_xaxes(type="date")
                figure.update_layout(title=escape(category), yaxis_title=escape(unit), height=330)
                st.plotly_chart(figure, width="stretch", key=f"financial-report-chart-{evidence_id}")
            for evidence_id, entry in entries:
                st.text(f"{evidence_id} · {phrase(KINDS[entry['kind']], report.config.language)} · {entry['tool']}")
                frame = pd.DataFrame(entry["rows"]).drop(columns="sources", errors="ignore")
                if not frame.empty:
                    st.dataframe(frame, hide_index=True)
    with st.expander(label(report, "method")):
        for item in METHODOLOGY:
            st.text(phrase(item, report.config.language))
        st.json(report.model)
    with st.expander(label(report, "questions")):
        for item in QUESTIONS:
            st.text(phrase(item, report.config.language))
    with st.expander(label(report, "limits")):
        for item in dict.fromkeys(note["text"] for note in report.limitations):
            st.text(item)
    with st.expander(label(report, "sources")):
        st.dataframe(pd.DataFrame([{"filename": name, "evidence_ids": ", ".join(ids)}
                                   for name, ids in report.source_files().items()]), hide_index=True)
        evidence_id = st.selectbox("Evidence ID", list(report.evidence), key="financial-report-evidence")
        if evidence_id is not None:
            references = [dict(source, row_id=row["row_id"]) for row in report.evidence[evidence_id]["rows"]
                          for source in row.get("sources", [])]
            if references:
                st.dataframe(pd.DataFrame(references).drop_duplicates(), hide_index=True)


def render_financial_report(tables, monthly):
    st.subheader("Financial report generator")
    config = report_controls(tables, monthly)
    if config is not None:
        with st.spinner("Collecting evidence and preparing the report…"):
            try:
                report = generate_report(config, tables, monthly, gemini_config())
                artifacts = (report_pdf(report), financial_csv(report), evidence_json(report))
            except (ValueError, ToolError):
                st.error("Could not generate a validated report for the selected configuration.")
            else:
                st.session_state["financial_report"] = (report, artifacts)
    saved = st.session_state.get("financial_report")
    if saved is None:
        return
    report, artifacts = saved
    show_preview(report)
    options = (("PDF", "pdf", "application/pdf"), ("CSV", "csv", "text/csv"),
               ("JSON evidence", "json", "application/json"))
    for col, (title, extension, mime), data in zip(st.columns(3), options, artifacts, strict=True):
        col.download_button(f"Download {title}", data, file_name=f"fundguard-{report.generated_date}.{extension}",
                            mime=mime, key=f"financial-report-download-{extension}")
