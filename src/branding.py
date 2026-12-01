"""RASSID AI identity and formatting for presentation only."""
from base64 import b64encode
from pathlib import Path

import pandas as pd
import streamlit as st

ASSETS = Path(__file__).resolve().parents[1] / "assets"
PRODUCT = "RASSID AI"
SUBTITLE = "Plateforme d’intelligence financière marocaine"
SLOGAN = "Comprendre aujourd’hui. Anticiper demain."
SECONDARY_SLOGAN = "Le marché marocain, en un coup d’œil."
LOGO = (ASSETS / "rassid.svg").read_text(encoding="utf-8")
SVG_DATA = "data:image/svg+xml;base64,"
LOGO_URL = SVG_DATA + b64encode(LOGO.encode("utf-8")).decode("ascii")
LOGO_IMAGE = f'<img src="{LOGO_URL}" alt="RASSID AI · رصيد" width="310" height="76">'
ICON = SVG_DATA + b64encode((ASSETS / "rassid-icon.svg").read_bytes()).decode("ascii")


def configure_brand():
    st.set_page_config(page_title=PRODUCT, page_icon=ICON)


def french_ui():
    return st.session_state.get("workspace-ui-language", "Français") == "Français"


def translate(english, french):
    return french if french_ui() else english


def unit_label(value, *, french=True):
    labels = {
        "Original workbook scale (currency unspecified)": "Échelle du classeur original (devise non précisée)",
        "Workbook scale": "Échelle du classeur",
        "Funds": "Fonds",
        "Index points": "Points d’indice",
        "Percentage points": "Points de pourcentage",
    }
    return labels.get(value, value) if french else value


def number(value, decimals=2, *, signed=False, french=True):
    if pd.isna(value):
        return "—"
    sign = "+" if signed else ""
    formatted = f"{value:{sign},.{decimals}f}"
    return formatted.replace(",", " ").replace(".", ",") if french else formatted


def date_label(value, *, french=True):
    if value is None or pd.isna(value):
        return "—"
    return pd.Timestamp(value).strftime("%d/%m/%Y" if french else "%Y-%m-%d")
