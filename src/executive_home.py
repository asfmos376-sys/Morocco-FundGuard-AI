"""Premium landing page derived from the current verified weekly series."""
from html import escape

import pandas as pd
import plotly.express as px
import streamlit as st

from src.branding import LOGO_IMAGE, SUBTITLE, date_label, number
from src.anomalies import ANOMALY, DEFAULT_THRESHOLD, OBSERVED, SCORE, STATUS
from src.data_loader import AMOUNT, ASSETS, FLOWS, VARIATIONS
from src.dataset_status import describe, weekly_freshness
from src.connected_view import compact_parts, render_market_summary, render_coverage, start_signal_journey
from src.detection_coverage import weekly_audit
from src.executive_workspace import _language, _navigate, _say
from src.explanations import baseline_for
from src.investigation import build_evidence
from src.metrics import NET_FLOW, TOTAL, add_net_flows
from src.risk_radar import score_radar
from src.smartflow import CALCULATED
from src.validation import CATEGORY, DATE
from src.workspace_design import CYAN, EMERALD, style_financial_chart

STYLE = """
<style>
.st-key-executive_shell {
  background:#080F1C; color:#F1F5F9; padding:clamp(1rem,3vw,2rem);
  border:1px solid #243348; border-radius:1.2rem;
}
.st-key-executive_shell h1,.st-key-executive_shell h2,
.st-key-executive_shell h3,.st-key-executive_shell label,
.st-key-executive_shell div[data-testid="stCaptionContainer"] p,
.st-key-executive_shell [data-testid="stRadio"] p,
.st-key-executive_shell summary {color:#F1F5F9;}
.st-key-executive_shell [data-testid="stButton"] button {
  color:#F1F5F9; background:#111D2E; border:1px solid #243348;
  border-radius:.65rem; min-height:2.8rem; white-space:normal;
}
.st-key-executive_shell [data-testid="stButton"] button[kind="primary"] {
  background:#00D9A5; color:#080F1C; border-color:#00D9A5;
}
.st-key-executive_shell .fg-hero {
  position:relative; isolation:isolate; overflow:hidden; border-radius:.8rem;
  background:linear-gradient(105deg,rgba(0,217,165,.08),transparent 65%);
  border-bottom:1px solid #243348;padding:.45rem .75rem;
  display:flex;align-items:center;gap:clamp(.65rem,2vw,1.2rem);
}
.st-key-executive_shell .fg-hero::after {
  content:"";position:absolute;inset:0 0 0 auto;width:19%;z-index:-1;opacity:.26;
  background:
    repeating-linear-gradient(45deg,transparent 0 12px,#D4AF37 12px 13px,transparent 13px 22px),
    repeating-linear-gradient(-45deg,transparent 0 12px,#00D9A5 12px 13px,transparent 13px 22px);
  mask-image:linear-gradient(to left,#000,transparent);
}
.st-key-executive_shell .fg-hero img {display:block;width:clamp(96px,12vw,155px);height:auto;flex:none;}
.st-key-executive_shell .fg-heading {margin:0;padding:0;font-size:clamp(.92rem,2vw,1.65rem);line-height:1.22;color:#F1F5F9}
.st-key-executive_shell .fg-kpis {display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:.75rem;margin:.65rem 0;}
.st-key-executive_shell .fg-kpi {background:linear-gradient(145deg,#14253A,#111D2E 70%);border:1px solid #243348;border-radius:.8rem;padding:.65rem .8rem;min-width:0;}
.st-key-executive_shell .fg-kpi:first-child {border-top-color:#00D9A5;}
.st-key-executive_shell .fg-kpi:nth-child(3) {border-top-color:#38BDF8;}
.st-key-executive_shell .fg-kpi:last-child {border-top-color:#F59E0B;}
.st-key-executive_shell .fg-name,.st-key-executive_shell .fg-note {color:#94A3B8;font-size:.88rem;line-height:1.4;}
.st-key-executive_shell .fg-number {color:#F1F5F9;font-size:clamp(1.15rem,2.2vw,1.65rem);font-weight:650;font-variant-numeric:tabular-nums;margin:.26rem 0;overflow-wrap:anywhere;}
.st-key-executive_shell .fg-alert {border-left:.18rem solid #F59E0B;padding:.45rem .7rem;color:#F1F5F9;background:#111D2E;border-radius:.25rem;}
.st-key-executive_shell .fg-brief {display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.55rem;}
.st-key-executive_shell .fg-brief-card {background:#111D2E;border:1px solid #243348;border-radius:.65rem;padding:.6rem .8rem;}
.st-key-executive_shell .fg-brief-card h3 {font-size:.84rem;color:#A8B8CD;margin:0 0 .15rem;padding:0;}
.st-key-executive_shell .fg-brief-card strong {color:#72E4C4;font-size:.98rem;}
.st-key-executive_shell .fg-brief-card p {margin:.15rem 0 0;color:#D1DDEB;font-size:.83rem;line-height:1.4;}
.st-key-executive_shell .fg-freshness {display:flex;flex-wrap:wrap;gap:.15rem 1rem;font-size:.82rem;color:#A8B8CD;}
@media(max-width:1000px){.st-key-executive_shell .fg-kpis {grid-template-columns:repeat(2,minmax(0,1fr));}}
@media(max-width:540px){
 .st-key-executive_shell .fg-kpi {padding:.45rem;}
 .st-key-executive_shell .fg-kpi .fg-note {font-size:.73rem;}
 .st-key-executive_shell .fg-brief {grid-template-columns:1fr;}
}
</style>
"""


@st.cache_data(max_entries=4, show_spinner=False)
def _weekly_signals(assets):
    return score_radar(assets, CALCULATED, DEFAULT_THRESHOLD)


def _card(label, value, detail, full=None):
    title = f' title="{escape(full)}"' if full else ""
    return (f'<article class="fg-kpi"{title}><div class="fg-name">{escape(label)}</div>'
            f'<div class="fg-number">{escape(value)}</div><div class="fg-note">{escape(detail)}</div></article>')


def _amount(value, date_label):
    scale = _say("Workbook scale", "Échelle du classeur")
    if pd.isna(value):
        return "—", f"{date_label} · {scale}", None
    compact, units = compact_parts(value)
    return compact, f"{units} · {date_label}", f"{number(value, french=_language())} · {scale}"


def render_executive_home(tables, status, original_status=None):
    if original_status is None:
        original_status = {"observation": status.get("original_observation", status["observation"])}
    market = tables[ASSETS].loc[lambda data: data[CATEGORY].eq(TOTAL)].sort_values(DATE)
    with st.container(key="executive_shell"):
        st.html(STYLE)
        title = _say("Moroccan Financial Intelligence Platform", SUBTITLE)
        st.html(f'<header class="fg-hero">{LOGO_IMAGE}<h1 class="fg-heading">{escape(title)}</h1></header>')
        freshness = weekly_freshness(tables, status, original_status)
        active = date_label(status["observation"], french=_language())
        known = date_label(freshness["official"], french=_language())
        age = freshness["age"]
        age_label = "" if age is None else f" · {age} {_say('days old', 'j')}"
        approval = (_say("Approved active data", "Version active approuvée") if status["status"] == "approved"
                    else _say("Active validated baseline", "Référence validée active"))
        pending = (", ".join(date_label(day, french=_language()) for day in freshness["pending"])
                   if freshness["pending"] else
                   _say("None staged", "Aucune en attente") if freshness["staging"] == "verified" else
                   _say("Staging unavailable", "Dépôt indisponible") if freshness["staging"] == "unavailable" else
                   _say("No staging manifest", "Aucun manifeste local"))
        freshness_parts = (f"{approval} · {active}{age_label}",
                           f"{_say('Latest known official report', 'Dernier rapport officiel connu')} · {known}",
                           f"{_say('Unapproved updates', 'Mises à jour non approuvées')} · {pending}")
        st.html('<div class="fg-freshness">' + "".join(f"<span>{escape(part)}</span>" for part in freshness_parts) + "</div>")
        if market.empty:
            st.info(_say("No published market total is available.", "Le total publié du marché est indisponible."))
            return
        latest = market.iloc[-1]
        day = latest[DATE]
        french = _language()
        observation = date_label(day, french=french)
        flows = add_net_flows(tables[FLOWS])
        flow = flows.loc[flows[CATEGORY].eq(TOTAL) & flows[DATE].eq(day), NET_FLOW]
        net = flow.iloc[0] if len(flow) == 1 else None
        scored = _weekly_signals(tables[ASSETS])
        recent = market[DATE].tail(8)
        alerts = scored.loc[scored[DATE].isin(recent) & scored[STATUS].eq(ANOMALY)
                            & scored[CATEGORY].ne(TOTAL)].sort_values(DATE, ascending=False)
        variation = latest[VARIATIONS[0]]
        cards = (
            (_say("Market net assets", "Actif net total"), *_amount(latest[AMOUNT], observation)),
            (_say("Published report change", "Variation publiée"),
             f"{number(variation, signed=True, french=french)}{' %' if french else '%'}" if pd.notna(variation) else "—", observation),
            (_say("Reported net flow", "Flux nets"), *_amount(net, observation)),
            (_say("Statistical signals to monitor", "Signaux statistiques à surveiller"), number(len(alerts), 0, french=french),
             f"{date_label(recent.iloc[0], french=french)} → {observation}"),
        )
        st.html('<div class="fg-kpis">' + "".join(_card(*items) for items in cards) + "</div>")
        render_market_summary(tables, status, alerts)
        with st.expander(_say("Dataset and publication status", "Version des données et état des publications")):
            st.caption(describe(status, french))
            st.caption(_say("Official date reflects reports verified locally. The dashboard does not poll the publisher.",
                            "La date officielle reflète les rapports vérifiés localement. Aucun contrôle en direct du site de publication."))
        st.subheader(_say("Continue analysis", "Poursuivre l’analyse"))
        actions = (("Explore Market", "Explorer le marché", "Market Intelligence"),
                   ("Investigate Risk", "Analyser les risques", "Risk Command Center"),
                   ("Ask RASSID", "Interroger RASSID", "FundCopilot"))
        for column, (en, fr, destination) in zip(st.columns(3), actions, strict=True):
            column.button(_say(en, fr), on_click=_navigate, args=(destination,), key=f"home-action-{destination}",
                          width="stretch", type="primary" if destination == "Market Intelligence" else "secondary")
        st.subheader(_say("Market evolution", "Évolution du marché"))
        selected = market.tail(24)
        figure = px.line(selected, x=DATE, y=AMOUNT, labels={
            DATE: _say("Report date", "Date du rapport"), AMOUNT: _say("Net assets · workbook scale", "Actifs nets · échelle du classeur"),
        }, color_discrete_sequence=[EMERALD])
        figure.update_traces(connectgaps=False, line_width=2.5,
                             hovertemplate=("%{x|%d/%m/%Y}" if french else "%{x|%Y-%m-%d}") + "<br>%{y:,.2f}<extra></extra>")
        style_financial_chart(figure)
        figure.update_layout(height=345, margin=dict(t=12, b=45, l=50, r=16))
        figure.update_xaxes(tickformat="%d/%m/%Y" if french else "%Y-%m-%d", showspikes=True, spikecolor=CYAN, spikethickness=1)
        figure.update_yaxes(rangemode="normal", tickformat=".3s")
        if french:
            figure.update_layout(separators=", ")
        st.plotly_chart(figure, width="stretch", theme=None, key="executive-market-trend")
        st.subheader(_say("Recent statistical signals", "Signaux statistiques récents"))
        if alerts.empty:
            st.info(_say("No category alerts in the latest eight available reports.",
                         "Aucune alerte par catégorie dans les huit derniers rapports disponibles."))
        else:
            for index, (_, row) in enumerate(alerts.head(3).iterrows()):
                label = f"{row[CATEGORY]} · {date_label(row[DATE], french=french)} · {number(row[OBSERVED], signed=True, french=french)} % · Z {number(row[SCORE], signed=True, french=french)}"
                observation_col, action_col = st.columns([4, 2], vertical_alignment="center")
                observation_col.html(f'<div class="fg-alert">{escape(label)}</div>')
                evidence = build_evidence(row, CALCULATED, DEFAULT_THRESHOLD, baseline_for(scored, row))
                action_col.button(_say(f"Investigate {row[CATEGORY]}", f"Examiner {row[CATEGORY]}"),
                          key=f"home-alert-{index}", on_click=start_signal_journey, args=(evidence, status))
        st.caption(_say("These are deviations from the statistical baseline.",
                        "Ces signaux indiquent des écarts à la référence statistique."))
        render_coverage(weekly_audit(scored, status["version"], DEFAULT_THRESHOLD), len(scored),
                        "Variation sur sept jours. Médiane et MAD sur les 26 dernières variations valides, "
                        "avec au moins huit références et un seuil |Z| > 3,5.", "weekly")
