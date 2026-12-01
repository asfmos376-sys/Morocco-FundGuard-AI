"""Locale-aware presentation for unprotected financial views."""
import pandas as pd
import streamlit as st

from src.branding import french_ui, number, unit_label

HEADERS = {
    "analysis": "Analyse", "category": "Catégorie", "classification": "Classification",
    "comparison_category": "Catégorie comparée", "component": "Composante", "currency": "Devise",
    "Date": "Date", "Field": "Champ", "Value": "Valeur",
    "baseline_date": "Date de référence", "report_date": "Date du rapport",
    "date": "Date", "detail": "Détail", "disposition": "Résultat",
    "duplicate_records": "Doublons", "end_date": "Date de fin",
    "evidence_ids": "Références des justificatifs", "extremum": "Extrême",
    "file_modified_utc": "Modification du fichier (UTC)", "filename": "Fichier",
    "first_observation": "Première observation", "first_report": "Premier rapport",
    "forecast": "Prévision", "frequency": "Fréquence", "indexed": "Indice (base 100)",
    "indicator": "Indicateur", "indicator_path": "Indicateur détaillé",
    "last_report": "Dernier rapport", "latest_observation": "Dernière observation",
    "left_change_pct": "Variation de la première catégorie (%)", "method": "Méthode",
    "missing_values": "Valeurs manquantes", "net_flow": "Flux nets",
    "observation_age_days": "Ancienneté de l’observation (jours)", "period_growth_pct": "Variation entre rapports (%)",
    "prior_share": "Part précédente", "share_change_pp": "Variation de part (points)",
    "records": "Observations", "redemptions": "Rachats", "result_id": "Référence du résultat",
    "right_change_pct": "Variation de la deuxième catégorie (%)", "row_id": "Référence de la ligne",
    "sample_count": "Nombre d’observations", "series": "Série", "source_cell": "Cellule source",
    "source_file": "Fichier source", "source_line": "Ligne source", "source_repository": "Source de publication",
    "source_sheet": "Feuille source", "start_date": "Date de début", "status": "Statut",
    "subscriptions": "Souscriptions", "tool": "Outil", "unit": "Unité", "usable_observations": "Observations exploitables",
    "validation_check": "Contrôle de validation", "value": "Valeur", "workbook": "Classeur",
    "yoy_growth_pct": "Glissement annuel (%)",
}
DATE_COLUMNS = {"date", "Date", "start_date", "end_date", "first_report", "last_report",
                "first_observation", "latest_observation", "report_date", "baseline_date"}
ENUMS = {
    "indicator": {"net_assets": "Actif net", "fund_count": "Nombre de fonds",
                  "performance_index": "Indice de performance"},
    "frequency": {"weekly": "Hebdomadaire", "monthly": "Mensuel"},
    "status": {"ok": "Réussi", "matches": "Conforme", "mismatch": "Écart",
               "unavailable": "Indisponible", "duplicate": "Doublon", "new": "Nouveau"},
}


def table(frame, **kwargs):
    if not french_ui() or not isinstance(frame, pd.DataFrame):
        return st.dataframe(frame, **kwargs)
    display = frame.copy()
    formats = {}
    for column in display:
        if column in DATE_COLUMNS:
            parsed = pd.to_datetime(display[column], errors="coerce")
            if parsed.notna().sum() == display[column].notna().sum():
                display[column] = parsed.dt.strftime("%d/%m/%Y")
        elif column == "unit":
            display[column] = display[column].map(unit_label)
        elif column in ENUMS:
            display[column] = display[column].replace(ENUMS[column])
        elif pd.api.types.is_numeric_dtype(display[column]) and not pd.api.types.is_bool_dtype(display[column]):
            digits = 0 if pd.api.types.is_integer_dtype(display[column]) else 2
            formats[HEADERS.get(column, column)] = lambda value, decimals=digits: number(value, decimals)
    display = display.rename(columns=HEADERS)
    return st.dataframe(display.style.format(formats) if formats and display.columns.is_unique else display, **kwargs)
