"""Build, approve, and roll back immutable validated weekly snapshots."""
import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
from math import isclose
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import pandas as pd
import streamlit as st

from src.ammc_weekly import normalize_release, validate_release
from src.data_loader import FIELDS, PROVENANCE, WORKBOOK, load_workbook
from src.official_updates import ROOT as STAGING, _atomic_write
from src.validation import CATEGORY, DATE

ROOT = STAGING.parent / "weekly"
BASELINE = "baseline"
IDENTIFIER = re.compile(r"[0-9a-f]{64}")


def _read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _digest(path):
    return sha256(path.read_bytes()).hexdigest()


def _pointer(root):
    path = root / "active.json"
    if not path.exists():
        return {"active": BASELINE, "previous": BASELINE}
    value = _read_json(path)
    if not isinstance(value, dict) or set(value) != {"active", "previous"} or any(
        not isinstance(item, str) or item != BASELINE and not IDENTIFIER.fullmatch(item) for item in value.values()
    ):
        raise ValueError("Invalid weekly snapshot pointer.")
    return value


def _snapshot_dir(root, identifier):
    if not isinstance(identifier, str) or not IDENTIFIER.fullmatch(identifier):
        raise ValueError("Invalid weekly snapshot ID.")
    return root / "snapshots" / identifier


def _validated_snapshot(root, identifier):
    directory = _snapshot_dir(root, identifier)
    manifest = _read_json(directory / "audit.json")
    workbook = directory / "weekly.xlsx"
    expected = _identity(manifest["parent"], [release["sha256"] for release in manifest["releases"]])
    if manifest["snapshot_id"] != identifier or expected != identifier or _digest(workbook) != manifest["workbook_sha256"]:
        raise ValueError("Weekly snapshot integrity check failed.")
    return workbook, manifest


def _identity(parent, checksums):
    return sha256(json.dumps([parent, sorted(checksums)], separators=(",", ":")).encode()).hexdigest()


def _same(a, b):
    if pd.isna(a) or pd.isna(b):
        return bool(pd.isna(a) and pd.isna(b))
    if isinstance(a, str) or isinstance(b, str):
        return a == b
    return isclose(a, b, rel_tol=1e-15, abs_tol=1e-12)


def _raw(value):
    return None if pd.isna(value) else value.item() if hasattr(value, "item") else value


def _changes(tables, release):
    day = pd.Timestamp(release.audit["report_date"])
    changes, states = [], []
    for sheet, fields in FIELDS.items():
        original = tables[sheet].loc[tables[sheet][DATE].eq(day)].set_index(CATEGORY)
        incoming = release.tables[sheet].set_index(CATEGORY)
        if original.empty:
            states.append("new")
            continue
        if set(original.index) != set(incoming.index):
            raise ValueError(f"Revision changes the supported financial categories in {sheet}.")
        states.append("overlap")
        for category in incoming.index:
            for field in fields:
                if field == "Ligne rachats":
                    continue
                before, after = original.at[category, field], incoming.at[category, field]
                if not _same(before, after):
                    changes.append({"table": sheet, "category": category, "indicator": field,
                                    "before": _raw(before), "after": _raw(after),
                                    "prior_file": str(original.at[category, PROVENANCE[2]]),
                                    "prior_export_line": _raw(original.at[category, PROVENANCE[3]])})
    if len(set(states)) != 1:
        raise ValueError("An existing report is incomplete across financial tables.")
    return ("new" if states[0] == "new" else "revision" if changes else "duplicate"), changes


def _staged_releases(staging):
    manifest = _read_json(staging / "manifest.json")
    releases = {}
    for item in manifest["attachments"]:
        filename, expected = item["source_file"], item["sha256"]
        if not isinstance(expected, str) or not IDENTIFIER.fullmatch(expected) or not isinstance(filename, str) or Path(filename).name != filename:
            raise ValueError("Invalid candidate attachment metadata.")
        suffix = Path(filename).suffix.lower()
        if suffix not in (".xlsx", ".xls") or item["staged_file"] != f"{expected}{suffix}":
            raise ValueError("Candidate path does not match its digest.")
        candidate = staging / item["staged_file"]
        if candidate.resolve().parent != staging.resolve() or candidate.stat().st_size > 2 * 1024 * 1024:
            raise ValueError("Candidate is outside staging or exceeds the size limit.")
        raw = candidate.read_bytes()
        if sha256(raw).hexdigest() != expected:
            raise ValueError("Staged attachment digest mismatch.")
        release = normalize_release(filename, raw)
        release.audit["source_url"] = item.get("source_url")
        day = release.audit["report_date"]
        if day in releases and releases[day].audit["sha256"] != expected:
            raise ValueError("The batch has multiple differing releases for one date.")
        releases[day] = release
    if not releases:
        raise ValueError("The staging manifest contains no releases.")
    return [releases[day] for day in sorted(releases)]


def build_snapshot(root=ROOT, staging=STAGING, baseline=WORKBOOK):
    parent = _pointer(root)["active"]
    path = baseline if parent == BASELINE else _validated_snapshot(root, parent)[0]
    tables = load_workbook(path)
    releases = _staged_releases(staging)
    identifier = _identity(parent, [release.audit["sha256"] for release in releases])
    out = _snapshot_dir(root, identifier)
    if out.exists():
        return _validated_snapshot(root, identifier)[1]
    for release in releases:
        status, changes = _changes(tables, release)
        release.audit.update(status=status, revisions=changes)
        if status != "duplicate":
            day = pd.Timestamp(release.audit["report_date"])
            for sheet in FIELDS:
                remaining = tables[sheet].loc[~tables[sheet][DATE].eq(day)]
                tables[sheet] = pd.concat([remaining, release.tables[sheet]], ignore_index=True).sort_values(DATE)
    if all(release.audit["status"] == "duplicate" for release in releases):
        return {"snapshot_id": None, "parent": parent, "releases": [release.audit for release in releases]}

    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as temporary:
        temporary = Path(temporary)
        workbook = temporary / "weekly.xlsx"
        with pd.ExcelWriter(workbook, engine="openpyxl") as writer:
            for sheet, frame in tables.items():
                frame.to_excel(writer, sheet_name=sheet, index=False)
                # Keep source names and other strings as text, including any leading =.
                for row in writer.sheets[sheet].iter_rows():
                    for cell in row:
                        if cell.data_type == "f":
                            cell.data_type = "s"
        normalized = load_workbook(workbook)
        for release in releases:
            if release.audit["status"] != "duplicate":
                day = pd.Timestamp(release.audit["report_date"])
                validate_release({sheet: frame.loc[frame[DATE].eq(day)] for sheet, frame in normalized.items()})
        manifest = {"snapshot_id": identifier, "parent": parent, "workbook_sha256": _digest(workbook),
                    "row_counts": {sheet: len(frame) for sheet, frame in normalized.items()},
                    "releases": [release.audit for release in releases]}
        (temporary / "audit.json").write_text(json.dumps(manifest, ensure_ascii=False, allow_nan=False, indent=2),
                                             encoding="utf-8")
        temporary.rename(out)
    return manifest


@contextmanager
def _approval_lock(root):
    root.mkdir(parents=True, exist_ok=True)
    lock = root / "approval.lock"
    lock.mkdir()
    try:
        yield
    finally:
        lock.rmdir()


def approve(root, identifier):
    with _approval_lock(root):
        _, manifest = _validated_snapshot(root, identifier)
        active = _pointer(root)["active"]
        if manifest["parent"] != active:
            raise ValueError("Active snapshot changed. Rebuild and review the candidate against the current release.")
        _atomic_write(root / "active.json", json.dumps({"active": identifier, "previous": active}).encode())
    return identifier


def rollback(root):
    with _approval_lock(root):
        state = _pointer(root)
        target = state["previous"]
        if target != BASELINE:
            _validated_snapshot(root, target)
        _atomic_write(root / "active.json", json.dumps({"active": target, "previous": state["active"]}).encode())
    return target


@st.cache_data(max_entries=2, show_spinner=False)
def _approved(root, identifier):
    path, _ = _validated_snapshot(root, identifier)
    tables = load_workbook(path)
    for frame in tables.values():
        frame.attrs["source_repository"] = f"{identifier}/weekly.xlsx"
    return tables


def approved_tables(original, root=ROOT):
    """Return approved V3 data or the original tables and a user-safe failure status."""
    try:
        identifier = _pointer(root)["active"]
        if identifier == BASELINE:
            return original, None, None
        return _approved(root, identifier), identifier, None
    except (OSError, ValueError, KeyError, TypeError):
        return original, None, "Approved weekly data is unavailable. Showing the original validated workbook."


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("build")
    commands.add_parser("status")
    commands.add_parser("rollback")
    commands.add_parser("promote").add_argument("--approve", required=True, metavar="SNAPSHOT_ID")
    args = parser.parse_args()
    try:
        if args.command == "build":
            manifest = build_snapshot()
            print(json.dumps({key: value for key, value in manifest.items() if key != "releases"}))
            for release in manifest["releases"]:
                print(release["report_date"], release["status"], len(release["revisions"]))
        elif args.command == "promote":
            print(approve(ROOT, args.approve))
        elif args.command == "rollback":
            print(rollback(ROOT))
        else:
            print(json.dumps(_pointer(ROOT)))
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"Weekly publication failed: {exc}\n")


if __name__ == "__main__":
    main()
