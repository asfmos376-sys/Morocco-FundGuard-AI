"""Scenario Studio controls and before/after presentation."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.branding import date_label, french_ui, number, translate as tr
from plotly.subplots import make_subplots

from src.data_loader import AMOUNT, ASSETS, PROVENANCE, REDS, SUBS
from src.metrics import TOTAL, snapshot
from src.premium_ui import ACCENT, MUTED, kpi_cards, page_intro, section, source_badges, style_chart
from src.scenario import (
    RECONCILIATION_TOLERANCE, SIMULATION_NOTICE, apply_category_shocks, apply_shock,
    latest_baseline, simulate_flows, validate_snapshot,
)
from src.validation import CATEGORY, DATE
from src.connected_view import Journey, render_journey


def amount_text(value):
    return number(value, french=french_ui()) if value is not None else tr("Unavailable", "Indisponible")


def render_scenario_studio(assets, flows=None, approved_assets=None, version=None):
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
    st.caption(SIMULATION_NOTICE)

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
    if approved_assets is not None:
        render_extended_scenarios(approved_assets, flows, version)


def reset_extended_scenario():
    for key in list(st.session_state):
        if key.startswith(("rassid-shock-", "rassid-scenario-scope-")) or key in {
            "rassid-scenario-mode", "rassid-scenario-preset",
        }:
            del st.session_state[key]


def render_extended_scenarios(assets, flows, version):
    with st.expander("Composer un scénario sur les données validées"):
        baseline, _ = latest_baseline(assets)
        if baseline is None:
            st.info("Aucun rapport rapproché ne peut servir de référence.")
            return
        st.caption(f"{SIMULATION_NOTICE} · {baseline.report_date:%d/%m/%Y} · {baseline.original_file}")
        st.caption("Les montants sont exprimés à l’échelle du classeur.")
        mode = st.radio("Base du scénario", ("Actif net publié", "Remplacer la variation observée", "Flux publiés"),
                        key="rassid-scenario-mode")
        names = [category for category, _ in baseline.categories]
        if mode == "Flux publiés":
            names = [TOTAL, *names]
        selected = st.multiselect("Catégories du scénario", names, default=names[:1], key=f"rassid-scenario-scope-{mode}")
        presets = ({"Rachats en hausse de 10 %": (0., 10.), "Souscriptions en hausse de 10 %": (10., 0.),
                    "Pression sur les flux nets": (-10., 10.), "Personnalisée": (0., 0.)}
                   if mode == "Flux publiés" else
                   {"Baisse de 10 %": (-10., -10.), "Hausse de 5 %": (5., 5.), "Personnalisée": (0., 0.)})
        preset = st.selectbox("Hypothèse", tuple(presets), key="rassid-scenario-preset")
        st.button("Réinitialiser le scénario", on_click=reset_extended_scenario)

        def shock(category, indicator):
            default = presets[preset][int(indicator == "Rachats")]
            if preset != "Personnalisée":
                return default
            return st.number_input(f"{category} · {indicator} (%)", min_value=-100.0, max_value=1000.0,
                                   value=default, key=f"rassid-shock-{mode}-{category}-{indicator}")

        if not selected:
            st.info("Sélectionnez au moins une catégorie.")
            return
        if TOTAL in selected and len(selected) > 1:
            st.warning("Sélectionnez le total seul ou des catégories distinctes.")
            return
        try:
            if mode == "Flux publiés":
                rows = []
                for category in selected:
                    subscriptions = shock(category, "Souscriptions")
                    redemptions = shock(category, "Rachats")
                    source = snapshot(flows, baseline.report_date)
                    source = source.loc[source[CATEGORY].eq(category)]
                    if len(source) != 1:
                        raise ValueError(f"Flux indisponibles pour {category}.")
                    entry = source.iloc[0]
                    after_subs, after_reds, after_net = simulate_flows(
                        entry[SUBS], entry[REDS], subscriptions, redemptions)
                    for indicator, before, after in (("Souscriptions", entry[SUBS], after_subs),
                                                     ("Rachats", entry[REDS], after_reds),
                                                     ("Flux nets", entry[SUBS] - entry[REDS], after_net)):
                        rows.append((category, indicator, before, after, entry[PROVENANCE[2]], entry[PROVENANCE[3]],
                                     entry["Ligne rachats"], subscriptions, redemptions))
                frame = pd.DataFrame(rows, columns=["Catégorie", "Indicateur", "Publié", "Simulé", "Fichier",
                                                     "Ligne souscriptions", "Ligne rachats",
                                                     "Choc souscriptions (%)", "Choc rachats (%)"])
                st.caption("Flux nets simulés = souscriptions simulées moins rachats simulés. Les flux et la valorisation sont deux analyses distinctes.")
            else:
                shocks = {category: shock(category, "Actif net") for category in selected}
                prior = None
                if mode == "Remplacer la variation observée":
                    previous = assets.loc[assets[DATE].lt(baseline.report_date), DATE].max()
                    prior = validate_snapshot(snapshot(assets, previous), names)
                    st.caption(f"Hypothèse appliquée au rapport du {prior.report_date:%d/%m/%Y} · {prior.original_file}.")
                outcomes = apply_category_shocks(baseline, shocks, prior=prior)
                rows = [(category, outcome.category_before, outcome.category_after, outcome.share_before,
                         outcome.share_after, baseline.original_file, dict(baseline.export_lines)[category],
                         shocks.get(category),
                         prior.original_file if prior is not None else None,
                         dict(prior.export_lines)[category] if prior is not None else None)
                        for category, outcome in outcomes.items()]
                frame = pd.DataFrame(rows, columns=["Catégorie", "Publié", "Simulé", "Part publiée",
                                                     "Part simulée", "Fichier", "Ligne", "Choc (%)",
                                                     "Fichier précédent", "Ligne précédente"])
                total = next(iter(outcomes.values())).market_after
                st.metric("Actif net total hypothétique", amount_text(total),
                          delta=amount_text(total - baseline.market_total))
                st.caption("Le total publié est corrigé de la somme des écarts des catégories sélectionnées. "
                           "Les parts sont des fractions calculées sur le total correspondant.")
                chart = go.Figure(go.Waterfall(x=["Total publié", *selected, "Total simulé"],
                                              y=[baseline.market_total, *(outcomes[name].change for name in selected), 0],
                                              measure=["absolute", *(["relative"] * len(selected)), "total"]))
                st.plotly_chart(style_chart(chart), theme=None, width="stretch")
        except (ValueError, OverflowError):
            st.warning("Simulation indisponible : vérifiez les montants, les chocs et la présence d’un rapport comparable.")
            return
        st.dataframe(frame, hide_index=True)
        export = frame.assign(date=baseline.report_date.date(), version=version, simulation=SIMULATION_NOTICE,
                              hypothese=mode)
        st.download_button("Télécharger la simulation", export.to_csv(index=False).encode("utf-8-sig"),
                           "simulation-rassid.csv", "text/csv")
    if selected:
        date = baseline.report_date.date().isoformat()
        render_journey("Scenario Studio", journey=Journey("scenario", version, selected[0], date, date), version=version)
