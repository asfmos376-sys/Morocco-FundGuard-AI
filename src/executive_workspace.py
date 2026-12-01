"""Bilingual V3 executive workspace and session notification inbox."""
import pandas as pd
import streamlit as st

from src.branding import date_label
from src.copilot_language import normalize
from src.data_quality import inventory

WORKSPACE_TAB = "fg-v3-workspace-tab"
MODULES = {
    "Historical analysis": ("Historical analysis", "Analyse historique", "history tendances"),
    "Correlation analysis": ("Correlation analysis", "Analyse des corrélations", "correlation"),
    "Stress tests": ("Stress tests", "Tests de résistance", "stress chocs"),
    "Report configuration": ("Report configuration", "Configuration des rapports", "report configuration"),
    "Downloads": ("Downloads", "Téléchargements", "exports pdf csv json"),
    "Official sources": ("Official sources", "Sources officielles", "sources workbooks"),
    "Dataset versions": ("Dataset versions", "Versions des données", "versions snapshot rollback"),
    "Reconciliation": ("Financial reconciliation", "Réconciliation financière", "audit rapprochement"),
    "Update history": ("Update history", "Historique des mises à jour", "history releases"),
    "Overview": ("FundPulse", "Analyse du marché", "market assets actifs nets overview"),
    "Performance indices": ("Performance indices", "Indices de performance", "index rendement"),
    "Subscriptions & redemptions": ("Subscriptions and redemptions", "Analyse des flux", "cash flows flux"),
    "Portfolio composition": ("Portfolio composition", "Analyse des portefeuilles", "assets portefeuille actifs"),
    "SmartFlow": ("SmartFlow", "Surveillance des flux", "weekly signals alertes hebdomadaires"),
    "Explainable AI": ("Explainable AI", "IA explicable", "explanation explication"),
    "FundCopilot": ("Assistant RASSID", "Assistant RASSID", "assistant Gemini"),
    "Predictive Analytics": ("Predictive Analytics", "Analyse prédictive", "prediction"),
    "Risk Radar": ("Risk Radar", "Radar de risque", "heatmap signal"),
    "AI Investigation Center": ("AI Investigation Center", "Centre d’investigation IA", "investigate enquête"),
    "Forecast Lab": ("Forecast Lab", "Laboratoire de prévision", "backtesting forecast"),
    "Scenario Studio": ("Scenario Studio", "Laboratoire de scénarios", "stress choc"),
    "Historical Anomalies": ("Historical Anomalies", "Détection des anomalies", "isolation forest alertes"),
    "Financial Reports": ("Financial Reports", "Rapports financiers intelligents", "pdf csv reporting"),
    "Data Quality Center": ("Data Quality Center", "Qualité des données", "audit sources revision"),
    "Market Intelligence": ("Market Intelligence", "Analyse du marché", "history correlation concentration flux"),
    "Risk Command Center": ("Risk Command Center", "Centre de surveillance des risques", "monitor risk risque"),
    "Notifications": ("Notifications", "Notifications", "inbox alertes"),
}


def _language():
    return st.session_state.get("workspace-ui-language", "Français") == "Français"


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
            text = f"{date_label(entry['date'], french=_language())} · {entry['text'][_language()]}"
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
