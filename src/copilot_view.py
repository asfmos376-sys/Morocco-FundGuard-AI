"""FundCopilot chat and its local evidence, charts, and downloads."""
from dataclasses import asdict
from html import escape
import json
import os

import pandas as pd
import plotly.express as px
import streamlit as st

from src.presentation import table as display_table
from streamlit.errors import StreamlitSecretNotFoundError

from src.branding import french_ui, unit_label
from src.copilot_agent import AgentResponse, confirm_stress, respond
from src.copilot_gemini import DEFAULT_MODEL, GeminiConfig
from src.copilot_tools import load_monthly
from src.data_loader import ASSETS
from src.executive_workspace import _shortcut
from src.validation import DATE
from src.workspace_design import CYAN, EMERALD, GOLD, localized, style_financial_chart
from src.gemini_budget import GeminiBudget
from src.stress_scenarios import ASSUMPTIONS, DISCLAIMER, LIMITATIONS, request_preview

EXAMPLES = (
    ("Latest net assets", "What are the latest net assets by category?"),
    ("Historical growth", "Show monthly gross assets growth for Actions from 2025-08 to 2026-08 and chart it."),
    ("Asset composition", "Quelle est la composition mensuelle des actifs des Obligations en 2026-08 ?"),
    ("Data coverage", "ما هي تغطية التقارير الشهرية؟"),
)
QUESTIONS_FR = (
    "Comment évolue le marché des OPCVM ?",
    "Quelles catégories présentent des anomalies ?",
    "Quels sont les principaux risques observés ?",
    "Comment évoluent les flux financiers ?",
    "Simuler une baisse de 10 % des actions.",
    "Générer un rapport financier.",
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


METHODS_FR = {
    "endpoint_growth": "Variation en pourcentage entre la première et la dernière observation.",
    "report_change_volatility": "Écart-type non annualisé des variations consécutives entre rapports.",
    "asset_shares": "Composantes directes de l’actif rapportées au total publié.",
    "published_asset_shares": "Parts publiées du portefeuille hebdomadaire du marché.",
    "historical_anomaly": "Signaux mensuels rétrospectifs comparés à une archive d’apprentissage antérieure.",
    "anomaly_agreement": "Concordance calculée sur les mois évalués par les deux méthodes.",
    "stress_simulation": "Simulation hypothétique à des fins d’analyse des risques.",
    "net_assets_market_share": "Actif net de la catégorie rapporté au total publié à la même date.",
    "reported_capital_flows": "Flux nets égaux aux souscriptions diminuées des rachats pour chaque rapport.",
    "indexed_history": "Indice base 100 à la première valeur exploitable.",
    "asset_bucket_concentration": "Concentration HHI calculée sur les classes d’actifs publiées.",
    "grounded_report": "Synthèse vérifiée. L’espace Rapports et exports permet de générer un PDF.",
    "change_correlation": "Corrélation des variations appariées sur des dates communes.",
}

RESPONSE_FR = {
    "Use the manual stress test controls in Scenario Studio.": "Utilisez les paramètres manuels des tests de résistance.",
    "Review and confirm the hypothetical scenario parameters.": "Vérifiez et confirmez les paramètres du scénario hypothétique.",
    "Hypothetical stress test completed.": "Le test de résistance hypothétique est terminé.",
    "The confirmed stress test could not be calculated. See execution steps.":
        "Le calcul du test de résistance a échoué. Consultez les étapes d’exécution.",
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
    time_axis = "date" in data and (kind == "line" or data["date"].nunique() > 1)
    if time_axis:
        data["date"] = pd.to_datetime(data["date"], format="%Y-%m-%d")
    if kind == "line":
        figure = px.line(data, x="date", y="value", color=label, markers=True,
                         color_discrete_sequence=[CYAN, EMERALD, GOLD])
    elif time_axis:
        figure = px.bar(data, x="date", y="value", color=label, barmode="group",
                        color_discrete_sequence=[CYAN, EMERALD, GOLD])
    else:
        figure = px.bar(data, x=label, y="value", color_discrete_sequence=[CYAN])
    axis = localized("Report date", "Date du rapport") if time_axis else localized("Category", "Catégorie")
    figure.update_layout(xaxis_title=axis, legend_title_text=None)
    if time_axis:
        figure.update_xaxes(type="date")
    figure.update_yaxes(title_text=escape(unit_label(data["unit"].iloc[0], french=french_ui())))
    st.plotly_chart(style_financial_chart(figure), width="stretch", theme=None, key=key)


def show_agent_results(response, turn):
    for result_id, result in response.results.items():
        step = next(step for step in response.steps if step.get("result_id") == result_id)
        title = localized(step["tool"].replace("_", " "), "Graphique financier" if result.chart else "Résultat")
        st.text(f"{result_id} · {title}")
        if result.method and not result.chart:
            st.caption(localized(METHODS[result.method], METHODS_FR[result.method]))
        frame = pd.DataFrame(result.rows).drop(columns="sources", errors="ignore")
        if result.chart:
            show_chart(frame, result.chart, f"fundcopilot-chart-{turn}-{result_id}")
        elif not frame.empty:
            display_table(frame, hide_index=True)
        for caption, rows in result.tables.items():
            tabs = {"Extrema": "Minimum et maximum", "Prior composition": "Composition précédente",
                    "Paired changes": "Variations appariées", "Rolling correlation": "Corrélation glissante"}
            with st.expander(localized(caption, tabs.get(caption, caption))):
                display_table(pd.DataFrame(rows).drop(columns="sources", errors="ignore"), hide_index=True)
    if response.steps:
        completed = sum(step.get("status") == "ok" for step in response.steps)
        st.caption(localized(f"Tool execution · {completed}/{len(response.steps)} completed",
                             f"Exécution · {completed}/{len(response.steps)} étapes terminées"))
        with st.expander(localized("Tool execution steps", "Étapes d’exécution")):
            display_table(pd.DataFrame(response.steps), hide_index=True)
    if response.results:
        with st.expander(localized("Source evidence", "Sources et preuves")):
            for result_id, result in response.results.items():
                if result.sources:
                    st.text(result_id)
                    display_table(pd.DataFrame(result.sources), hide_index=True)
        st.download_button(
            localized("Download analysis (JSON)", "Télécharger l’analyse (JSON)"), json.dumps(asdict(response), ensure_ascii=False, allow_nan=False, indent=2),
            file_name="rassid-analyse.json", mime="application/json", key=f"fundcopilot-download-{turn}",
        )


def show_legacy_results(response, turn):
    if response.source:
        reports = ", ".join(response.reports)
        categories = ", ".join(response.categories)
        st.caption(localized(
            f"Source · {response.source} | Reports · {reports} | Category · {categories} | Metric · {response.metric} | Unit · {response.unit}",
            f"Source · {response.source} | Rapports · {reports} | Catégorie · {categories} | Indicateur · {response.metric} | Unité · {response.unit}",
        ))
    if response.evidence is not None and not response.evidence.empty:
        with st.expander(localized("Source evidence", "Sources et preuves")):
            display_table(response.evidence, hide_index=True)
        st.download_button(
            localized("Download analysis (JSON)", "Télécharger l’analyse (JSON)"), response.evidence.to_json(orient="records", date_format="iso"),
            file_name="rassid-analyse.json", mime="application/json", key=f"fundcopilot-download-{turn}",
        )


def show_answer(response, mode, turn, tables):
    with st.chat_message("assistant"):
        manual = "Use the manual stress test controls in Scenario Studio."
        st.write(localized(response.answer, RESPONSE_FR.get(response.answer, response.answer)))
        if response.limitation:
            st.caption(response.limitation)
        if isinstance(response, AgentResponse):
            if response.pending_stress:
                st.caption(localized(DISCLAIMER, "Simulation hypothétique à des fins d’analyse des risques."))
                for request in response.pending_stress:
                    display_table(pd.DataFrame(request_preview(request)), hide_index=True)
                    st.caption(LIMITATIONS[request.scenarios[0].shock_type])
                    for assumption in request.scenarios[0].assumptions:
                        st.write(ASSUMPTIONS[assumption])
                if st.button(localized("Confirm and run RASSID stress test", "Confirmer et lancer le test de résistance"), key=f"copilot-stress-{turn}"):
                    confirm_stress(response, tables, load_monthly())
                    st.rerun()
            show_agent_results(response, turn)
            if response.legacy is not None:
                show_legacy_results(response.legacy, turn)
        else:
            show_legacy_results(response, turn)
        if response.answer == manual:
            _shortcut("Stress tests", key=f"rassid-manual-stress-{turn}")
        modes = {"Deterministic": "Analyse déterministe", "Deterministic fallback": "Analyse déterministe de secours",
                 "Gemini function calling": "Appel d’outils via Gemini"}
        st.caption(localized(mode, modes.get(mode, mode)))


def scoped_suggestion(question, tables):
    dates = sorted(tables[ASSETS][DATE].dropna().unique())[-12:]
    if len(dates) < 2:
        return question
    start, end = (pd.Timestamp(day).strftime("%Y-%m-%d") for day in (dates[0], dates[-1]))
    prompts = (
        f"Tendance historique hebdomadaire de l’actif net total du {start} au {end}, avec graphique.",
        "Quelles catégories présentent des anomalies dans le dernier rapport hebdomadaire ?",
        "Quelles sont les alertes sur les variations d’actif net dans le dernier rapport hebdomadaire ?",
        f"Flux de capitaux hebdomadaires pour les Actions et les Diversifiés du {start} au {end}, avec graphique.",
        "Simuler un choc de valorisation de -10 % sur les actions de la catégorie Actions, dernier bilan mensuel.",
        f"Générer un rapport financier hebdomadaire pour les Actions et les Diversifiés du {start} au {end}.",
    )
    return dict(zip(QUESTIONS_FR, prompts, strict=True)).get(question, question)


def render_fundcopilot(tables):
    st.subheader("Assistant RASSID")
    st.caption(localized("Weekly OPCVM reports, monthly balance sheets, and SmartFlow alerts.",
                         "Rapports OPCVM hebdomadaires, bilans mensuels et alertes SmartFlow."))
    config = gemini_config()
    st.caption(localized("Gemini tool routing enabled · results use validated financial data.",
                         "Sélection des outils par Gemini · données financières validées.")
               if config.enabled else localized("Local evidence mode · no API key required.",
                                                "Analyse locale · aucune clé API requise."))
    history = st.session_state.setdefault("fundcopilot_history", [])
    selected = st.session_state.pop("rassid-journey-question", None)
    examples = tuple((question, question) for question in QUESTIONS_FR) if localized(False, True) else EXAMPLES
    with st.expander(localized("Suggested questions", "Questions suggérées"), expanded=not history):
        for offset in range(0, len(examples), 2):
            for column, (label, example) in zip(st.columns(2), examples[offset:offset + 2]):
                if column.button(label, key=f"copilot-example-{label}", width="stretch"):
                    selected = example
    st.markdown("#### Conversation")
    for turn, (question, response, mode) in enumerate(history):
        with st.chat_message("user"):
            st.text(question)
        show_answer(response, mode, turn, tables)

    question = st.chat_input(
        localized("Ask about a financial indicator, reporting period or SmartFlow alert",
                  "Indicateur financier, période ou alerte SmartFlow"), key="fundcopilot_input", max_chars=750,
    ) or selected
    if question:
        prompt = scoped_suggestion(question, tables) if selected == question else question
        with st.chat_message("user"):
            st.text(prompt)
        with st.spinner(localized("Collecting report evidence…", "Recherche des sources…")):
            response, mode = respond(prompt, tables, load_monthly(), config,
                                     previous=tuple(item[0] for item in history[-2:]))
        turn = len(history)
        history.append((prompt, response, mode))
        del history[:-12]
        show_answer(response, mode, turn, tables)
