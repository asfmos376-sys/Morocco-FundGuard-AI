"""Contextual market findings and navigation for existing financial views."""
from dataclasses import dataclass
from datetime import date

import pandas as pd
import streamlit as st

from src.branding import date_label, number
from src.connected_intelligence import market_summary, movement_claim
from src.detection_coverage import coverage
from src.executive_workspace import _navigate
from src.validation import CATEGORY, DATE

JOURNEYS = {
    "decline": ("Executive Dashboard", "Subscriptions & redemptions", "Historical analysis",
                "Portfolio composition", "Data Quality Center", "FundCopilot"),
    "signal": ("Executive Dashboard", "AI Investigation Center", "Data Quality Center",
               "Historical Anomalies", "FundCopilot"),
    "flow": ("Executive Dashboard", "Subscriptions & redemptions", "Historical analysis", "FundCopilot"),
    "scenario": ("Scenario Studio", "Stress tests", "FundCopilot"),
}
LABELS = {
    "Subscriptions & redemptions": "Examiner les souscriptions et les rachats",
    "Historical analysis": "Comparer les périodes disponibles",
    "Portfolio composition": "Examiner la composition du portefeuille",
    "Data Quality Center": "Vérifier les sources et la couverture",
    "Historical Anomalies": "Examiner les signaux historiques mensuels",
    "FundCopilot": "Ouvrir l’Assistant RASSID",
    "AI Investigation Center": "Examiner les preuves du signal",
    "Stress tests": "Examiner les chocs de valorisation compatibles",
}
REASONS = {
    "Subscriptions & redemptions": "Les flux publiés permettent de comparer les souscriptions et les rachats sur le même rapport.",
    "Historical analysis": "L’historique situe le mouvement parmi les publications comparables.",
    "Portfolio composition": "Les classes d’actifs renseignent sur la concentration des expositions.",
    "Data Quality Center": "La couverture et les références sources établissent quelles observations sont exploitables.",
    "Historical Anomalies": "Les bilans mensuels permettent une investigation complémentaire sur la fréquence mensuelle.",
    "FundCopilot": "L’Assistant peut retrouver des données et sources supplémentaires à partir du périmètre affiché.",
    "Stress tests": "Les tests de résistance isolent les effets d’une hypothèse de valorisation sur une exposition compatible.",
}


@dataclass(frozen=True)
class Journey:
    objective: str
    version: str | None
    category: str
    start: str
    end: str
    frequency: str = "weekly"

    def __post_init__(self):
        if (self.objective not in JOURNEYS or self.frequency != "weekly"
                or not self.category or date.fromisoformat(self.start) > date.fromisoformat(self.end)):
            raise ValueError("Périmètre du parcours invalide.")


def open_step(journey, destination, origin=None):
    if isinstance(journey, Journey) and destination in JOURNEYS[journey.objective]:
        saved = st.session_state.get("rassid-journey")
        completed = st.session_state.get("rassid-journey-completed", ()) if saved == journey else ()
        if origin in JOURNEYS[journey.objective]:
            st.session_state["rassid-journey-completed"] = tuple(dict.fromkeys((*completed, origin)))
        st.session_state["rassid-journey"] = journey
        _navigate(destination)


def start_signal_journey(evidence, status):
    st.session_state["workspace-investigation"] = (evidence, status)
    end = pd.Timestamp(evidence.report_date)
    start = end - pd.Timedelta(days=7)
    open_step(Journey("signal", status["version"], evidence.category,
                      start.date().isoformat(), end.date().isoformat()), "AI Investigation Center", "Executive Dashboard")


def render_journey(route, *, journey=None, version=None, monthly_available=True):
    journey = journey or st.session_state.get("rassid-journey")
    if not isinstance(journey, Journey) or journey.version != version:
        return
    steps = tuple(step for step in JOURNEYS[journey.objective]
                  if monthly_available or step != "Historical Anomalies")
    if route not in steps:
        return
    index = steps.index(route)
    with st.expander("Votre parcours d’analyse", expanded=index == 0):
        st.write(f"Étape {index + 1} sur {len(steps)} · {journey.category} · Hebdomadaire · {journey.start} → {journey.end}")
        if st.session_state.get("rassid-journey") == journey:
            completed = st.session_state.get("rassid-journey-completed", ())
            if completed:
                st.caption("Étapes terminées · " + " · ".join(LABELS.get(step, "Tableau de bord") for step in completed))
        if index:
            st.caption("Périmètre de départ conservé ici. Vérifiez les dates, la fréquence et la catégorie dans les contrôles de cette page.")
        if route == "AI Investigation Center":
            st.caption("Le signal compare la variation à une référence historique. "
                       "Vérifiez la valeur observée, le seuil et la couverture avant de résumer le résultat.")
        if route == "Historical Anomalies":
            st.info("Cette page examine des bilans mensuels. Choisissez explicitement un indicateur et des mois compatibles avec votre investigation.")
        if route == "FundCopilot":
            prompt = (f"Tendance historique hebdomadaire de l’actif net pour {journey.category} "
                      f"du {journey.start} au {journey.end}. Indique les sources.")
            st.code(prompt, language=None)
            if st.button("Poser cette question à l’Assistant", key="journey-ask"):
                st.session_state["rassid-journey-question"] = prompt
        if index + 1 < len(steps):
            destination = steps[index + 1]
            st.write(f"Prochaine analyse : {LABELS[destination]}.")
            st.caption(REASONS.get(destination, "Examiner la variation et sa référence statistique."))
            st.button(LABELS[destination], on_click=open_step, args=(journey, destination, route),
                      key=f"journey-{route}-{destination}")


@st.cache_data(max_entries=4, show_spinner=False)
def cached_market_summary(tables, version):
    return market_summary(tables)


def render_market_summary(tables, status, alerts):
    summary = cached_market_summary(tables, status["version"])
    if summary is None:
        return
    market, movements, flows, extremes, flow_source = summary
    day = date_label(market.date, french=True)
    fmt = lambda value: number(value, french=True)
    format_day = lambda value: date_label(value, french=True)
    st.subheader("L’essentiel du marché")
    st.caption(f"Rapport hebdomadaire du {day} · montants à l’échelle du classeur.")
    st.write(movement_claim(market, fmt, format_day).text)
    for movement in movements:
        st.write(movement_claim(movement, fmt, format_day).text)
    st.write(" · ".join(f"{label} : {'indisponible' if value is None else fmt(value)}"
                        for label, value in zip(("Souscriptions", "Rachats", "Flux nets"), flows, strict=True)))
    if extremes:
        st.caption("Flux nets par catégorie, principaux écarts à zéro · " +
                   " · ".join(f"{category} : {fmt(value)}" for category, value, _, _ in extremes))
    latest_alerts = alerts.loc[alerts[DATE].eq(market.date)]
    if not latest_alerts.empty:
        st.write("Signaux statistiques au dernier rapport · " + ", ".join(latest_alerts[CATEGORY].astype(str)))
    focus = next((row for row in movements if row.absolute < 0), market)
    objective = "decline" if focus.absolute is not None and focus.absolute < 0 else "flow"
    st.caption("Suivi : vérifier la persistance des mouvements au prochain rapport. "
               "Les variations d’actif net et les flux publiés ne suffisent pas à établir une cause.")
    if market.previous_date is not None and latest_alerts.empty:
        days = (market.date - market.previous_date).days
        if days != 7:
            st.caption("Le décalage entre les deux publications rend le dernier rapport inéligible "
                       "au score de variation sur sept jours.")
    with st.expander("Preuves et limites"):
        st.write("Faits observés · la comparaison couvre les publications consécutives espacées de 4 à 10 jours. "
                 "Le détecteur hebdomadaire exige exactement sept jours. "
                 "Une valeur manquante reste indisponible.")
        for row in (market, *movements):
            st.text(f"{row.category} · " + " / ".join(f"{source}, ligne {line}" for source, line in row.sources))
        if flow_source:
            st.text(f"Flux · {flow_source[0]}, ligne {flow_source[1]}")
        for category, _, source, line in extremes:
            st.text(f"Flux · {category} · {source}, ligne {line}")
    journey = Journey(objective, status["version"], focus.category,
                      str((focus.previous_date or market.date).date()), str(market.date.date()))
    render_journey("Executive Dashboard", journey=journey, version=status["version"])


def render_coverage(audit, available, methodology, key):
    with st.expander("Couverture et audit des anomalies"):
        st.caption(f"Observations disponibles avant filtre : {available}. {methodology}")
        counts = coverage(audit)
        st.write(" → ".join(f"{key} : {counts[key]}" for key in
                            ("Périmètre", "Éligibles", "Analysées", "Signaux candidats", "Signaux retenus")))
        st.caption("Chaque observation est comptée une seule fois dans le bilan. Le tableau par méthode "
                   "compte séparément les événements. Les signaux franchissant le seuil sont retenus directement.")
        for label, value in counts.items():
            if label in ("Couverture d’analyse", "Couverture d’éligibilité", "Taux de signalement"):
                value = "indisponible" if value is None else f"{number(100 * value, french=True)} %"
            st.text(f"{label} · {value}")
        if not audit.empty:
            breakdown = audit.groupby(["categorie", "methode"]).agg(
                début=("date", "min"), fin=("date", "max"), éligibles=("eligible", "sum"),
                analysées=("analyse", "sum"), signaux=("signal", "sum"),
            ).reset_index()
            st.dataframe(breakdown, hide_index=True)
        export = audit.assign(id_observation=audit.categorie + "|" + audit.date.astype(str) + "|" + audit.indicateur)
        st.download_button("Télécharger l’audit CSV", export.to_csv(index=False).encode("utf-8-sig"),
                           "audit-anomalies.csv", "text/csv", key=f"audit-{key}")
