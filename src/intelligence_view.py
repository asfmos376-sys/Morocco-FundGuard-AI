"""Shared Market Intelligence views powered by FundCopilot tools."""
import json

import pandas as pd
import plotly.express as px
import streamlit as st

from src.presentation import table as display_table

from src.branding import date_label, french_ui, number, translate as tr

from src.copilot_tools import FinancialTools, ToolError
from src.financial_intelligence import AGGREGATES, BENCHMARKS
from src.workspace_design import BACKGROUND, CYAN, EMERALD, GOLD, style_financial_chart


def _plot(figure):
    st.plotly_chart(style_financial_chart(figure), width="stretch", theme=None)


def _frame(rows):
    return pd.DataFrame(rows).drop(columns="sources", errors="ignore")


def _evidence(result, key):
    with st.expander(tr("Source evidence", "Sources et justificatifs")):
        display_table(pd.DataFrame(result.sources), hide_index=True)
    st.download_button(tr("Download analysis and sources", "Télécharger l’analyse et ses sources"), json.dumps({
        "method": result.method, "rows": result.rows, "tables": result.tables,
    }, ensure_ascii=False, allow_nan=False), file_name=f"{key}.json",
        mime="application/json", key=f"download-market-{key}")


def _history(result):
    frame = _frame(result.rows)
    labels = {"Reported value": "Valeur publiée", "Index (base 100)": "Indice (base 100)",
              "Change per report (%)": "Variation entre rapports (%)", "Year-over-year change (%)": "Glissement annuel (%)"}
    french = french_ui()
    metric = st.radio(tr("Historical chart measure", "Mesure de l’évolution historique"), tuple(labels),
                      format_func=lambda value: labels[value] if french else value, horizontal=True)
    key = {"Reported value": "value", "Index (base 100)": "indexed",
           "Change per report (%)": "period_growth_pct", "Year-over-year change (%)": "yoy_growth_pct"}[metric]
    if frame[key].notna().any():
        chart = px.line(frame, x="date", y=key, markers=True, labels={key: tr(metric, labels[metric]), "date": tr("Report date", "Date du rapport")}, color_discrete_sequence=[EMERALD])
        chart.update_xaxes(type="date")
        chart.update_traces(connectgaps=False)
        _plot(chart)
    else:
        st.info(tr("No observations support this measure in the selected period.", "Aucune observation disponible pour cette mesure sur la période."))
    extrema = result.tables["Extrema"]
    if extrema:
        for column, row in zip(st.columns(len(extrema)), extrema, strict=True):
            column.metric(row["extremum"].title(), number(row["value"], french=french),
                          help=f"{date_label(row['date'], french=french)} · {row['unit']}")
    st.caption(tr("Monthly year-over-year change requires both calendar-month observations inside the selected period.", "Le glissement annuel mensuel exige les deux observations calendaires dans la période sélectionnée."))
    display_table(frame, hide_index=True)


def _portfolio(result, previous=None):
    row = result.rows[0]
    hhi = row["value"]
    st.metric(tr("Asset bucket HHI", "Indice HHI par classe d’actifs"), number(hhi, 3, french=french_ui()) if hhi is not None else tr("Unavailable", "Indisponible"),
              help=tr("Based on reconciled immediate asset groups.", "Calcul fondé sur les principales classes d’actifs réconciliées."))
    frame = _frame(result.tables["Composition"])
    if previous is not None:
        past = _frame(previous.tables["Composition"])[["component", "value"]].rename(columns={"value": "prior_share"})
        frame = frame.merge(past, on="component", how="left", validate="one_to_one")
        frame["share_change_pp"] = frame.value - frame.prior_share
    if frame.value.notna().any():
        _plot(px.bar(frame, x="value", y="component", orientation="h",
                     labels={"value": tr("Share (%)", "Part (%)"), "component": tr("Asset class", "Classe d’actifs")}, color_discrete_sequence=[CYAN]))
        largest = frame.loc[frame.value.notna()].sort_values(["value", "component"], ascending=[False, True]).iloc[0]
        st.caption(f"{row['category']} · {date_label(row['date'], french=True)} · part publiée la plus élevée : "
                   f"{largest.component}, {number(largest.value, french=True)} %. "
                   "Suivre la part de cette classe dans les prochains rapports comparables.")
    st.caption(tr("Concentration describes asset groups. Differences in published asset classifications can limit comparisons.", "La concentration porte sur les classes d’actifs. Les écarts de classification peuvent limiter les comparaisons."))
    display_table(frame, hide_index=True)


def _flows(result):
    frame = _frame(result.rows)
    day = frame.loc[frame[["subscriptions", "redemptions", "value"]].notna().any(axis=1), "date"].max()
    if isinstance(day, str):
        latest = frame.loc[frame.date.eq(day)]
        chart = px.bar(latest, x="category", y=["subscriptions", "redemptions", "value"], barmode="group",
                       labels={"value": tr("Reported amount", "Montant publié"), "variable": tr("Measure", "Indicateur"),
                               "category": tr("Category", "Catégorie")}, title=date_label(day, french=french_ui()),
                       color_discrete_sequence=[EMERALD, GOLD, CYAN])
        measures = {"value": tr("Net flows", "Flux nets"),
                    "subscriptions": tr("Subscriptions", "Souscriptions"), "redemptions": tr("Redemptions", "Rachats")}
        chart.for_each_trace(lambda trace: trace.update(name=measures[trace.name]))
        _plot(chart)
    else:
        st.info(tr("No flow observations are available in this period.", "Aucune observation de flux sur cette période."))
    st.caption(tr("Amounts are presented per report because the underlying measurement interval is unspecified. "
                  "Cumulative flows are unavailable.",
                  "Les montants sont présentés par rapport. La période de mesure n’est pas précisée et les flux cumulés sont indisponibles."))
    display_table(frame.rename(columns={"value": "net_flow"}), hide_index=True)


def _correlations(result, categories):
    lookup = {}
    for row in result.rows:
        a, b = row["category"], row["comparison_category"]
        lookup[a, b] = lookup[b, a] = row
    matrix = [[lookup[a, b]["value"] for b in categories] for a in categories]
    counts = [[lookup[a, b]["sample_count"] for b in categories] for a in categories]
    report_date = tr("Report date", "Date du rapport")
    heatmap = px.imshow(matrix, x=categories, y=categories, zmin=-1, zmax=1, aspect="auto",
                        color_continuous_scale=[GOLD, BACKGROUND, CYAN], labels={"color": tr("Correlation", "Corrélation"),
                                "x": tr("Category", "Catégorie"), "y": tr("Comparison category", "Catégorie comparée")})
    heatmap.update_traces(customdata=counts, hovertemplate="%{y} · %{x}<br>r=%{z:.3f}<br>n=%{customdata}<extra></extra>")
    _plot(heatmap)
    points = _frame(result.tables["Paired changes"])
    if not points.empty:
        pairs = list(points[["category", "comparison_category"]].drop_duplicates().itertuples(index=False, name=None))
        left, right = st.selectbox(tr("Inspect category pair", "Examiner une paire de catégories"), pairs, format_func=lambda pair: " · ".join(pair))
        points = points.loc[points.category.eq(left) & points.comparison_category.eq(right)]
        _plot(px.scatter(points, x="left_change_pct", y="right_change_pct", hover_name="date",
                         labels={"left_change_pct": f"{left} (%)", "right_change_pct": f"{right} (%)"},
                         color_discrete_sequence=[CYAN]))
        rolling = _frame(result.tables["Rolling correlation"])
        if not rolling.empty:
            rolling = rolling.loc[rolling.category.eq(left) & rolling.comparison_category.eq(right)]
            _plot(px.line(rolling, x="date", y="value", labels={"date": report_date, "value": tr("Rolling correlation", "Corrélation glissante")},
                          color_discrete_sequence=[EMERALD]).update_xaxes(type="date"))
    display_table(_frame(result.rows), hide_index=True)
    st.caption(tr("Each pair uses common report intervals and at least six usable changes. Correlation does not establish causation.", "Chaque paire repose sur des périodes communes et au moins six variations exploitables. La corrélation ne démontre aucun lien de causalité."))


def render_market_intelligence(tables, monthly, selected=None):
    french = french_ui()
    st.subheader(tr("Market Intelligence", "Intelligence financière"))
    labels = {
        "Choose an analysis": "Choisir une analyse",
        "Historical trends": "Analyse historique",
        "Portfolio exposure": "Analyse des portefeuilles",
        "Capital flows": "Analyse des flux",
        "Correlations": "Analyse des corrélations",
    }
    selected = selected or st.radio(tr("Financial analysis", "Analyse financière"), tuple(labels),
                                    format_func=lambda value: labels[value] if french else value,
                                    horizontal=True, key="market-intelligence-analysis")
    if selected == "Choose an analysis":
        return
    tools = FinancialTools(tables, monthly)
    frequency = "weekly" if selected == "Capital flows" else st.radio(
        tr("Intelligence dataset", "Fréquence des données"), ("monthly", "weekly") if monthly is not None else ("weekly",), horizontal=True,
        format_func=lambda value: {"monthly": "Mensuel", "weekly": "Hebdomadaire"}[value] if french else value,
    )
    coverage = tools.execute("get_available_categories", {"frequency": frequency}).rows
    catalog = {row["category"]: row for row in coverage}
    eligible = list(catalog)
    if selected == "Portfolio exposure" and frequency == "weekly":
        eligible = [AGGREGATES[frequency]]
    if selected in ("Capital flows", "Correlations"):
        subgroups = [name for name in eligible if name != AGGREGATES[frequency]]
        categories = st.multiselect(tr("Intelligence categories", "Catégories à analyser"), subgroups, default=subgroups[:2], max_selections=4)
        if not categories or (selected == "Correlations" and len(categories) < 2):
            st.info(tr("Choose the categories for this analysis.", "Sélectionnez les catégories à analyser."))
            return
    else:
        preferred = st.session_state.get("workspace-category-focus")
        index = eligible.index(preferred) if preferred in eligible else 0
        categories = [st.selectbox(tr("Intelligence category", "Catégorie à analyser"), eligible, index=index)]
    first = min(catalog[name]["start_date"] for name in categories)
    last = max(catalog[name]["end_date"] for name in categories)
    month_range = sorted(set(monthly.loc[monthly.category.isin(categories), "date"])) if frequency == "monthly" else []
    if not month_range:
        month_range = sorted(tables["Actif_Net_OPCVM"]["Date"].dt.strftime("%Y-%m-%d").unique())
    choices = [item for item in month_range if first <= item <= last]
    scope = {"frequency": frequency}
    try:
        if selected == "Portfolio exposure":
            days = st.select_slider(tr("Exposure report comparison", "Dates de comparaison des expositions"), options=choices, value=(choices[0], choices[-1]), format_func=lambda day: date_label(day, french=french))
            result = tools.execute("analyze_portfolio_concentration", scope | {"category": categories[0], "date": days[-1]})
            prior = tools.execute("analyze_portfolio_concentration", scope | {"category": categories[0], "date": days[0]})
            _portfolio(result, prior)
            result.tables["Prior composition"] = prior.tables["Composition"]
            _evidence(result, "exposure")
            return
        quarters = 24 if frequency == "monthly" else 12
        days = st.select_slider(tr("Intelligence reporting period", "Période d’analyse"), options=choices,
                                value=(choices[max(0, len(choices) - quarters)], choices[-1]),
                                format_func=lambda day: date_label(day, french=french))
        window = scope | {"categories": categories, "start_date": days[0], "end_date": days[-1]}
        if selected == "Capital flows":
            result = tools.execute("analyze_capital_flows", window)
            _flows(result)
            if result.rows:
                latest = max(row["date"] for row in result.rows)
                for row in (row for row in result.rows if row["date"] == latest):
                    value = row["value"]
                    finding = ("flux net indisponible" if value is None else
                               "rachats supérieurs aux souscriptions" if value < 0 else
                               "souscriptions supérieures aux rachats" if value > 0 else "flux net nul")
                    st.caption(f"{row['category']} · {date_label(latest, french=True)} · {finding}. "
                               "Vérifier si le mouvement se répète sur les prochains rapports.")
        elif selected == "Historical trends":
            available = tools.execute("get_available_indicators", scope | {"category": categories[0]}).rows
            names = [row["indicator"] for row in available]
            indicator = st.selectbox(tr("Intelligence indicator", "Indicateur financier"), names, index=names.index(BENCHMARKS[frequency]))
            result = tools.execute("analyze_historical_trend", window | {"indicator": indicator})
            _history(result)
            if result.rows:
                row = max(result.rows, key=lambda item: item["date"])
                variation = row["period_growth_pct"]
                if variation is None:
                    st.caption("La variation relative du dernier rapport est indisponible pour la période sélectionnée.")
                else:
                    st.caption(f"{row['category']} · {date_label(row['date'], french=True)} · "
                               f"variation calculée : {variation:+.2f} % par rapport au rapport précédent compatible. "
                               "Cette mesure décrit l’évolution de l’indicateur sélectionné.")
        else:
            method = st.radio(tr("Correlation method", "Méthode de corrélation"), ("pearson", "spearman"),
                              format_func=str.title, horizontal=True)
            rolling = st.selectbox(tr("Rolling reports", "Nombre de rapports de la fenêtre glissante"), ("6", "12", "24"), index=1)
            result = tools.execute("calculate_correlations", window | {
                "indicator": BENCHMARKS[frequency], "method": method, "rolling_window": rolling,
            })
            _correlations(result, categories)
        _evidence(result, selected.replace(" ", "-").lower())
    except ToolError as error:
        st.info(tr(f"This analysis is unavailable for the selected scope ({error.code}).",
                   f"Cette analyse est indisponible pour le périmètre sélectionné ({error.code})."))
