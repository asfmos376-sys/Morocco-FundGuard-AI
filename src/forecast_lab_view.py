"""Forecast Lab presentation, independent of the earlier forecasting view."""
import plotly.graph_objects as go
import streamlit as st

from src.presentation import table as display_table

from src.branding import translate as tr

from src.data_loader import AMOUNT, ASSETS
from src.forecast_lab import MIN_TRAINING, forecastable_categories, run_lab
from src.forecasting import MIN_FOLDS
from src.premium_ui import ACCENT, CHART_COLORS, kpi_cards, page_intro, section, source_badges, style_chart
from src.validation import DATE


def render_forecast_lab(assets):
    page_intro(
        tr("Forecast Lab", "Laboratoire de prévision"),
        tr("Experimental seven-day estimates of reported OPCVM net assets. For research use only.", "Estimations expérimentales à sept jours de l’actif net publié des OPCVM, à des fins de recherche."),
        [(tr("Forecast and backtest", "Prévisions et tests rétrospectifs"), "fg-lab-chart"), (tr("Error comparison", "Comparaison des erreurs"), "fg-lab-errors")],
    )
    categories = forecastable_categories(assets)
    if not categories:
        st.info(tr("No category has a valid consecutive weekly net asset pair.", "Aucune catégorie ne dispose de deux observations d’actif net sur des semaines consécutives."))
        return
    with st.container(border=True):
        left, middle, right = st.columns(3)
        category = left.selectbox(tr("Lab category", "Catégorie du laboratoire"), categories, index=categories.index("TOTAL") if "TOTAL" in categories else 0)
        window = middle.number_input(tr("Moving average window (weeks)", "Fenêtre de moyenne mobile (semaines)"), min_value=2, max_value=12, value=4, step=1)
        include_ridge = right.checkbox(tr("Compare lagged ridge regression", "Comparer la régression ridge avec retards"), value=True)
    with st.spinner(tr("Running the chronological backtest…", "Exécution du test rétrospectif chronologique…")):
        result = run_lab(assets, category, window=window, include_ridge=include_ridge)
    history, predictions = result.history, result.predictions
    source_badges(
        ("Source", f"{ASSETS} / {AMOUNT}"),
        (tr("Report dates", "Dates des rapports"), f"{history.index.min():%Y-%m-%d} to {history.index.max():%Y-%m-%d}"),
        (tr("Units", "Unités"), tr("Original workbook scale, currency unspecified", "Échelle du classeur original, devise non précisée")),
        ("Horizon", tr("7 days", "7 jours")),
    )
    kpi_cards([
        (tr("Valid reports", "Rapports exploitables"), int(history.notna().sum()), f"{result.weekly_pairs} consecutive seven-day pairs"),
        (tr("Common backtest weeks", "Semaines communes aux tests rétrospectifs"), len(predictions), f"{result.contiguous_count} consecutive valid reports at the end"),
        (tr("Selected method", "Méthode retenue"), result.winner or tr("None", "Aucune"), tr("Based on out-of-sample performance versus persistence", "Comparaison hors échantillon avec le modèle de persistance")),
    ])
    if result.forecast is not None:
        st.success(f"Experimental estimate for {result.target_date:%Y-%m-%d} · {result.forecast:,.2f}")
    elif result.winner:
        st.info("A model passed the backtest screen, but the latest report block lacks the "
                "required consecutive inputs for a seven-day estimate.")
    else:
        st.info(tr("Predictive evidence is insufficient to select a model over persistence.", "Les résultats ne permettent pas de retenir un modèle plus performant que la persistance."))
    if include_ridge:
        st.caption(
            f"Lagged ridge regression has {result.ridge_folds} comparable weeks out of "
            f"{result.baseline_folds} baseline weeks. At least {MIN_FOLDS} are required to compare it."
        )

    with st.container(border=True):
        section(tr("Reported net assets and out-of-sample predictions", "Actif net publié et prévisions hors échantillon"), "fg-lab-chart")
        chart = go.Figure()
        chart.add_scatter(x=history.index, y=history, name=tr("Reported actuals", "Valeurs publiées"), mode="markers",
                          marker=dict(color=ACCENT, size=8))
        for index, model in enumerate(result.metrics.index, start=1):
            chart.add_scatter(
                x=predictions[DATE], y=predictions[model], name=model, mode="markers",
                marker=dict(color=CHART_COLORS[index], symbol="diamond-open" if index == 1 else "square-open", size=9),
            )
        if result.forecast is not None:
            chart.add_scatter(
                x=[result.target_date], y=[result.forecast], name=tr("Experimental estimate", "Estimation expérimentale"),
                mode="markers", marker=dict(symbol="diamond", color=ACCENT, size=14),
            )
        chart.update_layout(xaxis_title=tr("Report date", "Date du rapport"), yaxis_title=tr("Net assets (workbook scale)", "Actif net (échelle du classeur)"),
                            legend=dict(orientation="h", y=1.04))
        st.plotly_chart(style_chart(chart), theme=None, width="stretch")

    section(tr("Out-of-sample error comparison", "Comparaison des erreurs hors échantillon"), "fg-lab-errors")
    display_table(result.metrics.style.format(precision=2, na_rep="—"))
    st.caption("MAE and RMSE use the workbook scale. sMAPE omits zero-denominator pairs. "
               "All displayed models use the same target dates.")
    if not predictions.empty:
        with st.expander(tr("Review individual backtest predictions", "Consulter les prévisions de chaque test rétrospectif")):
            display_table(predictions, hide_index=True)
    with st.expander(tr("Methods and limitations", "Méthodes et limites")):
        st.write(
            "Rolling forecasts use strictly earlier reports. Dates other than seven days apart "
            "and missing amounts break a lag window. Ridge uses two recent weekly returns, "
            f"fits statistics on earlier training rows only, and needs at least {MIN_TRAINING} "
            "rows. Its penalty is fixed at 1."
        )
        st.write(
            f"Selection requires at least {MIN_FOLDS} common weeks, at least 5% lower MAE and "
            "RMSE than persistence, lower absolute error in at least 60% of weeks, and lower "
            "MAE in both chronological halves. These are screening rules on a short sample. "
            "Results are point estimates. This experiment provides no investment advice."
        )
