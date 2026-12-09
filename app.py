"""RASSID AI dashboard for Moroccan OPCVM data."""
import pandas as pd
import plotly.express as px
import streamlit as st

from src.branding import configure_brand, date_label, french_ui, number, translate as tr
from src.data_quality import render_data_quality
from src.data_loader import (
    AMOUNT, ASSETS, COUNT, FLOWS, HOLDINGS, INDICES, REDS, SHARE, SUBS,
    VARIATIONS, WORKBOOK, load_workbook,
)
from src.metrics import NET_FLOW, TOTAL, add_net_flows, filter_records, snapshot
from src.copilot_view import render_fundcopilot
from src.copilot_tools import load_monthly
from src.executive_workspace import _navigate, _shortcut, render_notifications
from src.executive_home import render_executive_home
from src.investigation_view import render_investigation
from src.premium_ui import CHART_COLORS, kpi_cards, page_intro, section, source_badges, style_chart
from src.risk_radar import render_risk_radar
from src.scenario_view import render_scenario_studio
from src.smartflow import render_smartflow
from src.stress_view import render_stress_tests
from src.xai_view import render_explainability
from src.validation import CATEGORY, DATE
from src.dataset_status import describe, monthly_status, weekly_status
from src.weekly_distribution import resolved_tables
from src.workspace_navigation import CONTEXT, LANDING, focus_picker, language_picker, remember_legacy, render_navigation
from src.workspace_design import apply_workspace_theme, style_financial_chart

SOURCE_SCALE = "Original workbook scale (currency unspecified)"

st.set_page_config(page_title="FundPulse | Morocco FundGuard AI", layout="wide")
configure_brand()


@st.cache_data(max_entries=2)
def get_data(path, modified_at):
    return load_workbook(path)


def source(sheet, frame, unit):
    period = report_period(frame)
    st.caption(tr(f"Source · {sheet} | Report dates · {period} | Unit · {unit}",
                  f"Source · {sheet} | Dates des rapports · {period} | Unité · {unit}"))


def download(sheet, frame, key):
    st.download_button(
        tr("Download filtered CSV", "Télécharger le CSV filtré"), frame.to_csv(index=False, date_format="%Y-%m-%d")
        .encode("utf-8-sig"), file_name=f"{sheet}.csv", mime="text/csv", key=key,
        disabled=frame.empty,
    )


def report_period(frame):
    if frame.empty:
        return tr("No matching report dates", "Aucun rapport sur cette période")
    first, last = frame[DATE].min(), frame[DATE].max()
    date_format = tr("%d %b %Y", "%d/%m/%Y")
    separator = tr("to", "→")
    return first.strftime(date_format) if first == last else f"{first:{date_format}} {separator} {last:{date_format}}"


def premium_source(sheet, frame, unit):
    source_badges(("Source", sheet), (tr("Report dates", "Dates des rapports"), report_period(frame)),
                  (tr("Unit", "Unité"), unit))


def chart(frame, value, unit, kind="line", *, premium=False):
    if frame.empty or frame[value].isna().all():
        st.info(tr("This measure is unavailable for the selected reports and categories.", "Cette mesure est indisponible pour les rapports et catégories sélectionnés."))
        return
    if kind == "line":
        figure = px.line(
            frame, x=DATE, y=value, color=CATEGORY, markers=True,
            color_discrete_sequence=CHART_COLORS,
        )
        suffix = tr("%", " %") if unit == "%" else ""
        date_format = tr("%d %b %Y", "%d/%m/%Y")
        label = tr(value, "Flux nets") if value == NET_FLOW else value
        figure.update_traces(
            connectgaps=False,
            hovertemplate=f"%{{x|{date_format}}}<br>{label} · %{{y:,.2f}}{suffix}",
        )
        figure.update_xaxes(title=tr("Report date", "Date du rapport"), tickformat=date_format)
        figure.update_yaxes(title=tr("Reported value", "Valeur publiée"), ticksuffix=suffix)
        figure.update_layout(legend=dict(title_text="", orientation="h", y=1.02))
    else:
        figure = px.bar(
            frame.sort_values(value), x=value, y=CATEGORY, orientation="h",
            text=value, color_discrete_sequence=CHART_COLORS,
        )
        figure.update_traces(
            texttemplate=tr("%{x:.2f}%", "%{x:.2f} %"), textposition="outside", cliponaxis=False,
            hovertemplate=tr("%{y}<br>Reported market share · %{x:.2f}%<extra></extra>",
                             "%{y}<br>Part de marché publiée · %{x:.2f} %<extra></extra>"),
        )
        figure.update_xaxes(title=tr("Share of total market", "Part du marché total"), ticksuffix="%", rangemode="tozero")
        figure.update_yaxes(title=None)
    figure.update_layout(margin=dict(t=30, b=32, l=8, r=55), hovermode="closest")
    if premium:
        st.plotly_chart(style_chart(figure), width="stretch", theme=None)
    else:
        st.plotly_chart(style_financial_chart(figure), width="stretch", theme=None)


def display_value(value, decimals=2):
    return tr("Unavailable", "Indisponible") if pd.isna(value) else number(value, decimals, french=french_ui())


def render_protected_risk(assets, smartflow, xai, *, expand=False):
    with smartflow:
        context = render_smartflow(assets)
    if xai is None:
        return
    xai = xai() if expand else xai
    with xai:
        if context is None:
            st.info("Complete the SmartFlow date and scoring settings to view alert explanations.")
        else:
            render_explainability(**context)


def main():
    route = render_navigation()
    if route not in ("SmartFlow", "Explainable AI"):
        apply_workspace_theme()
    if route in ("SmartFlow", "Explainable AI"):
        st.title("FundPulse")
        st.caption("RASSID AI · Marché des OPCVM 2026")
    try:
        tables = get_data(WORKBOOK, WORKBOOK.stat().st_mtime_ns)
    except (OSError, ValueError):
        st.error(tr("Unable to load the consolidated workbook.", "Impossible de charger le classeur consolidé."))
        return

    v3_tables, weekly_version, weekly_notice = resolved_tables(tables)
    monthly = load_monthly()
    french = french_ui()
    original_status = weekly_status(tables)
    approved_status = weekly_status(v3_tables, weekly_version)
    history_status = monthly_status(monthly)

    def show_datasets(*statuses):
        st.caption("  |  ".join(describe(item, french) for item in statuses))
        if weekly_version and any(item["frequency"] == "weekly" for item in statuses):
            st.caption(tr("Weekly versions differ between legacy views and V3. Compare results within the same version.",
                          "Les versions hebdomadaires diffèrent entre les vues historiques et V3. Comparez une même version."))
        if weekly_notice and approved_status in statuses:
            st.warning(weekly_notice if not french else
                       "Échec de la vérification de la version approuvée. Le classeur original validé est affiché.")

    assets = tables[ASSETS]
    scale = tr(SOURCE_SCALE, "Échelle du classeur original (devise non précisée)")
    for child, parent in CONTEXT.items():
        if route == parent and child not in ("Risk Radar", "AI Investigation Center"):
            _shortcut(child, key=f"context-{child}")
    if route in ("Market Intelligence", "Historical analysis", "Correlation analysis", "Risk Command Center"):
        focus_picker(assets[CATEGORY], monthly)
    if route not in ("SmartFlow", "Explainable AI"):
        with st.sidebar.expander(tr("Language", "Langue")):
            language_picker()

    from src.intelligence_view import render_market_intelligence
    if route in ("Subscriptions & redemptions", "Historical analysis", "Portfolio composition",
                 "Historical Anomalies", "Data Quality Center", "FundCopilot",
                 "AI Investigation Center", "Stress tests"):
        from src.connected_view import render_journey
        render_journey(route, version=approved_status["version"], monthly_available=monthly is not None)

    legacy_routes = ("Overview", "Performance indices", "Subscriptions & redemptions", "Portfolio composition")
    if route in legacy_routes:
        dates = assets[DATE]
        first, last = dates.min().date(), dates.max().date()
        with st.sidebar.expander(tr("Report filters", "Filtres du rapport"), expanded=True):
            selection = st.date_input(
                tr("Report date range", "Période du rapport"),
                st.session_state.get("workspace-saved-legacy-dates", (first, last)),
                min_value=first, max_value=last, key="legacy-dates", format="DD/MM/YYYY" if french else "YYYY-MM-DD",
                on_change=remember_legacy, args=("legacy-dates",),
            )
            if len(selection) != 2:
                st.info(tr("Select the start and end dates to show matching reports.",
                           "Sélectionnez les dates de début et de fin."))
                return
            start, end = selection
            if route != "Portfolio composition":
                categories = sorted(set(assets[CATEGORY]) - {TOTAL})
                chosen = st.multiselect(
                    tr("Fund categories", "Catégories de fonds"), categories,
                    default=st.session_state.get("workspace-saved-legacy-categories", categories),
                    key="legacy-categories", on_change=remember_legacy, args=("legacy-categories",),
                )
                st.caption(tr("Market totals follow the date range.", "Les totaux suivent la période sélectionnée."))
    st.markdown(
        """
        <style>
        [data-testid="stTabs"] [role="tablist"] { gap: .35rem; }
        [data-testid="stTabs"] [role="tab"] { padding-inline: .75rem; }
        [data-testid="stTabs"] [role="tab"][aria-selected="true"] {
            font-weight: 700;
            text-decoration: underline;
            text-underline-offset: .28em;
        }
        [data-testid="stTabs"] [role="tab"]:focus-visible {
            outline: 2px solid currentColor;
            outline-offset: -2px;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    if route == "Overview":
        show_datasets(original_status)
        page_intro(
            tr("OPCVM market overview", "Vue d’ensemble du marché OPCVM"),
            tr("The published market snapshot and category trends for the selected report dates.",
               "Données publiées du marché et tendances par catégorie sur les dates sélectionnées."),
            [(tr("Market snapshot", "Situation du marché"), "fg-overview-snapshot"), (tr("Market trend", "Évolution du marché"), "fg-overview-trend"),
             (tr("Category breakdown", "Répartition par catégorie"), "fg-overview-categories")],
        )
        source_badges(
            (tr("Report range", "Période des rapports"), tr(f"{start:%d %b %Y} to {end:%d %b %Y}", f"{date_label(start)} → {date_label(end)}")),
            ("Fund categories", len(chosen)),
        )
        scoped = filter_records(assets, start, end, [TOTAL])
        latest = snapshot(scoped, scoped[DATE].max())
        section(tr("Market-wide snapshot", "Situation du marché"), "fg-overview-snapshot")
        if latest.empty:
            st.info(tr("No published market snapshot in the selected date range.", "Aucune situation de marché publiée sur la période sélectionnée."))
        else:
            row = latest.iloc[0]
            variation = row[VARIATIONS[0]]
            kpi_cards([
                (tr("Market net assets", "Actif net total"), display_value(row[AMOUNT]), scale),
                (tr("Market OPCVM count", "Nombre d’OPCVM"), display_value(row[COUNT], 0), tr("Funds in published TOTAL", "Fonds comptabilisés dans le total publié")),
                (tr("Reported weekly change", "Variation hebdomadaire publiée"),
                 tr("Unavailable", "Indisponible") if pd.isna(variation) else f"{number(variation, signed=True, french=french)}{' %' if french else '%'}",
                 tr("Published market net asset variation", "Variation publiée de l’actif net du marché")),
            ])
            premium_source(ASSETS, latest, f"{scale} · {tr('funds', 'fonds')} · %")
        st.caption(tr("Market KPIs and trend use the published TOTAL across all fund categories.", "Les indicateurs du marché utilisent le total publié pour toutes les catégories."))
        with st.container(border=True):
            section(tr("Market net assets by report", "Actifs nets du marché par rapport"), "fg-overview-trend")
            chart(scoped, AMOUNT, scale, premium=True)
            premium_source(ASSETS, scoped, scale)
            download(ASSETS, scoped, "market_csv")
        selected_assets = filter_records(assets, start, end, chosen)
        with st.container(border=True):
            section(tr("Net assets by fund category", "Actifs nets par catégorie de fonds"), "fg-overview-categories")
            chart(selected_assets, AMOUNT, scale, premium=True)
            premium_source(ASSETS, selected_assets, scale)
        breakdown = snapshot(selected_assets, scoped[DATE].max())
        with st.container(border=True):
            st.subheader(tr("Reported market share at the latest report", "Parts de marché au dernier rapport"))
            chart(breakdown, SHARE, tr("Percent of published market net assets", "Part de l’actif net total publié"), kind="bar", premium=True)
            premium_source(ASSETS, breakdown, tr("Percent of published market net assets", "Part de l’actif net total publié"))
            st.caption(tr("Shares are published in Structure (%). The denominator is the full market on "
                          "that report date. Selecting fewer categories preserves their market shares.",
                          "Les parts figurent dans Structure (%). Le dénominateur est l’actif net total du marché à la date du rapport."))
            download(ASSETS, selected_assets, "assets_csv")

    elif route == "Performance indices":
        show_datasets(original_status)
        data = filter_records(tables[INDICES], start, end, chosen)
        available = set(tables[INDICES][CATEGORY])
        unavailable = sorted(set(chosen) - available)
        if unavailable:
            st.info(tr(f"No published index for {', '.join(unavailable)}.",
                       f"Aucun indice publié pour {', '.join(unavailable)}."))
        metric = st.selectbox(tr("Index measure", "Indicateur de performance"), ["Indice", *VARIATIONS])
        unit = tr("Reported index level (base unspecified)", "Niveau de l’indice publié (base non précisée)") if metric == "Indice" else "%"
        chart(data, metric, unit)
        source(INDICES, data, unit)
        download(INDICES, data, "indices_csv")

    elif route == "Subscriptions & redemptions":
        show_datasets(original_status)
        include_market = st.checkbox(
            tr("Show market TOTAL across all fund categories", "Afficher le total du marché, toutes catégories confondues"), value=False,
            help=tr("Use the published market total for each selected report date.", "Utiliser le total publié pour chaque rapport sélectionné."),
        )
        data = filter_records(tables[FLOWS], start, end, [TOTAL] if include_market else chosen)
        data = add_net_flows(data)
        metric = st.selectbox(tr("Flow measure", "Indicateur de flux"), [SUBS, REDS, NET_FLOW],
                              format_func=lambda value: "Flux nets" if french and value == NET_FLOW else value)
        chart(data, metric, scale)
        source(FLOWS, data, scale)
        st.caption(tr("Net subscriptions subtract reported redemptions from subscriptions for each row. "
                      "The reporting period is unspecified, so volumes are shown per report date.",
                      "Les flux nets correspondent aux souscriptions diminuées des rachats. Les volumes sont présentés par date de rapport."))
        download(FLOWS, data, "flows_csv")
        advanced = st.expander(tr("Capital flow analysis", "Analyse approfondie des flux"), on_change="rerun")
        if advanced.open:
            with advanced:
                render_market_intelligence(v3_tables, monthly, "Capital flows")

    elif route == "Portfolio composition":
        show_datasets(original_status)
        st.caption(tr("Portfolio composition uses the report date range and the security categories below.", "La composition du portefeuille repose sur la période et les catégories de titres sélectionnées."))
        universe = tables[HOLDINGS]
        choices = universe[CATEGORY].unique().tolist()
        selected = st.multiselect(tr("Security categories", "Catégories de titres"), choices, default=["Actif total"])
        data = filter_records(universe, start, end, selected)
        measure = st.selectbox(tr("Portfolio measure", "Indicateur du portefeuille"), [AMOUNT, SHARE, *VARIATIONS])
        unit = scale if measure == AMOUNT else "%"
        chart(data, measure, unit)
        source(HOLDINGS, data, unit)
        missing = data.loc[data[AMOUNT].isna(), [DATE, CATEGORY]]
        if not missing.empty:
            st.caption(tr("The source leaves these amounts blank.", "Ces montants sont absents dans la source."))
            st.dataframe(missing, hide_index=True)
        st.caption(tr("Security categories include parent groups, subgroups and a published total.", "Les catégories de titres comprennent des groupes, des sous-groupes et un total publié."))
        download(HOLDINGS, data, "holdings_csv")
        advanced = st.expander(tr("Asset concentration", "Concentration des actifs"), on_change="rerun")
        if advanced.open:
            with advanced:
                render_market_intelligence(v3_tables, monthly, "Portfolio exposure")

    if route == "SmartFlow":
        render_protected_risk(assets, st.container(), None)
    elif route == "Explainable AI":
        render_protected_risk(assets, st.expander("SmartFlow controls"), st.container, expand=True)
    elif route == "FundCopilot":
        show_datasets(approved_status, history_status)
        with st.container(key="copilot_workspace"):
            render_fundcopilot(v3_tables)
    elif route == "Predictive Analytics":
        from src.forecast_view import render_predictive_analytics

        show_datasets(original_status)
        st.caption(tr("Model projections ? compare assumptions and historical backtests.", "Projections des modèles et comparaison des hypothèses sur l’historique."))
        render_predictive_analytics(assets)
    elif route == "Risk Radar":
        show_datasets(original_status)
        observation = render_risk_radar(assets)
        st.session_state["workspace-investigation"] = (observation, original_status)
        st.button(tr("Open investigation", "Ouvrir l’enquête"), on_click=_navigate,
                  args=("AI Investigation Center",), disabled=observation is None)
    elif route == "AI Investigation Center":
        observation, basis = st.session_state.get("workspace-investigation", (None, original_status))
        show_datasets(basis)
        render_investigation(observation)
        st.button(tr("Open Risk Radar", "Ouvrir le radar"), on_click=_navigate, args=("Risk Radar",))
    elif route == "Forecast Lab":
        from src.forecast_lab_view import render_forecast_lab

        show_datasets(original_status)
        st.caption(tr("Forecast evaluation ? chronological backtests.", "Évaluation des prévisions par tests rétrospectifs chronologiques."))
        render_forecast_lab(assets)
    elif route == "Scenario Studio":
        st.title(tr("Scenario workspace", "Espace de simulation"))
        st.caption(tr("Hypothetical simulations", "Simulations hypothétiques"))
        show_datasets(original_status)
        render_scenario_studio(assets, v3_tables[FLOWS], v3_tables[ASSETS], approved_status["version"])
    elif route == "Stress tests":
        show_datasets(approved_status, history_status)
        render_stress_tests(v3_tables, monthly)
    elif route == "Historical Anomalies":
        from src.historical_anomaly_view import render_historical_anomalies

        show_datasets(history_status)
        render_historical_anomalies()
    elif route in ("Financial Reports", "Report configuration", "Downloads"):
        from src.report_view import render_financial_report

        show_datasets(approved_status, history_status)
        render_financial_report(v3_tables, monthly, route)
    elif route in ("Data Quality Center", "Official sources", "Reconciliation"):
        show_datasets(approved_status, history_status)
        render_data_quality(v3_tables, route)
        with st.expander(tr("Operations and documentation", "Opérations et documentation")):
            for label, filename in (
                (tr("Weekly ingestion, reconciliation and rollback", "Ingestion hebdomadaire, réconciliation et retour à une version précédente"), "v3_weekly_ingestion.md"),
                (tr("System architecture", "Architecture du système"), "v3_architecture.md"),
                (tr("Production verification", "Vérification de production"), "v3_final_acceptance.md"),
            ):
                path = WORKBOOK.parent.parent / "docs" / filename
                if path.is_file():
                    st.download_button(label, path.read_bytes(), file_name=filename, mime="text/markdown",
                                       key=f"workspace-doc-{filename}")
    elif route in ("Dataset versions", "Update history"):
        from src.system_view import render_dataset_system

        show_datasets(original_status, approved_status, history_status)
        render_dataset_system(route, approved_status)
    elif route in ("Market Intelligence", "Historical analysis", "Correlation analysis"):
        show_datasets(approved_status, history_status)
        render_market_intelligence(v3_tables, monthly, {
            "Historical analysis": "Historical trends", "Correlation analysis": "Correlations",
        }.get(route))
    elif route == "Risk Command Center":
        from src.risk_command_view import render_risk_command

        show_datasets(approved_status, history_status)
        with st.container(key="risk_workspace"):
            render_risk_command(v3_tables, monthly)
        st.button(tr("Open Risk Radar", "Ouvrir le radar"), on_click=_navigate, args=("Risk Radar",))
        _shortcut("Historical Anomalies", key="context-risk-anomalies")
    elif route == "Notifications":
        show_datasets(approved_status, history_status)
        render_notifications(v3_tables, monthly)
    elif route == LANDING:
        home_status = approved_status | {"original_observation": original_status["observation"]}
        render_executive_home(v3_tables, home_status)


main()
