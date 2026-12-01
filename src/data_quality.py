"""Read-only inventory of validated OPCVM datasets and source audits."""
from datetime import datetime, timezone
from hashlib import sha256

import pandas as pd
import streamlit as st

from src.presentation import table as display_table

from src.branding import translate as tr
from src.copilot_tools import HISTORY, load_monthly
from src.data_loader import FIELDS, WORKBOOK
from src.validation import CATEGORY, DATE

QUALITY = HISTORY.with_name("historical_data_quality.csv")
REVISIONS = HISTORY.with_name("historical_revisions.csv")
MONTHLY_KEY = ["date", "frequency", "category", "indicator", "unit", "currency"]


def inventory(tables, monthly):
    records = []
    for sheet, frame in tables.items():
        measures = [column for column in FIELDS[sheet] if column not in ("Catégorie source", "Ligne rachats")]
        records.append({
            "frequency": "weekly", "series": sheet, "first_observation": frame[DATE].min().date().isoformat(),
            "latest_observation": frame[DATE].max().date().isoformat(), "records": len(frame),
            "missing_values": int(frame[measures].isna().sum().sum()),
            "duplicate_records": int(frame.duplicated([DATE, CATEGORY]).sum()),
        })
    if monthly is not None:
        for category, frame in monthly.groupby("category", sort=True):
            records.append({
                "frequency": "monthly", "series": category, "first_observation": frame.date.min(),
                "latest_observation": frame.date.max(), "records": len(frame),
                "missing_values": int(frame.value.isna().sum()),
                "duplicate_records": int(frame.duplicated(MONTHLY_KEY).sum()),
            })
    return pd.DataFrame(records)


@st.cache_data(max_entries=4, show_spinner=False)
def _read_artifacts(quality_mtime, revisions_mtime):
    findings = pd.read_csv(QUALITY, keep_default_na=False, usecols=[
        "check", "source_file", "source_sheet", "source_cell", "date", "fund_category", "indicator_path", "detail",
    ])
    ledger = pd.read_csv(REVISIONS, usecols=["comparison"], keep_default_na=False)
    return findings, ledger.comparison.value_counts().rename_axis("disposition").reset_index(name="records")


@st.cache_data(max_entries=16, show_spinner=False)
def _fingerprint(path, modified_at):
    return sha256(path.read_bytes()).hexdigest()


def artifact_status(path):
    try:
        stat = path.stat()
    except OSError:
        return {"artifact": path.name, "file_modified_utc": None}
    return {"artifact": path.name,
            "file_modified_utc": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(timespec="seconds")}


def source_checks(findings):
    rows = []
    for record in findings.loc[findings.check.eq("source_sha256")].itertuples():
        name = record.source_file
        # Only known repository workbook basenames can be inspected.
        directory = WORKBOOK.parent / "opa"
        path = directory / name
        if path.parent != directory or name != path.name or path.suffix.lower() != ".xlsx":
            rows.append({"workbook": name, "sha256_in_audit": record.detail, "status": "invalid_reference"})
            continue
        try:
            if path.resolve().parent != directory.resolve():
                rows.append({"workbook": name, "sha256_in_audit": record.detail, "status": "invalid_reference"})
                continue
            actual = _fingerprint(path, path.stat().st_mtime_ns)
            status = "matches" if actual == record.detail else "mismatch"
        except OSError:
            status = "unavailable"
        rows.append({"workbook": name, "sha256_in_audit": record.detail, "status": status})
    return pd.DataFrame(rows)


def _download(label, frame, filename):
    export = frame.copy()
    for column in export.select_dtypes(include=["object", "string"]):
        export[column] = export[column].map(
            lambda value: "'" + value if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@"))
            else value
        )
    st.download_button(label, export.to_csv(index=False).encode("utf-8-sig"), file_name=filename, mime="text/csv",
                       key=f"quality-{filename}")


def render_data_quality(tables, route="Data Quality Center"):
    headings = {"Data Quality Center": tr("Data Quality Center", "Qualité des données"),
                "Official sources": tr("Official sources", "Sources officielles"),
                "Reconciliation": tr("Financial reconciliation", "Réconciliation financière")}
    st.subheader(headings[route])
    monthly = load_monthly()
    if monthly is None:
        st.info(tr("The canonical monthly dataset is unavailable.", "Le jeu de données mensuel de référence est indisponible."))
    data = inventory(tables, monthly)
    data["observation_age_days"] = (
        pd.Timestamp.now(tz="Africa/Casablanca").date() - pd.to_datetime(data.latest_observation).dt.date
    ).map(lambda difference: difference.days)
    if route == "Official sources":
        st.markdown("[AMMC](https://www.ammc.ma/fr/publication/donnees-statistiques) · "
                    "[Bank Al-Maghrib](https://www.bkam.ma/Statistiques)")
    st.caption(tr("Observation age measures time since the latest report. File modification times describe local artifacts.", "L’ancienneté est calculée depuis le dernier rapport. Les dates de modification concernent les fichiers locaux."))
    display_table(data, hide_index=True)
    _download(tr("Download coverage inventory", "Télécharger l’inventaire de couverture"), data, "opcvm-coverage.csv")
    display_table(pd.DataFrame([artifact_status(path) for path in (WORKBOOK, HISTORY, QUALITY, REVISIONS)]),
                 hide_index=True)
    st.caption(tr("A successful ingestion timestamp requires a recorded pipeline run.", "L’horodatage d’une ingestion réussie repose sur un journal d’exécution."))
    try:
        findings, revisions = _read_artifacts(QUALITY.stat().st_mtime_ns, REVISIONS.stat().st_mtime_ns)
    except (OSError, ValueError):
        st.info(tr("The monthly quality or revision audit is unavailable.", "L’audit mensuel de qualité ou de révision est indisponible."))
        return
    totals = findings.check.value_counts().rename_axis("validation_check").reset_index(name="records")
    left, right = st.columns(2)
    with left:
        st.markdown(tr("**Validation findings**", "**Résultats de validation**"))
        display_table(totals, hide_index=True)
    with right:
        st.markdown(tr("**Monthly revision dispositions**", "**Résultats des révisions mensuelles**"))
        display_table(revisions, hide_index=True)
    if route == "Official sources" or st.checkbox(tr("Verify historical workbook checksums", "Vérifier les empreintes des classeurs historiques")):
        display_table(source_checks(findings), hide_index=True)
    selected = st.multiselect(tr("Quality finding types", "Types de contrôles qualité"), sorted(findings.check.unique()),
                              key="quality-finding-types")
    filtered = findings.loc[findings.check.isin(selected)] if selected else findings
    if route == "Reconciliation":
        from src.system_view import render_weekly_reconciliation

        render_weekly_reconciliation()
    display_table(filtered, hide_index=True)
    _download(tr("Download validation findings", "Télécharger les résultats de validation"), filtered, "opcvm-validation.csv")
    _download(tr("Download revision summary", "Télécharger la synthèse des révisions"), revisions, "opcvm-revisions-summary.csv")
