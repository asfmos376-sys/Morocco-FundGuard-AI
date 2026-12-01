"""Dataset labels for V3 and legacy views, with no shared styling."""
from hashlib import sha256

import pandas as pd
import streamlit as st

from src.branding import date_label
from src.copilot_tools import HISTORY
from src.data_loader import ASSETS, WORKBOOK
from src.validation import DATE


@st.cache_data(max_entries=4, show_spinner=False)
def _checksum(path, mtime, size):
    return sha256(path.read_bytes()).hexdigest()


def _version(path):
    try:
        stat = path.stat()
        return _checksum(path, stat.st_mtime_ns, stat.st_size)
    except OSError:
        return None


def weekly_status(tables, version=None):
    assets = tables[ASSETS]
    latest = assets[DATE].max()
    return {"frequency": "weekly", "source": assets.attrs.get("source_repository", WORKBOOK.name),
            "version": version or _version(WORKBOOK),
            "observation": None if pd.isna(latest) else latest.strftime("%Y-%m-%d"),
            "status": "approved" if version else "baseline"}


def monthly_status(monthly):
    return {"frequency": "monthly", "source": HISTORY.name,
            "version": _version(HISTORY) if monthly is not None else None,
            "observation": monthly.date.max() if monthly is not None and not monthly.empty else None,
            "status": "historical" if monthly is not None else "unavailable"}


def describe(status, french=False):
    frequency = {"weekly": ("Weekly", "Hebdomadaire"), "monthly": ("Monthly", "Mensuel")}
    publication = {"approved": ("Approved weekly snapshot", "Version hebdomadaire approuvée"),
                   "baseline": ("Original validated workbook", "Classeur original validé"),
                   "historical": ("Validated historical dataset", "Historique validé"),
                   "unavailable": ("Unavailable", "Indisponible")}
    release = status["version"] or "—"
    return (f"{frequency[status['frequency']][french]} · {publication[status['status']][french]} · "
            f"{status['source']} · Version {release[:12]} · "
            f"{'Dernière observation' if french else 'Latest observation'} {date_label(status['observation'], french=french)}")
