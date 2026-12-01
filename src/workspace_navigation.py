"""Six-section Streamlit navigation with session-local routing."""
import streamlit as st

from src.branding import LOGO_IMAGE
from src.executive_workspace import MODULES, WORKSPACE_TAB, _language, _navigate, _remember, _say, _shortcut, search_modules

LANDING = "Executive Dashboard"
SECTIONS = (
    (("Executive Overview", "Tableau de bord"), (LANDING,)),
    (("Financial Intelligence", "Intelligence financière"),
     ("Market Intelligence", "Historical analysis", "Performance indices", "Subscriptions & redemptions",
      "Portfolio composition", "Correlation analysis")),
    (("Risk & Monitoring", "Risques et surveillance"),
     ("Risk Command Center", "SmartFlow", "Historical Anomalies", "Explainable AI")),
    (("AI & Simulations", "IA et simulations"), ("FundCopilot", "Predictive Analytics", "Scenario Studio", "Stress tests")),
    (("Reports & Exports", "Rapports et exports"), ("Financial Reports", "Report configuration", "Downloads")),
    (("Data & System", "Données et système"),
     ("Data Quality Center", "Official sources", "Dataset versions", "Reconciliation", "Update history")),
)
CONTEXT = {
    "Overview": "Market Intelligence",
    "Risk Radar": "Risk Command Center",
    "AI Investigation Center": "Risk Command Center",
    "Forecast Lab": "Predictive Analytics",
    "Notifications": "Update history",
}
PAGE_SECTION = {page: index for index, (_, pages) in enumerate(SECTIONS) for page in pages}
PAGE_SECTION.update({page: PAGE_SECTION[parent] for page, parent in CONTEXT.items()})
LABELS = MODULES | {LANDING: (*SECTIONS[0][0], "")}
ICONS = ("space_dashboard", "monitoring", "shield", "smart_toy", "description", "database")

NAV_CSS = """
<style>
.st-key-workspace_navigation [data-testid="stButton"] button {
    width: 100%; justify-content: flex-start; text-align: left;
    min-height: 2.65rem; border-radius: .55rem;
}
.st-key-workspace_navigation [data-testid="stButton"] button[kind="primary"] {
    background: #111D2E; border-color: #00D9A5; color: #F1F5F9;
}
.st-key-workspace_navigation .st-key-workspace_brand {
    color: #D4AF37; background: #080F1C; border: 1px solid #243348;
    border-radius: .65rem; padding: .65rem .85rem;
}
 .st-key-workspace_brand img {display:block;width:100%;height:auto;}
</style>
"""


def render_navigation():
    active = st.session_state.get(WORKSPACE_TAB, LANDING)
    if active not in PAGE_SECTION:
        active = LANDING
    section_index = PAGE_SECTION[active]
    labels, active_pages = SECTIONS[section_index]
    french = _language()
    with st.sidebar:
        with st.container(key="workspace_navigation"):
            st.html(NAV_CSS)
            with st.container(key="workspace_brand"):
                st.html(LOGO_IMAGE)
            for index, (names, pages) in enumerate(SECTIONS):
                st.button(names[french], key=f"nav-section-{index}", on_click=_navigate, args=(pages[0],),
                          type="primary" if index == section_index else "secondary", width="stretch",
                          icon=f":material/{ICONS[index]}:")
                if index == section_index and len(active_pages) > 1:
                    with st.container(border=True):
                        for page in active_pages:
                            st.button(LABELS[page][french], key=f"nav-page-{page}",
                                      on_click=_navigate, args=(page,), width="stretch",
                                      type="primary" if page == CONTEXT.get(active, active) else "tertiary")
            with st.expander(_say("Search modules", "Rechercher un module")):
                query = st.text_input(_say("Find a workspace", "Rechercher un espace"), max_chars=100,
                                      key="workspace-search")
                if query.strip():
                    matches = search_modules(query)
                    if not matches:
                        st.info(_say("No matching modules.", "Aucun module correspondant."))
                    for destination in matches:
                        _shortcut(destination, key=f"exec-search-{destination}")
    if active != LANDING:
        name = LABELS[active][french]
        st.caption(f"{labels[french]} › {name}" if name != labels[french] else name)
    return active


def language_picker():
    st.radio("Langue / Language", ("Français", "English"), horizontal=True,
             index=int(not _language()), key="workspace-language",
             on_change=_remember, args=("workspace-language", "workspace-ui-language"))


def focus_picker(weekly, monthly):
    focus = sorted((set(weekly) - {"TOTAL"}) | (set(monthly.category) if monthly is not None else set()))
    saved = st.session_state.get("workspace-category-focus")
    no_focus = _say("No focus", "Aucune catégorie")
    with st.sidebar.expander(_say("Shared filters", "Filtres communs")):
        st.selectbox(_say("Shared category focus", "Catégorie commune aux analyses"), [None, *focus],
                     index=focus.index(saved) + 1 if saved in focus else 0,
                     format_func=lambda value: value or no_focus,
                     key="workspace-category", on_change=_remember,
                     args=("workspace-category", "workspace-category-focus"))


def remember_legacy(key):
    st.session_state[f"workspace-saved-{key}"] = st.session_state[key]
