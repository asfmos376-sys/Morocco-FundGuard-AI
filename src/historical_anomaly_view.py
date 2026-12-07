"""Independent Streamlit dashboard for the monthly anomaly detector."""
import json

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.presentation import table as display_table

from src.branding import french_ui, translate as tr

from src.copilot_tools import load_monthly
from src.connected_view import render_coverage
from src.dataset_status import monthly_status
from src.detection_coverage import monthly_audit
from src.workspace_design import CRITICAL, CYAN, EMERALD, WARNING, style_financial_chart
from src.historical_anomalies import (
    LABELS, MIN_SAMPLES, SENSITIVITY, WINDOW, AnomalyDataError, analyze, classifications, model_summary,
    synthetic_evaluation, window_sources,
)

COLORS = {
    "agreement": CRITICAL, "statistical_only": WARNING, "isolation_only": CYAN,
    "statistical_unconfirmed": WARNING, "isolation_unconfirmed": CYAN,
}


def render_historical_anomalies():
    french = french_ui()
    st.subheader(tr("Historical anomaly detection", "Détection des anomalies historiques"))
    st.caption(tr("Monthly OPCVM balance sheets · model signals for review", "Bilans mensuels des OPCVM · signaux statistiques à examiner"))
    monthly = load_monthly()
    if monthly is None:
        st.info(tr("The canonical monthly dataset is unavailable.", "Le jeu de données mensuel de référence est indisponible."))
        return

    category = st.selectbox(tr("Fund category", "Catégorie d’OPCVM"), sorted(monthly.category.unique()), key="historical-anomaly-category")
    indicators = sorted(monthly.loc[monthly.category.eq(category), "indicator"].unique())
    with st.form("historical-anomaly-run"):
        indicator = st.selectbox(tr("Indicator path", "Indicateur détaillé"), indicators)
        submitted = st.form_submit_button(tr("Analyze monthly history", "Analyser l’historique mensuel"))
    if submitted:
        st.session_state["historical_anomaly_selection"] = (category, indicator)
    selection = st.session_state.get("historical_anomaly_selection")
    if selection is None or selection[0] != category:
        return

    try:
        with st.spinner(tr("Scoring the selected history…", "Calcul des scores sur l’historique sélectionné…")):
            analysis = analyze(*selection)
    except AnomalyDataError as exc:
        st.warning(tr(f"Historical anomaly analysis unavailable ({exc}).",
                      "La détection historique des anomalies est indisponible pour ce périmètre."))
        return

    sensitivity = st.select_slider(tr("Detection sensitivity", "Sensibilité de la détection"), list(SENSITIVITY), value="medium",
                                   format_func=lambda value: {"low": "Faible", "medium": "Moyenne", "high": "Élevée"}.get(value, value) if french else value)
    scores = classifications(analysis.scores, sensitivity)
    dates = scores.index.strftime("%Y-%m-%d").tolist()
    start, end = st.select_slider(tr("Anomaly reporting months", "Mois de l’analyse des anomalies"), options=dates, value=(dates[0], dates[-1]),
                                  key=f"historical-anomaly-period-{analysis.category}-{analysis.indicator}",
                                  format_func=lambda value: pd.Timestamp(value).strftime("%m/%Y") if french else value)
    scores = scores.loc[start:end]
    selected_evidence = analysis.evidence.loc[analysis.evidence.date.between(start, end)]
    sources = window_sources(analysis, start, end)
    audit = monthly_audit(scores, selected_evidence, sources, analysis.category, analysis.indicator,
                          sensitivity, monthly_status(monthly)["version"])
    render_coverage(audit, len(analysis.scores),
                    f"Fenêtre maximale : {WINDOW} mois de l’archive antérieure à la cible. "
                    f"Minimum d’apprentissage : {MIN_SAMPLES} observations. "
                    "L’éligibilité indique qu’une fenêtre d’archive existe. Le CSV donne les seuils par méthode.", "monthly")
    st.text(f"{analysis.category} · {analysis.indicator}")
    st.caption(
        f"Training uses the {analysis.archive_vintage} archive for later report months. "
        f"Target features use the {analysis.evaluation_vintage} edition for retrospective review. "
        "Agreement indicates that both detectors flagged the month."
    )
    chart = go.Figure(go.Scatter(x=scores.index, y=scores.amount, name=tr("Published balance", "Montant publié"), mode="lines",
                                    line={"color": EMERALD}))
    for code, color in COLORS.items():
        flagged = scores.loc[scores.classification.eq(code)]
        if not flagged.empty:
            chart.add_scatter(x=flagged.index, y=flagged.amount, name=LABELS[code], mode="markers",
                              marker={"color": color, "size": 9})
    chart.update_yaxes(title=tr("Balance (MDH)", "Montant (MDH)"))
    chart.update_xaxes(title=tr("Report month", "Mois du rapport"))
    st.plotly_chart(style_financial_chart(chart), width="stretch", theme=None)

    evaluated = scores.index[scores.training_end.notna()]
    if len(evaluated):
        heatmap = analysis.evidence.loc[analysis.evidence.date.isin(evaluated)]
        heatmap = heatmap.pivot(index="feature", columns="date", values="robust_z")
        heatmap.columns = heatmap.columns.strftime("%Y-%m")
        st.plotly_chart(px.imshow(heatmap, aspect="auto", color_continuous_scale="RdBu_r",
                                  color_continuous_midpoint=0, labels={"color": tr("Robust Z-score", "Score Z robuste")},
                                  title=tr("Monthly feature deviations from the training archive", "Écarts mensuels par rapport à l’archive d’apprentissage")), width="stretch")

    summary = model_summary(scores)
    counts = pd.DataFrame({"classification": [LABELS[key] for key in
                           ("agreement", "statistical_only", "isolation_only", "neither")],
                           "months": [summary[key] for key in
                           ("both_signals", "statistical_only", "isolation_only", "neither")]})
    st.plotly_chart(px.bar(counts, x="classification", y="months", title=tr("Agreement on jointly scored months", "Concordance sur les mois évalués par les deux méthodes")),
                    width="stretch")
    st.caption(f"{summary['jointly_scored']} of {summary['months']} months scored by both methods. "
               "Isolation Forest sensitivity uses the rank against its archive training scores.")

    flagged_dates = scores.index[scores.classification.isin(COLORS)]
    if len(flagged_dates):
        month = st.selectbox(tr("Inspect flagged month", "Examiner un mois signalé"), flagged_dates[::-1], format_func=lambda date: date.strftime("%m/%Y" if french else "%Y-%m"))
        st.text(LABELS[scores.at[month, "classification"]])
        st.caption("Compare each observed feature with its archive median and MAD. "
                   "The Forest input column identifies features supplied to the model.")
        evidence = analysis.evidence.loc[analysis.evidence.date.eq(month)].drop(columns="date")
        ranked = evidence.robust_z.abs().dropna().nlargest(2).index
        for row in evidence.loc[ranked].itertuples():
            feature = row.feature.replace("_", " ").capitalize()
            st.text(f"{feature} · {row.value:.3g} {row.unit} · archive median {row.prior_median:.3g} "
                    f"{row.unit} · robust Z {row.robust_z:+.2f}")
        display_table(evidence, hide_index=True)
        with st.expander(tr("Workbook and cell evidence", "Classeur et cellules sources")):
            display_table(window_sources(analysis, month, month), hide_index=True)
    else:
        st.info(tr("There are no flags at this sensitivity.", "Aucun signal à ce niveau de sensibilité."))

    artifact = {
        "category": analysis.category, "indicator": analysis.indicator, "sensitivity": sensitivity,
        "scope": "retrospective model signals", "training_vintage": analysis.archive_vintage,
        "evaluation_vintage": analysis.evaluation_vintage,
        "observations": json.loads(scores.reset_index().to_json(orient="records", date_format="iso")),
        "features": json.loads(selected_evidence.to_json(orient="records", date_format="iso")),
        "sources": json.loads(sources.to_json(orient="records", date_format="iso")),
    }
    st.download_button(tr("Download anomaly evidence", "Télécharger les justificatifs des anomalies"), json.dumps(artifact, ensure_ascii=False, allow_nan=False),
                       file_name="opcvm-anomaly-evidence.json", mime="application/json")
    with st.expander(tr("Synthetic stability and sensitivity evaluation", "Évaluation de stabilité et de sensibilité sur données simulées")):
        st.caption("Generated stock series with independent one-month shocks in the holdout. "
                   "Seed stability measures Isolation Forest label agreement between seeds 42 and 73. "
                   "The clean scenario is the synthetic control.")
        display_table(synthetic_evaluation(), hide_index=True)
