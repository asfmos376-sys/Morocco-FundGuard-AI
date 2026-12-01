"""Consolidated evidence view using existing weekly and historical detectors."""
import pandas as pd
import plotly.express as px
import streamlit as st

from src.presentation import table as display_table

from src.branding import date_label, french_ui, number, translate as tr

from src.anomalies import ANOMALY, DEFAULT_THRESHOLD, SCORE, STATUS
from src.copilot_tools import FinancialTools, ToolError
from src.data_loader import ASSETS, PROVENANCE
from src.data_quality import inventory
from src.financial_intelligence import BENCHMARKS
from src.historical_anomalies import LABELS
from src.risk_radar import heatmap, radar_grid, score_radar
from src.smartflow import CALCULATED
from src.validation import CATEGORY, DATE
from src.workspace_design import CRITICAL, CYAN, EMERALD, WARNING, localized, style_financial_chart


def _show(rows):
    display_table(pd.DataFrame(rows).drop(columns="sources", errors="ignore"), hide_index=True)


def render_risk_command(tables, monthly):
    st.subheader(localized("Risk Command Center", "Centre de surveillance des risques"))
    st.caption(localized("Review statistical signals and trace each observation to its source.",
                         "Consultez les signaux statistiques et retrouvez la source de chaque observation."))
    if st.button(localized("Open risk monitoring", "Ouvrir la surveillance"), key="risk-command-open"):
        st.session_state["risk-command-opened"] = True
    if not st.session_state.get("risk-command-opened"):
        return
    frequency_labels = {"Weekly": localized("Weekly", "Hebdomadaire"),
                        "Monthly": localized("Monthly", "Mensuel")}
    mode = st.radio(localized("Risk monitoring basis", "Fréquence de surveillance"),
                    ("Weekly", "Monthly") if monthly is not None else ("Weekly",),
                    format_func=frequency_labels.get, horizontal=True, key="risk-command-mode")
    frequency = mode.lower()
    registry = FinancialTools(tables, monthly)
    coverage = registry.execute("get_available_categories", {"frequency": frequency}).rows
    categories = [row["category"] for row in coverage if row["scope"] != "aggregate"]
    if not categories:
        st.info(tr("No comparable fund categories are available.", "Aucune catégorie comparable n’est disponible."))
        return
    preferred = st.session_state.get("workspace-category-focus")
    index = categories.index(preferred) if preferred in categories else 0
    category = st.selectbox(localized("Risk monitoring category", "Catégorie surveillée"), categories, index=index)
    latest = next(row["end_date"] for row in coverage if row["category"] == category)
    case = registry.execute("get_financial_data", {
        "frequency": frequency, "indicator": BENCHMARKS[frequency], "categories": [category], "start_date": latest,
    }).rows[0]
    left, right = st.columns(2)
    left.metric(localized("Latest report", "Dernier rapport"), date_label(latest, french=french_ui()))
    right.metric(localized("Net assets", "Actifs nets") if frequency == "weekly"
                 else localized("Gross assets", "Actifs bruts"),
                 number(case["value"], french=french_ui()) if case["value"] is not None else tr("Unavailable", "Indisponible"))
    st.caption(f"{category} · {case['unit']}")
    with st.expander(localized("Data quality and observation evidence", "Qualité des données et sources")):
        _show(inventory(tables, monthly).query("frequency == @frequency").to_dict("records"))
        _show(case["sources"])
    if st.button(localized("Review risk signals", "Afficher les signaux de risque"), key=f"risk-command-run-{frequency}-{category}"):
        st.session_state["risk-command-reviewed"] = (frequency, category)
    if st.session_state.get("risk-command-reviewed") != (frequency, category):
        return

    if frequency == "weekly":
        assets = tables[ASSETS]
        scores = score_radar(assets, CALCULATED, DEFAULT_THRESHOLD)
        dates = sorted(scores[DATE].unique())[-12:]
        grid = radar_grid(scores, dates[0], dates[-1], categories)
        figure = heatmap(grid, categories)
        usable = grid[SCORE].dropna().abs()
        ceiling = max(DEFAULT_THRESHOLD + 0.01, float(usable.max())) if not usable.empty else DEFAULT_THRESHOLD + 0.01
        threshold_fraction = DEFAULT_THRESHOLD / ceiling
        figure.data[1].update(zmin=0, zmax=ceiling, colorscale=[
            [0, "#14253A"], [threshold_fraction, CYAN],
            [min(1.0, threshold_fraction + 0.001), WARNING], [1, CRITICAL],
        ])
        st.plotly_chart(style_financial_chart(figure), width="stretch", theme=None)
        st.caption(localized(
            f"Gray: unscored · Cyan: at or below |z| {DEFAULT_THRESHOLD:g} · Amber to rose: flagged",
            f"Gris : non calculé · Cyan : |z| ≤ {DEFAULT_THRESHOLD:g} · Ambre à rose : signalé",
        ))
        flagged = grid.loc[grid[CATEGORY].eq(category) & grid[STATUS].eq(ANOMALY)]
        display_table(flagged[[DATE, SCORE, STATUS, PROVENANCE[2], PROVENANCE[3]]],
                     hide_index=True)
        flows = registry.execute("analyze_capital_flows", {
            "frequency": frequency, "categories": [category], "start_date": latest,
        }).rows
        st.markdown(tr("**Reported flows**", "**Flux publiés**"))
        _show(flows)
        _show([source for row in flows for source in row["sources"]])
        st.caption(tr("Negative net flow indicates reported net redemptions. The workbook does not specify the measurement interval.", "Un flux net négatif indique des rachats nets publiés. Le classeur ne précise pas la période de mesure."))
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
                figure = px.scatter(frame, x="date", y="max_robust_z", color="classification",
                                    color_discrete_map={LABELS["agreement"]: CRITICAL},
                                    color_discrete_sequence=[CYAN, WARNING, EMERALD],
                                    labels={"max_robust_z": localized("Absolute robust Z-score", "Score Z robuste absolu")})
                st.plotly_chart(style_financial_chart(figure), width="stretch", theme=None)
            if flags:
                last = flags[-1]
                evidence = registry.execute("get_anomaly_evidence", args | {"date": last["date"]})
                st.markdown(tr("**Latest flagged month and feature evidence**", "**Dernier mois signalé et justificatifs**"))
                _show(evidence.rows)
                with st.expander(tr("Anomaly workbook references", "Références des anomalies dans le classeur")):
                    _show(evidence.sources)
            else:
                st.info(tr("No flagged months in the displayed scoring window.", "Aucun mois signalé dans la fenêtre affichée."))
            concentration = registry.execute("analyze_portfolio_concentration", {
                "frequency": frequency, "category": category, "date": latest,
            })
            st.markdown(tr("**Asset bucket concentration**", "**Concentration par classe d’actifs**"))
            _show(concentration.rows)
            _show(concentration.tables["Composition"])
        except ToolError as error:
            st.info(tr(f"Some monthly evidence is unavailable ({error.code}).",
                        f"Certains justificatifs mensuels sont indisponibles ({error.code})."))
    state = st.session_state.get("stress_studio", {})
    if state.get("last") is not None:
        _, results = state["last"]
        expected = "redemption" if frequency == "weekly" else "valuation"
        relevant = [item for item in results if item["category"] == category and item["shock_type"] == expected]
        if relevant:
            st.markdown(tr("**Confirmed hypothetical scenarios**", "**Scénarios hypothétiques confirmés**"))
            _show([{key: row[key] for key in ("baseline_date", "portfolio_before", "portfolio_after", "unit")}
                   for row in relevant])
    st.caption("Use the source rows to review any signal, then compare the same category in Market Intelligence. "
               "Statistical signals do not establish wrongdoing.")
