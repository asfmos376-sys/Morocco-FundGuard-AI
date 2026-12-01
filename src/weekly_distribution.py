"""Distribute explicitly approved weekly snapshots with the deployed Git revision."""
from hashlib import sha256
import json
from pathlib import Path

from src.data_loader import WORKBOOK
from src.official_updates import _atomic_write
from src.weekly_publication import (
    BASELINE, IDENTIFIER, ROOT, _approval_lock, _approved, _digest, _pointer, _read_json,
    _snapshot_dir, _validated_snapshot, approved_tables,
)

PACKAGE = WORKBOOK.parent / "weekly_releases"
INDEX = "release.json"
FILES = ("weekly.xlsx", "audit.json")


def _entry(root, identifier):
    path, _ = _validated_snapshot(root, identifier)
    directory = path.parent
    return {name: _digest(directory / name) for name in FILES}


def bundle(expected, *, local=ROOT, package=PACKAGE):
    """Prepare repository artifacts after local approval. No Git operation is performed."""
    with _approval_lock(local):
        state = _pointer(local)
        if state["active"] != expected:
            raise ValueError("Expected ID does not match the locally approved snapshot.")
        checksums = {identifier: _entry(local, identifier)
                     for identifier in dict.fromkeys(state.values()) if identifier != BASELINE}
        plan = {"schema": 1, **state, "checksums": checksums}
        package.mkdir(parents=True, exist_ok=True)
        for identifier, files in checksums.items():
            source = _snapshot_dir(local, identifier)
            out = _snapshot_dir(package, identifier)
            out.mkdir(parents=True, exist_ok=True)
            for name, digest in files.items():
                content = (source / name).read_bytes()
                if sha256(content).hexdigest() != digest:
                    raise ValueError("Snapshot changed while preparing repository artifacts.")
                if not (out / name).exists() or _digest(out / name) != digest:
                    _atomic_write(out / name, content)
        _atomic_write(package / INDEX, json.dumps(plan, indent=2).encode())
        return plan


def package_state(package=PACKAGE):
    plan = _read_json(package / INDEX)
    if not isinstance(plan, dict) or set(plan) != {"schema", "active", "previous", "checksums"} or plan["schema"] != 1:
        raise ValueError("Invalid repository release manifest.")
    active, previous, checksums = plan["active"], plan["previous"], plan["checksums"]
    ids = (active, previous)
    if any(not isinstance(item, str) or item != BASELINE and not IDENTIFIER.fullmatch(item) for item in ids):
        raise ValueError("Invalid repository snapshot ID.")
    if not isinstance(checksums, dict) or set(checksums) != {item for item in ids if item != BASELINE}:
        raise ValueError("Repository snapshot checksums are incomplete.")
    for files in checksums.values():
        if not isinstance(files, dict) or set(files) != set(FILES) or any(
            not isinstance(value, str) or not IDENTIFIER.fullmatch(value) for value in files.values()
        ):
            raise ValueError("Invalid repository snapshot checksum.")
    return plan


def _verified_files(package, identifier, checksums):
    directory = _snapshot_dir(package, identifier)
    for name in FILES:
        file = directory / name
        if file.resolve().parent != directory.absolute() or _digest(file) != checksums[name]:
            raise ValueError("Repository snapshot checksum mismatch.")
    return directory


def resolved_tables(original, *, package=PACKAGE, local=ROOT):
    if not (package / INDEX).exists():
        return approved_tables(original, local)
    try:
        plan = package_state(package)
        identifier = plan["active"]
        if identifier == BASELINE:
            return original, None, None
        _verified_files(package, identifier, plan["checksums"][identifier])
        return _approved(package, identifier), identifier, None
    except (OSError, ValueError, KeyError, TypeError):
        return original, None, "Repository snapshot verification failed. Showing the original validated workbook."


def validate_package(package=PACKAGE):
    """CI check for the repository pointer and both targets, when a package exists."""
    if not (package / INDEX).exists():
        return None
    plan = package_state(package)
    for identifier, checksums in plan["checksums"].items():
        _verified_files(package, identifier, checksums)
        _validated_snapshot(package, identifier)
    return plan


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("bundle").add_argument("--expect", required=True, metavar="APPROVED_ID")
    actions.add_parser("verify")
    args = parser.parse_args()
    try:
        result = bundle(args.expect) if args.action == "bundle" else validate_package()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"Repository snapshot validation failed: {exc}\n")
    print(json.dumps(result or {"active": BASELINE}, indent=2))


if __name__ == "__main__":
    main()
