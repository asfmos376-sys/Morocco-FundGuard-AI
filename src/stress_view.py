"""Scenario Studio's exposure and liquidity stress workflow."""
from math import fsum
import json

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.presentation import table as display_table

from src.branding import date_label, french_ui, number, translate as tr
from src.workspace_design import style_financial_chart

from src.copilot_view import gemini_config
from src.premium_ui import kpi_cards
from src.stress_gemini import propose
from src.stress_scenarios import (
    ASSUMPTIONS, DISCLAIMER, EXPOSURES, LABELS, LIMITATIONS, StressError, StressRequest,
    effective_change, execute_request, options, prepare_request, request_preview, same_basis, scenario_payload,
)

EXAMPLE = "For Actions in August 2026, reduce equity values by 15% and debt security values by 5%."


def manual_input(tables, monthly):
    french = french_ui()
    choices = {"valuation": ("Direct valuation shock", "Choc direct de valorisation"),
               "redemption": ("Redemption cash demand", "Besoin de trésorerie lié aux rachats")}
    kind = st.radio(tr("Stress type", "Type de choc"), ("valuation", "redemption"), horizontal=True,
                    format_func=lambda item: choices[item][french])
    catalog = options(tables, monthly, kind)
    if not catalog:
        st.info(tr("No compatible monthly exposure dataset is available.", "Aucun jeu de données mensuel compatible avec cette exposition."))
        return None
    left, right = st.columns(2)
    category = left.selectbox(tr("Stress category", "Catégorie soumise au choc"), sorted(catalog), key="stress-category")
    day = right.selectbox(tr("Baseline report date", "Date du rapport de référence"), catalog[category][::-1], key="stress-baseline",
                          format_func=lambda value: date_label(value, french=french))
    if kind == "valuation":
        keys = st.multiselect(tr("Exposures", "Expositions"), list(EXPOSURES), default=["equity"], format_func=LABELS.get)
        shocks = {key: float(st.slider(f"{LABELS[key]} valuation shock (%)", -100, 100, -10, key=f"stress-{key}"))
                  for key in keys}
    else:
        shocks = {"net_assets": float(st.slider(tr("Net assets redeemed (%)", "Actif net soumis au rachat (%)"), 0, 100, 10))}
    if st.button(tr("Review manual scenario", "Examiner le scénario manuel"), disabled=not shocks):
        payload = scenario_payload(category, day, kind, shocks)
        return prepare_request("simulate_financial_shock", payload, tables, monthly)
    return None


def _money(amount):
    return number(amount, french=french_ui()) if amount is not None else tr("Unavailable", "Indisponible")


def show_single(result):
    redemption = result["shock_type"] == "redemption"
    scope = tr("Weekly net assets", "Actif net hebdomadaire") if redemption else tr("Monthly gross assets", "Actif brut mensuel")
    st.caption(f"{result['category']} · {result['baseline_date']} · {scope} · {result['unit']}")
    kpi_cards([
        (tr("Reported baseline", "Référence publiée"), _money(result["portfolio_before"]), scope),
        (tr("Hypothetical cash demand", "Besoin hypothétique de trésorerie") if redemption else tr("Hypothetical exposure impact", "Effet hypothétique sur les expositions"),
         _money(effective_change(result)), result["unit"]),
        (tr("After hypothetical payout", "Après règlement hypothétique") if redemption else tr("Hypothetical gross assets", "Actif brut hypothétique"),
         _money(result["portfolio_after"]), scope),
    ])
    legs = pd.DataFrame(result["exposures"])
    legs.financial_indicator = legs.financial_indicator.map(LABELS)
    display_table(legs, hide_index=True)
    if result["portfolio_before"] is None:
        st.info(tr("A compatible gross asset total could not be reconciled. The chart covers selected exposures.", "Aucun total d’actif brut compatible n’a pu être réconcilié. Le graphique couvre les expositions sélectionnées."))
        start = fsum(legs.before)
        end = fsum(legs.after)
        title = tr("Selected exposures", "Expositions sélectionnées")
    else:
        start, end = result["portfolio_before"], result["portfolio_after"]
        title = tr("Net assets and hypothetical cash payout", "Actif net et décaissement hypothétique") if redemption else tr("Gross asset valuation bridge", "Décomposition de la variation de l’actif brut")
    labels = [tr("Reported", "Publié"), *legs.financial_indicator, tr("Hypothetical", "Hypothétique")]
    chart = go.Figure(go.Waterfall(
        x=labels, y=[start, *legs.change, end], measure=["absolute", *(["relative"] * len(legs)), "total"],
    ))
    chart.update_layout(title=title, yaxis_title=result["unit"])
    st.plotly_chart(style_financial_chart(chart), width="stretch", theme=None, key="stress-waterfall")
    with st.expander(tr("Financial assumptions and workbook evidence", "Hypothèses financières et justificatifs du classeur")):
        for assumption in result["assumptions"]:
            st.write(ASSUMPTIONS[assumption])
        st.caption(result["limitation"])
        display_table(pd.DataFrame(result["sources"]), hide_index=True)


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
    st.plotly_chart(style_financial_chart(chart), width="stretch", theme=None, key="stress-multiple")
    display_table(frame, hide_index=True)
    st.caption(results[0]["limitation"])
    with st.expander(tr("Comparison or sensitivity source evidence", "Justificatifs de la comparaison ou de l’analyse de sensibilité")):
        for assumption in results[0]["assumptions"]:
            st.write(ASSUMPTIONS[assumption])
        sources = pd.DataFrame([item for result in results for item in result["sources"]]).drop_duplicates()
        display_table(sources, hide_index=True)


def _manual_sensitivity(case):
    key = st.selectbox(tr("Exposure to vary", "Exposition à faire varier"), list(dict(case.shocks)), format_func=LABELS.get)
    lower = 0 if case.shock_type == "redemption" else -100
    bounds = (0, 20) if lower == 0 else (-20, 0)
    start, end = st.slider(tr("Sensitivity range (%)", "Plage de sensibilité (%)"), lower, 100, bounds)
    if st.button(tr("Run sensitivity", "Lancer l’analyse de sensibilité"), disabled=start == end):
        points = tuple(start + index * (end - start) / 4 for index in range(5))
        return StressRequest("calculate_sensitivity", (case,), key, points)
    return None


def render_stress_tests(tables, monthly):
    st.divider()
    st.subheader(tr("Hypothetical stress tests", "Tests de résistance hypothétiques"))
    st.caption(tr(DISCLAIMER, "Simulation hypothétique pour l’analyse des risques, sans prévision ni recommandation d’investissement."))
    work = st.session_state.setdefault("stress_studio", {"pending": None, "last": None, "saved": []})
    automatic, manual = st.tabs([tr("Describe a shock", "Décrire un choc"), tr("Manual controls", "Paramètres manuels")])
    with automatic:
        config = gemini_config()
        question = st.text_area(tr("Describe a hypothetical scenario", "Décrire un scénario hypothétique"), placeholder=tr(EXAMPLE, "Pour les Actions en août 2026, simuler une baisse de 15 % des titres de capital et de 5 % des titres de créance."), max_chars=750)
        if not config.enabled:
            st.caption(tr("Manual controls are available without Gemini.", "Les paramètres manuels sont disponibles sans Gemini."))
        if st.button(tr("Interpret scenario", "Interpréter le scénario"), disabled=not question.strip() or not config.enabled):
            work["pending"] = None
            try:
                with st.spinner(tr("Interpreting scenario…", "Interprétation du scénario…")):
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
        st.markdown(tr("**Review scenario parameters**", "**Vérifier les paramètres du scénario**"))
        display_table(pd.DataFrame(request_preview(pending)), hide_index=True)
        case = pending.scenarios[0]
        st.caption(LIMITATIONS[case.shock_type])
        for item in case.assumptions:
            st.write(ASSUMPTIONS[item])
        if pending.name == "simulate_financial_shock":
            with st.expander(tr("Edit proposal", "Modifier la proposition")):
                catalog = options(tables, monthly, case.shock_type)
                categories = sorted(catalog)
                if case.category in categories:
                    category = st.selectbox(tr("Proposed category", "Catégorie proposée"), categories, index=categories.index(case.category))
                    dates = catalog[category][::-1]
                    date = st.selectbox(tr("Proposed baseline", "Référence proposée"), dates,
                                        index=dates.index(case.baseline_date) if case.baseline_date in dates else 0)
                    amounts = {
                        key: st.number_input(f"{LABELS[key]} proposed shock (%)",
                                             min_value=0.0 if case.shock_type == "redemption" else -100.0,
                                             max_value=100.0, value=pct, key=f"stress-edit-{key}-{pct}")
                        for key, pct in case.shocks
                    }
                    if st.button(tr("Review edited proposal", "Examiner la proposition modifiée")):
                        payload = scenario_payload(category, date, case.shock_type, amounts)
                        work["pending"] = prepare_request(pending.name, payload, tables, monthly)
                        st.rerun()
        confirm, discard = st.columns(2)
        if discard.button(tr("Discard proposal", "Annuler la proposition")):
            work["pending"] = None
            st.rerun()
        if confirm.button(tr("Confirm and run stress test", "Confirmer et lancer le test de résistance"), type="primary"):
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
        with st.expander(tr("Compare confirmed scenarios or vary an exposure", "Comparer les scénarios confirmés ou faire varier une exposition")):
            positions = list(range(len(saved)))

            def saved_label(index):
                case = saved[index]
                shocks = ", ".join(f"{LABELS[key]} {pct:+g}%" for key, pct in case.shocks)
                return f"{index + 1}. {case.category} · {case.baseline_date} · {shocks}"

            selected = st.selectbox(tr("Confirmed scenario for sensitivity", "Scénario confirmé pour l’analyse de sensibilité"), positions, index=len(saved) - 1,
                                    format_func=saved_label)
            request = _manual_sensitivity(saved[selected])
            checked = st.multiselect(tr("Confirmed scenarios to compare", "Scénarios confirmés à comparer"), positions, format_func=saved_label,
                                     max_selections=4)
            if st.button(tr("Compare confirmed scenarios", "Comparer les scénarios confirmés"), disabled=len(checked) < 2):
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
        st.markdown(tr("**Hypothetical results**", "**Résultats hypothétiques**"))
        if len(results) == 1:
            show_single(results[0])
        else:
            show_multiple(results, sensitivity=bool(confirmed.varying_indicator))
        st.download_button(tr("Download hypothetical results", "Télécharger les résultats de simulation"), json.dumps(results, ensure_ascii=False, allow_nan=False),
                           file_name="opcvm-stress-results.json", mime="application/json")
