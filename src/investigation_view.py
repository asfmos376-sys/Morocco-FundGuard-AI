"""Independent investigation tab connected to the current Risk Radar observation."""
import streamlit as st

from src.branding import date_label, french_ui, translate as tr

from src.copilot_view import gemini_config
from src.investigation import investigate, text_brief
from src.premium_ui import page_intro, section, source_badges


def render_investigation(evidence):
    page_intro(
        tr("AI Investigation Center", "Centre d’investigation IA"),
        tr("Build a sourced brief for the observation selected in Risk Radar.", "Rédigez une note documentée sur l’observation sélectionnée dans le radar de risque."),
        [(tr("Investigation brief", "Note d’investigation"), "fg-investigation-brief")],
    )
    if evidence is None:
        st.info(tr("Select a category and report date with a source row in Risk Radar.", "Sélectionnez une catégorie et une date avec une ligne source dans le radar de risque."))
        return
    source_badges(
        (tr("Category", "Catégorie"), evidence.category),
        (tr("Report date", "Date du rapport"), date_label(evidence.report_date, french=french_ui())),
        (tr("Metric", "Indicateur"), evidence.metric), (tr("SmartFlow status", "Statut SmartFlow"), evidence.status),
    )
    language = st.radio(tr("Brief language", "Langue de la note"), ["Français", "English"] if french_ui() else ["English", "Français"], horizontal=True)
    locale = "fr" if language == "Français" else "en"
    section(tr("Investigation brief", "Note d’investigation"), "fg-investigation-brief")
    identity = (evidence, locale)
    if st.button(tr("Generate investigation brief", "Générer la note d’investigation"), type="primary"):
        with st.spinner(tr("Preparing the verified brief…", "Préparation de la note à partir des données vérifiées…")):
            sections, assisted = investigate(evidence, locale, gemini_config())
        st.session_state["investigation_brief"] = (identity, sections, assisted)

    saved = st.session_state.get("investigation_brief")
    if saved is None or saved[0] != identity:
        st.caption(tr("Generate a brief for this selection.", "Générez une note pour cette sélection."))
        return
    _, sections, assisted = saved
    st.caption(tr("Gemini-assisted report structure · verified evidence", "Structure assistée par Gemini · données vérifiées") if assisted else tr("Workbook report · deterministic", "Rapport déterministe fondé sur le classeur"))
    with st.container(border=True):
        for heading, body in sections:
            st.markdown(f"#### {heading}")
            st.text(body)
    st.download_button(
        tr("Download investigation brief (TXT)", "Télécharger la note d’investigation (TXT)"), text_brief(sections).encode("utf-8"),
        file_name=f"investigation-{evidence.report_date}-{locale}.txt",
        mime="text/plain; charset=utf-8",
    )
