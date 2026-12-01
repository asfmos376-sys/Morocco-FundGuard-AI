"""Scenario Studio controls and before/after presentation."""
import plotly.graph_objects as go
import streamlit as st

from src.branding import date_label, french_ui, number, translate as tr
from plotly.subplots import make_subplots

from src.data_loader import AMOUNT, ASSETS
from src.metrics import TOTAL
from src.premium_ui import ACCENT, MUTED, kpi_cards, page_intro, section, source_badges, style_chart
from src.scenario import RECONCILIATION_TOLERANCE, apply_shock, latest_baseline


def amount_text(value):
    return number(value, french=french_ui()) if value is not None else tr("Unavailable", "Indisponible")


def render_scenario_studio(assets):
    page_intro(
        tr("Scenario Studio", "Laboratoire de scénarios"),
        tr("Apply a hypothetical shock to a single fund category. All other categories remain unchanged.", "Appliquez un choc hypothétique à une catégorie d’OPCVM en maintenant les autres catégories à leur valeur de référence."),
        [(tr("Assumptions", "Hypothèses"), "fg-scenario-assumptions"), (tr("Before and after", "Avant et après"), "fg-scenario-comparison")],
    )
    french = french_ui()
    baseline, skipped = latest_baseline(assets)
    if baseline is None:
        st.error(tr("No report has a complete, reconciled category breakdown and market total.", "Aucun rapport ne présente une ventilation complète et réconciliée avec le total du marché."))
    if skipped:
        with st.expander(tr("Reports excluded from the baseline", "Rapports exclus du scénario de référence"), expanded=True):
            for report_date, reason in skipped:
                st.write(f"{date_label(report_date, french=french)} · {reason}")
    if baseline is None:
        return

    source_badges(
        ("Source", f"{ASSETS} / {AMOUNT}"),
        (tr("Baseline report", "Rapport de référence"), f"{date_label(baseline.report_date, french=french)}"),
        (tr("Units", "Unités"), tr("Original workbook scale, currency unspecified", "Échelle du classeur original, devise non précisée")),
    )
    with st.container(border=True):
        left, right = st.columns(2)
        category = left.selectbox(tr("Scenario category", "Catégorie du scénario"), [name for name, _ in baseline.categories])
        shock = right.number_input(
            tr("Hypothetical category shock (%)", "Choc hypothétique sur la catégorie (%)"), min_value=-100.0, value=0.0, step=1.0,
            help=tr("A negative percentage reduces the selected category. −100% reduces it to zero.", "Un pourcentage négatif réduit le montant de la catégorie. Une baisse de 100 % le ramène à zéro."),
        )
    try:
        result = apply_shock(baseline, category, shock)
    except ValueError as error:
        st.warning(tr(str(error), "Les paramètres du choc hypothétique sont invalides."))
        return

    share_after = f"{number(100 * result.share_after, 3, french=french)}{' %' if french else '%'}" if result.share_after is not None else tr("Unavailable", "Indisponible")
    share_before = f"{number(100 * result.share_before, 3, french=french)}{' %' if french else '%'}" if result.share_before is not None else tr("Unavailable", "Indisponible")
    kpi_cards([
        (tr("Category absolute change", "Variation absolue de la catégorie"), number(result.change, signed=True, french=french), tr("Hypothetical change on the workbook scale", "Variation hypothétique à l’échelle du classeur")),
        (tr("Hypothetical category", "Montant hypothétique de la catégorie"), amount_text(result.category_after), category),
        (tr("Hypothetical market total", "Total hypothétique du marché"), amount_text(result.market_after), tr("Published TOTAL plus category change", "Total publié corrigé de la variation de la catégorie")),
        (tr("Hypothetical market share", "Part de marché hypothétique"), share_after, tr(f"Baseline share from amounts · {share_before}", f"Part de référence calculée · {share_before}")),
    ])
    if result.share_after is None:
        st.info(tr("A valid market share requires a positive hypothetical market total at least as large as the category amount.", "Le calcul de la part de marché exige un total positif et supérieur ou égal au montant de la catégorie."))

    with st.container(border=True):
        section(tr("Net assets before and after", "Actif net avant et après le choc"), "fg-scenario-comparison")
        chart = make_subplots(rows=1, cols=2, subplot_titles=(category, tr("Market TOTAL", "Total du marché")))
        for name, color, values in (
            (tr("Reported baseline", "Référence publiée"), MUTED, (result.category_before, result.market_before)),
            (tr("Hypothetical", "Scénario hypothétique"), ACCENT, (result.category_after, result.market_after)),
        ):
            for index, value in enumerate(values, start=1):
                chart.add_bar(
                    x=[name], y=[value], name=name, marker_color=color, showlegend=index == 1,
                    hovertemplate="%{x}<br>%{y:,.2f}<extra></extra>", row=1, col=index,
                )
        chart.update_yaxes(title_text=tr("Workbook scale", "Échelle du classeur"), rangemode="tozero")
        chart.update_layout(legend=dict(orientation="h", y=-0.20), height=410)
        st.plotly_chart(style_chart(chart), width="stretch", theme=None)
        st.caption(tr("Each panel has its own amount scale.", "Chaque panneau utilise sa propre échelle."))

    section(tr("Scenario assumptions and source checks", "Hypothèses du scénario et contrôles des sources"), "fg-scenario-assumptions")
    st.write(
        "The selected category’s amount is multiplied by the shock percentage to get the change. "
        "That same change is added to the category and the published market total. "
        "All other categories and the baseline reconciliation difference stay fixed. "
        "Market share is calculated from the scenario amounts."
    )
    st.caption(
        f"The category sum differs from published TOTAL by {baseline.reconciliation_gap:+.6f} "
        f"on the workbook scale. Eligibility requires an absolute difference of at most "
        f"{RECONCILIATION_TOLERANCE:.2f} and amounts from the same source report and column."
    )
    lines = dict(baseline.export_lines)
    source_badges(
        (tr("Original file", "Fichier original"), baseline.original_file), (tr("Category export line", "Ligne de la catégorie dans l’export"), lines[category]),
        (tr("TOTAL export line", "Ligne du total dans l’export"), lines[TOTAL]),
    )
    st.caption(tr("These are hypothetical scenario results. They provide no forecast or investment advice.", "Résultats d’une simulation hypothétique. Aucune prévision ni recommandation d’investissement."))
