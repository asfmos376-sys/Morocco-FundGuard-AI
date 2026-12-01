"""Read-only presentation of the existing approved weekly publication data."""
import pandas as pd
import streamlit as st

from src.presentation import table as display_table

from src.branding import date_label, french_ui, translate as tr
from src.weekly_distribution import INDEX, PACKAGE, validate_package
from src.weekly_publication import BASELINE, ROOT, _pointer, _validated_snapshot


def publication_state():
    repository = (PACKAGE / INDEX).exists()
    root = PACKAGE if repository else ROOT
    try:
        pointer = validate_package() if repository else _pointer(root)
        active, previous = pointer["active"], pointer["previous"]
        audit = _validated_snapshot(root, active)[1] if active != BASELINE else None
    except (OSError, ValueError, KeyError, TypeError):
        return None, None
    return {"active": active, "previous": previous}, audit


def render_dataset_system(route, status):
    pointers, audit = publication_state()
    if route == "Dataset versions":
        st.subheader(tr("Dataset versions", "Versions des données"))
        st.code(status["version"] or "—", language=None)
        if pointers:
            st.caption(tr("Active and previous approved versions", "Versions approuvées active et précédente"))
            st.json(pointers)
        else:
            st.info(tr("The publication manifest is unavailable.", "Le manifeste de publication est indisponible."))
        return

    st.subheader(tr("Update history", "Historique des mises à jour"))
    if not audit:
        st.info(tr("The active dataset has no published update log.",
                   "Aucun journal de mise à jour pour la version active."))
        return
    rows = [{"Date": date_label(item["report_date"], french=french_ui()),
             tr("Status", "Statut"): item["status"],
             tr("Changed fields", "Champs modifiés"): len(item.get("revisions", []))}
            for item in audit["releases"]]
    display_table(pd.DataFrame(rows), hide_index=True)


def render_weekly_reconciliation():
    _, audit = publication_state()
    st.markdown(tr("**Weekly publication reconciliation**", "**Réconciliation de la publication hebdomadaire**"))
    if not audit:
        st.info(tr("No approved weekly update has a reconciliation audit.",
                   "Aucune mise à jour hebdomadaire approuvée ne dispose d’un audit de réconciliation."))
        return
    for item in audit["releases"]:
        with st.expander(date_label(item["report_date"], french=french_ui())):
            st.json(item["checks"])
            if item.get("revisions"):
                display_table(pd.DataFrame(item["revisions"]), hide_index=True)
