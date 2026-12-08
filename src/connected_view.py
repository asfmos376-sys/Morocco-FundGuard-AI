"""Contextual market findings and navigation for existing financial views."""
from dataclasses import dataclass
from datetime import date
from html import escape

import pandas as pd
import streamlit as st

from src.branding import date_label, number
from src.connected_intelligence import category_contributions, market_summary
from src.data_loader import ASSETS, PROVENANCE
from src.detection_coverage import coverage
from src.executive_workspace import _language, _navigate, _say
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
    summary = market_summary(tables)
    return (summary, category_contributions(tables[ASSETS], summary[0])) if summary else (None, None)


def compact_parts(value, *, signed=False):
    if pd.isna(value):
        return "—", ""
    for scale, label in ((1e9, _say("bn units", "Md unités")), (1e6, _say("m units", "M unités")),
                         (1e3, _say("k units", "k unités")), (1, _say("units", "unités"))):
        if abs(value) >= scale or scale == 1:
            return number(value / scale, french=_language(), signed=signed), label


def compact_amount(value, *, signed=False):
    return " ".join(filter(None, compact_parts(value, signed=signed)))


def _brief_card(label, headline, detail, exact=None):
    tooltip = f' title="{escape(exact)}"' if exact else ""
    return (f'<article class="fg-brief-card"{tooltip}><h3>{escape(label)}</h3>'
            f'<strong>{escape(headline)}</strong><p>{escape(detail)}</p></article>')


def render_market_summary(tables, status, alerts):
    summary, contributions = cached_market_summary(tables, status["version"])
    if summary is None:
        return
    market, movements, flows, extremes, flow_source = summary
    french = _language()
    format_day = lambda value: date_label(value, french=french)
    fmt = lambda value: "—" if value is None else number(value, french=french)
    st.subheader("L’essentiel du marché")
    st.caption(_say("Weekly OPCVM reports · workbook units, currency unspecified.",
                    "Rapports hebdomadaires OPCVM · unités du classeur, devise non précisée."))
    days = (market.date - market.previous_date).days if market.previous_date is not None else None
    comparison = (f"{format_day(market.previous_date)} → {format_day(market.date)} · {days} {_say('days', 'jours')}"
                  if days is not None else _say("Comparable prior report unavailable.", "Rapport précédent comparable indisponible."))
    leading = [row for row in contributions or () if row[1]][:3]
    if market.absolute and leading:
        offset = next((row for row in contributions if row[1] * market.absolute < 0), None)
        if offset is not None and offset not in leading:
            leading = [*leading[:2], offset]
    leading_text = " · ".join(f"{category} {compact_amount(delta, signed=True)}" +
                              (f" ({number(share, french=french, signed=True)} %)" if share is not None else "")
                              for category, delta, share in leading)
    if contributions is None:
        leading_text = _say("Breakdowns could not be reconciled across both dates.",
                            "Ventilations non réconciliables sur les deux dates.")
    elif not leading_text:
        leading_text = _say("No category movement.", "Aucun mouvement par catégorie.")
    elif leading[0][2] is None:
        leading_text += _say(" · Aggregate change too small for shares.", " · Variation totale trop faible pour calculer les parts.")
    flow_line = " · ".join(f"{label} {compact_amount(value)}"
                           for label, value in zip((_say("Subscriptions", "Souscriptions"), _say("Redemptions", "Rachats")),
                                                   flows[:2], strict=True))
    latest_alerts = alerts.loc[alerts[DATE].eq(market.date)]
    vigilance = (_say("Seven-day score unavailable for this interval.", "Score à sept jours indisponible sur cet intervalle.")
                 if days != 7 else _say("Check whether the movement persists in the next report.",
                                        "Vérifier si le mouvement se prolonge au prochain rapport."))
    if not latest_alerts.empty:
        vigilance = _say("Signals to review: ", "Signaux à examiner : ") + ", ".join(latest_alerts[CATEGORY].astype(str))
    elif leading and leading[0][2] is not None:
        vigilance += _say(f" Track whether {leading[0][0]} continues to dominate the change.",
                          f" Suivre le poids de la catégorie {leading[0][0]} dans les prochains écarts.")
    headline = compact_amount(market.absolute, signed=True)
    if market.relative is not None:
        headline += f" · {number(market.relative, french=french, signed=True)} %"
    cards = (
        _brief_card(_say("Market dynamics", "Dynamique du marché"), headline, comparison,
                    f"{fmt(market.previous)} → {fmt(market.current)} · Δ {fmt(market.absolute)}"),
        _brief_card(_say("Main contributions", "Principales contributions"),
                    _say("Category changes", "Écarts par catégorie"), leading_text,
                    " · ".join(f"{category}: {fmt(delta)}" for category, delta, _ in leading)),
        _brief_card(_say("Capital flows", "Dynamique des flux"),
                    f"{_say('Net flow', 'Flux net')} · {compact_amount(flows[2], signed=True)}", flow_line,
                    " / ".join(fmt(value) for value in flows)),
        _brief_card(_say("Watch points", "Points de vigilance"), _say("Next report", "Prochain rapport"), vigilance),
    )
    st.html('<div class="fg-brief">' + "".join(cards) + "</div>")
    focus = market if market.absolute is None or market.absolute >= 0 else next(
        (row for row in movements if row.absolute < 0), market)
    objective = "decline" if focus.absolute is not None and focus.absolute < 0 else "flow"
    journey = Journey(objective, status["version"], focus.category,
                      str((focus.previous_date or market.date).date()), str(market.date.date()))
    st.button(_say("Recommended investigation · review flows", "Investigation recommandée · examiner les flux"),
              on_click=open_step, args=(journey, "Subscriptions & redemptions", "Executive Dashboard"),
              key="brief-investigate")
    with st.expander("Preuves et limites"):
        st.write("Les contributions mesurent les écarts comptables entre deux ventilations rapprochées. "
                 "Les flux publiés et les variations d’actifs ne permettent pas d’établir une cause économique. "
                 "La comparaison couvre les rapports espacés de 4 à 10 jours. Le détecteur exige exactement sept jours.")
        evidence = [{"categorie": row.category, "date": row.date, "date_precedente": row.previous_date,
                     "precedent": row.previous, "actuel": row.current, "ecart": row.absolute, "variation_pct": row.relative}
                    for row in (market, *movements)]
        if contributions is not None:
            assets = tables[ASSETS].set_index([CATEGORY, DATE])
            for name, delta, share in contributions:
                previous = assets.loc[(name, market.previous_date)]
                current = assets.loc[(name, market.date)]
                evidence.append({"categorie": name, "indicateur": "Contribution à la variation d’actif net",
                                 "date": market.date, "date_precedente": market.previous_date,
                                 "ecart": delta, "part_ecart_pct": share,
                                 "source": current[PROVENANCE[2]], "ligne": current[PROVENANCE[3]],
                                 "source_precedente": previous[PROVENANCE[2]], "ligne_precedente": previous[PROVENANCE[3]]})
        evidence.extend({"categorie": "TOTAL", "date": market.date, "indicateur": label, "actuel": value}
                        for label, value in zip(("Souscriptions", "Rachats", "Flux nets"), flows, strict=True))
        evidence.extend({"categorie": category, "date": market.date, "indicateur": "Flux nets",
                         "actuel": value, "source": source, "ligne": line}
                        for category, value, source, line in extremes)
        exact = pd.DataFrame(evidence)
        st.dataframe(exact, hide_index=True)
        st.download_button("Télécharger les montants exacts", exact.to_csv(index=False).encode("utf-8-sig"),
                           "synthese-opcvm.csv", "text/csv")
        for row in (market, *movements):
            st.text(f"{row.category} · " + " / ".join(f"{source}, ligne {line}" for source, line in row.sources))
        if flow_source:
            st.text(f"Flux · {flow_source[0]}, ligne {flow_source[1]}")
        for category, _, source, line in extremes:
            st.text(f"Flux · {category} · {source}, ligne {line}")


def render_coverage(audit, available, methodology, key):
    with st.expander("Couverture et audit des anomalies"):
        counts = coverage(audit)
        scope = counts["Périmètre"]
        for column, label in zip(st.columns(2), ("Couverture d’analyse", "Taux de signalement"), strict=True):
            value = counts[label]
            column.metric(label, "—" if value is None else f"{number(100 * value)} %")
        funnel = []
        for label in ("Périmètre", "Éligibles", "Analysées", "Signaux retenus"):
            value = counts[label]
            width = 100 * value / scope if scope else 0
            funnel.append(f'<div style="display:grid;grid-template-columns:minmax(7.5rem,1fr) 2fr 3rem;'
                          f'align-items:center;gap:.5rem;margin:.35rem 0"><span>{escape(label)}</span>'
                          f'<div aria-hidden="true" style="height:.5rem;background:#243348;border-radius:1rem">'
                          f'<div style="height:100%;width:{width:.3f}%;background:#00B688;border-radius:inherit"></div>'
                          f'</div><strong style="text-align:right">{value}</strong></div>')
        st.html("".join(funnel))
        st.caption(f"{counts['Détection indisponible']} sans score · "
                   f"{counts['Analysées sans signal']} analysées sans signal.")
        if not audit.empty:
            reasons = (audit.loc[~audit.analyse].groupby(["motif_detail", "methode"]).size()
                       .rename("Événements sans score").reset_index()
                       .rename(columns={"motif_detail": "Motif", "methode": "Méthode"}))
            if not reasons.empty:
                st.dataframe(reasons, hide_index=True)
        with st.expander("Méthodologie et détail par catégorie"):
            st.caption(f"{available} observations disponibles avant filtre. {methodology}")
            st.caption("Le funnel compte chaque observation une fois. Le détail par méthode compte ses événements. "
                       "Les signaux candidats franchissant le seuil sont tous retenus.")
            if not audit.empty:
                breakdown = audit.groupby(["categorie", "methode"]).agg(
                    début=("date", "min"), fin=("date", "max"), éligibles=("eligible", "sum"),
                    analysées=("analyse", "sum"), signaux=("signal", "sum"),
                ).reset_index()
                st.dataframe(breakdown, hide_index=True)
        export = audit.assign(id_observation=audit.categorie + "|" + audit.date.astype(str) + "|" + audit.indicateur)
        st.download_button("Télécharger l’audit CSV", export.to_csv(index=False).encode("utf-8-sig"),
                           "audit-anomalies.csv", "text/csv", key=f"audit-{key}")
