"""Streamlit forecast experiment with common out-of-sample dates."""
import plotly.graph_objects as go
import streamlit as st

from src.presentation import table as display_table

from src.branding import date_label, french_ui, number, translate as tr
from src.workspace_design import style_financial_chart

from src.data_loader import AMOUNT, ASSETS
from src.forecasting import ACTUAL, MODELS, ORIGIN, run_experiment
from src.validation import CATEGORY, DATE


def render_predictive_analytics(assets):
    french = french_ui()
    st.subheader(tr("Predictive Analytics", "Analyse prédictive"))
    st.caption(tr("Experimental one-week-ahead net asset estimates. For research use only.", "Estimations expérimentales de l’actif net à une semaine, à des fins de recherche."))
    category = st.selectbox(tr("Forecast category", "Catégorie à prévoir"), assets[CATEGORY].drop_duplicates().tolist())
    experiment = run_experiment(assets, category)
    history, predictions = experiment.history, experiment.predictions
    st.caption(
        f"Source · {ASSETS} / {AMOUNT} | {category} | "
        f"{date_label(history.index.min(), french=french)} → {date_label(history.index.max(), french=french)} | "
        + tr("Workbook scale, currency unspecified", "Échelle du classeur, devise non précisée")
    )
    score_col, evidence_col = st.columns(2)
    score_col.metric(tr("Comparable out-of-sample weeks", "Semaines comparables hors échantillon"), len(predictions))
    evidence_col.metric(tr("Model passing the reliability screen", "Modèle répondant aux critères de fiabilité"), experiment.winner or tr("None", "Aucun"))
    if experiment.next_value is not None:
        st.metric(
            tr("Experimental estimate", "Estimation expérimentale") + " · " + date_label(experiment.next_date, french=french),
            number(experiment.next_value, french=french),
        )
        st.caption("Estimation conditionnelle issue du modèle validé sur l’historique disponible. "
                   "L’écart avec la prochaine valeur publiée reste inconnu.")
    elif experiment.winner:
        st.info(tr("Too few consecutive observations at the latest report to issue an estimate.", "Le dernier rapport ne dispose pas d’assez d’observations consécutives pour établir une estimation."))
    else:
        st.info(tr("Predictive evidence is insufficient. No alternative reliably improved on persistence in this backtest.", "Les résultats rétrospectifs ne démontrent aucune amélioration fiable par rapport au modèle de persistance."))

    chart = go.Figure()
    chart.add_scatter(x=history.index, y=history[AMOUNT], name=tr("Reported actuals", "Valeurs publiées"), mode="markers")
    for model in MODELS:
        chart.add_scatter(x=predictions[DATE], y=predictions[model], name=model, mode="markers")
    if experiment.next_value is not None:
        chart.add_scatter(
            x=[experiment.next_date], y=[experiment.next_value], name=tr("Experimental estimate", "Estimation expérimentale"),
            mode="markers", marker=dict(symbol="diamond", size=12),
        )
    chart.update_layout(
        xaxis_title=tr("Report date", "Date du rapport"), yaxis_title=tr("Net assets (workbook scale)", "Actif net (échelle du classeur)"),
        legend=dict(orientation="h", y=1.1), margin=dict(t=40, b=25, l=10, r=10),
    )
    st.plotly_chart(style_financial_chart(chart), width="stretch", theme=None)
    st.subheader(tr("Walk-forward errors", "Erreurs en validation chronologique"))
    display_table(experiment.metrics.style.format(precision=2, na_rep="—"))
    st.caption(tr("MAE and RMSE use the original workbook scale. sMAPE uses only folds with a nonzero denominator.",
                  "La MAE et la RMSE suivent l’échelle du classeur. Le sMAPE utilise les cas dont le dénominateur est non nul."))
    if not predictions.empty:
        with st.expander(tr("Historical predictions and absolute errors", "Prévisions historiques et erreurs absolues")):
            detail = predictions.assign(**{
                f"{model} absolute error": (predictions[model] - predictions[ACTUAL]).abs()
                for model in MODELS
            })
            columns = {DATE: st.column_config.DateColumn("Target report date", format="YYYY-MM-DD"),
                       ORIGIN: st.column_config.DateColumn(format="YYYY-MM-DD")}
            display_table(detail, hide_index=True, column_config=None if french else columns)
    with st.expander(tr("Method and limitations", "Méthode et limites")):
        st.write(
            "Models use only information available at the forecast origin. Each evaluation needs "
            "four consecutive, valid weekly reports before the target. Gaps or missing values "
            "start a new block. Exponential smoothing uses a fixed weight of 0.5."
        )
        st.write(
            "A model qualifies with at least 12 common test weeks, at least 5% improvement "
            "in both MAE and RMSE, lower absolute error on at least 60% of weeks, and lower "
            "MAE in each chronological half. This screen is heuristic and uses a short "
            "evaluation sample. The experiment reports point estimates only."
        )
