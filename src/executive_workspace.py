"""Bilingual V3 executive workspace and session notification inbox."""
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import plotly.express as px
import streamlit as st

from src.copilot_language import normalize
from src.data_loader import AMOUNT, ASSETS, HOLDINGS, SHARE
from src.data_quality import inventory
from src.metrics import TOTAL
from src.validation import CATEGORY, DATE

WORKSPACE_TAB = "fg-v3-workspace-tab"
MODULES = {
    "Overview": ("FundPulse", "Marché OPCVM", "market assets actifs nets overview"),
    "Performance indices": ("Performance indices", "Indices de performance", "index rendement"),
    "Subscriptions & redemptions": ("Subscriptions and redemptions", "Souscriptions et rachats", "cash flows flux"),
    "Portfolio composition": ("Portfolio composition", "Composition du portefeuille", "assets portefeuille actifs"),
    "SmartFlow": ("SmartFlow", "SmartFlow", "weekly signals alertes hebdomadaires"),
    "Explainable AI": ("Explainable AI", "IA explicable", "explanation explication"),
    "FundCopilot": ("FundCopilot", "FundCopilot", "assistant Gemini"),
    "Predictive Analytics": ("Predictive Analytics", "Analyse prédictive", "prediction"),
    "Risk Radar": ("Risk Radar", "Radar de risque", "heatmap signal"),
    "AI Investigation Center": ("AI Investigation Center", "Centre d’investigation IA", "investigate enquête"),
    "Forecast Lab": ("Forecast Lab", "Laboratoire de prévision", "backtesting forecast"),
    "Scenario Studio": ("Scenario Studio", "Atelier de scénarios", "stress choc"),
    "Historical Anomalies": ("Historical Anomalies", "Anomalies historiques", "isolation forest alertes"),
    "Financial Reports": ("Financial Reports", "Rapports financiers", "pdf csv reporting"),
    "Data Quality Center": ("Data Quality Center", "Centre de qualité des données", "audit sources revision"),
    "Market Intelligence": ("Market Intelligence", "Analyse des marchés", "history correlation concentration flux"),
    "Risk Command Center": ("Risk Command Center", "Centre de pilotage des risques", "monitor risk risque"),
    "Notifications": ("Notifications", "Notifications", "inbox alertes"),
}


def _language():
    return st.session_state.get("workspace-ui-language", "English") == "Français"


def _say(en, fr):
    return fr if _language() else en


def _remember(widget, preference):
    st.session_state[preference] = st.session_state[widget]


def _navigate(destination):
    st.session_state[WORKSPACE_TAB] = destination


def search_modules(query):
    terms = normalize(query).split()
    if not terms:
        return ()
    return tuple(key for key, labels in MODULES.items()
                 if all(term in normalize(" ".join((key, *labels))) for term in terms))


def _shortcut(destination, *, key):
    return st.button(MODULES[destination][_language()], on_click=_navigate, args=(destination,),
                     key=key, width="stretch")


def render_executive(tables, monthly):
    st.subheader(_say("Executive Dashboard", "Tableau de bord exécutif"))
    st.radio("Workspace language / Langue de l’espace", ("English", "Français"), horizontal=True,
             index=int(_language()), key="workspace-language",
             on_change=_remember, args=("workspace-language", "workspace-ui-language"))
    query = st.text_input(_say("Search modules", "Rechercher un module"), max_chars=100)
    matches = search_modules(query)
    if query.strip():
        if not matches:
            st.info(_say("No modules match this search.", "Aucun module ne correspond à la recherche."))
        for destination in matches:
            _shortcut(destination, key=f"exec-search-{destination}")
    else:
        destinations = ("FundCopilot", "Market Intelligence", "Risk Command Center", "Financial Reports", "Data Quality Center")
        for group in (destinations[:3], destinations[3:]):
            for column, destination in zip(st.columns(len(group)), group, strict=True):
                with column:
                    _shortcut(destination, key=f"exec-quick-{destination}")

    assets = tables[ASSETS]
    market = assets.loc[assets[CATEGORY].eq(TOTAL)].sort_values(DATE)
    if market.empty:
        st.info(_say("No published market total is available.", "Le total publié du marché est indisponible."))
        return
    latest = market.iloc[-1]
    date = latest[DATE]
    cards = st.columns(3)
    cards[0].metric(_say("Latest weekly report", "Dernier rapport hebdomadaire"), date.strftime("%Y-%m-%d"))
    value = latest[AMOUNT]
    cards[1].metric(_say("Weekly market net assets", "Actifs nets hebdomadaires du marché"),
                    f"{value:,.2f}" if pd.notna(value) else "—")
    cards[2].metric(_say("Latest monthly report", "Dernier rapport mensuel"),
                    monthly.date.max() if monthly is not None and not monthly.empty else "—")
    st.caption(_say("The weekly workbook scale is unspecified. Monthly balance-sheet assets use a separate basis.",
                   "L’échelle du classeur hebdomadaire est indéterminée. Les bilans mensuels ont une base distincte."))
    now = datetime.now(ZoneInfo("Africa/Casablanca")).date()
    st.caption(_say(f"The latest weekly observation is {(now - date.date()).days} days old.",
                   f"La dernière observation hebdomadaire remonte à {(now - date.date()).days} jours."))
    series = market[[DATE, AMOUNT]]
    chart = px.line(series, x=DATE, y=AMOUNT, markers=True, labels={
        DATE: _say("Report date", "Date du rapport"), AMOUNT: _say("Published net assets", "Actifs nets publiés"),
    })
    chart.update_traces(connectgaps=False)
    st.plotly_chart(chart, width="stretch", key="executive-market-trend")
    weekly_categories = set(assets[CATEGORY]) - {TOTAL}
    monthly_categories = set(monthly.category) if monthly is not None else set()
    focus = sorted(weekly_categories | monthly_categories)
    saved = st.session_state.get("workspace-category-focus")
    no_focus = _say("No focus", "Aucune catégorie")
    st.selectbox(_say("Shared category focus", "Catégorie commune aux analyses"), [None, *focus],
                 index=focus.index(saved) + 1 if saved in focus else 0,
                 format_func=lambda value: value or no_focus,
                 key="workspace-category", on_change=_remember,
                 args=("workspace-category", "workspace-category-focus"),
                 help=_say("Applies to compatible Market Intelligence and risk views.",
                           "S’applique aux vues de marché et de risque compatibles."))
    with st.expander(_say("Published category balances and exposures", "Soldes et expositions publiés")):
        category = assets.loc[assets[DATE].eq(date) & assets[CATEGORY].ne(TOTAL), [CATEGORY, AMOUNT, SHARE]]
        st.dataframe(category, hide_index=True)
        holdings = tables[HOLDINGS]
        latest_holdings = holdings.loc[holdings[DATE].eq(date), [CATEGORY, SHARE]].dropna(subset=[SHARE])
        st.dataframe(latest_holdings, hide_index=True)


def notification_events(tables, monthly, report=None):
    events = {}
    data = inventory(tables, monthly)
    for row in data.itertuples():
        count = row.missing_values
        if count:
            identifier = f"quality|{row.frequency}|{row.series}|{row.latest_observation}|{count}"
            events[identifier] = {"severity": "warning", "date": row.latest_observation, "target": "Data Quality Center",
                                  "text": (f"{row.series} contains {count} missing values.",
                                           f"{row.series} contient {count} valeurs manquantes.")}
    if report is not None:
        cfg = report.config
        identifier = f"report|{report.generated_date}|{cfg!r}"
        events[identifier] = {"severity": "info", "date": report.generated_date, "target": "Financial Reports",
                              "text": ("A financial report is ready in this session.",
                                       "Un rapport financier est disponible dans cette session.")}
    return events


def mark_notification(identifier, read=True):
    seen = set(st.session_state.get("workspace-notification-read", ()))
    if read:
        seen.add(identifier)
    else:
        seen.discard(identifier)
    st.session_state["workspace-notification-read"] = seen


def render_notifications(tables, monthly):
    st.subheader(_say("Notifications", "Notifications"))
    st.caption(_say("Events use the loaded data and this session’s reports.",
                   "Les événements proviennent des données chargées et des rapports de cette session."))
    saved = st.session_state.get("financial_report")
    events = notification_events(tables, monthly, saved[0] if saved else None)
    seen = set(st.session_state.get("workspace-notification-read", ()))
    status_labels = {"all": _say("All", "Toutes"), "unread": _say("Unread", "Non lues"), "read": _say("Read", "Lues")}
    status = st.radio(_say("Notification status", "État des notifications"), tuple(status_labels),
                      format_func=status_labels.get, horizontal=True)
    matches = [(identifier, entry) for identifier, entry in events.items()
               if status == "all" or (identifier in seen) == (status == "read")]
    if not matches:
        st.info(_say("No matching notifications.", "Aucune notification correspondante."))
    for index, (identifier, entry) in enumerate(matches):
        with st.container(border=True):
            text = f"{entry['date']} · {entry['text'][_language()]}"
            if entry["severity"] == "warning":
                st.warning(text)
            else:
                st.info(text)
            left, right = st.columns(2)
            with left:
                _shortcut(entry["target"], key=f"inbox-evidence-{index}")
            with right:
                read = identifier in seen
                st.button(_say("Mark unread", "Marquer non lue") if read else _say("Mark read", "Marquer lue"),
                          on_click=mark_notification, args=(identifier, not read), key=f"inbox-status-{index}")
