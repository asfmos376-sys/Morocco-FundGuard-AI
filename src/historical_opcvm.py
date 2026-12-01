"""Normalize and audit the monthly OPCVM patrimony releases."""
import argparse
import csv
import hashlib
import json
import math
import tempfile
import unicodedata
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
CATEGORIES = {
    "autres que monetaires": "Autres que monétaires",
    "obligations": "Obligations",
    "actions": "Actions",
    "diversifies": "Diversifiés",
}
AGGREGATE = CATEGORIES["autres que monetaires"]
SIDES = {"actif": "assets", "passif": "liabilities"}
FIELDS = (
    "date", "frequency", "fund_category", "category_scope", "balance_sheet_side",
    "indicator", "original_indicator", "indicator_path", "parent_indicator",
    "value", "unit", "currency", "value_status", "source_file", "source_sheet",
    "source_cell", "source_label_cell", "source_date_cell", "source_date",
    "source_vintage", "source_formula", "source_raw_value",
)
QUALITY_FIELDS = ("check", "source_file", "source_sheet", "source_cell",
                  "date", "fund_category", "indicator_path", "detail")
KEY_FIELDS = ("date", "frequency", "fund_category", "indicator_path", "unit", "currency")
TOTAL_TOLERANCE_MDH = 0.01


def normalized_label(value):
    value = unicodedata.normalize("NFKD", value.casefold().replace("’", "'"))
    return " ".join("".join(c for c in value if not unicodedata.combining(c)).split())


def reporting_month(value):
    if not isinstance(value, date):
        raise ValueError(f"Expected an Excel date, got {value!r}")
    return date(value.year, value.month, 1).isoformat()


def extract_number(cell, cached_cell):
    formula = cell.value if cell.data_type == "f" else None
    effective = cached_cell if formula else cell
    raw = effective.value
    if raw is None:
        return None, "formula_without_cache" if formula else "blank", formula, raw
    if (effective.data_type not in {"e", "b"} and type(raw) in {int, float}
            and math.isfinite(raw)):
        return raw, "formula_cached" if formula else "numeric", formula, raw
    return None, "invalid_value", formula, str(raw)


def issue(quality, check, record, detail):
    quality.append({
        "check": check, **{field: record.get(field) for field in QUALITY_FIELDS[1:-1]},
        "detail": detail,
    })


def read_release(path, quality):
    if path.name.endswith("-sept-2023.xlsx"):
        vintage = "2023-09"
    elif path.name.endswith("_aout-2026.xlsx"):
        vintage = "2026-08"
    else:
        raise ValueError(f"Unrecognized release: {path.name}")
    book = load_workbook(path)
    cache = load_workbook(path, data_only=True)
    records = []
    try:
        for sheet in book:
            origin = {"source_file": path.name, "source_sheet": sheet.title}
            populated = [row for row in sheet.iter_rows()
                         if any(cell.value is not None for cell in row)]
            if not populated:
                issue(quality, "empty_sheet", origin, "No populated cells")
                continue
            title, unit, header, *body = populated
            prefix = "compte de patrimoine des opcvm "
            if (not isinstance(title[0].value, str)
                    or not normalized_label(title[0].value).startswith(prefix)
                    or any(c.value is not None for c in title[1:] + unit[1:])
                    or unit[0].value != "Encours en MDH" or header[0].value is not None):
                raise ValueError(f"Unexpected title, unit or header in {origin}")
            category = CATEGORIES[normalized_label(title[0].value)[len(prefix):]]
            headers = [cell for cell in header[1:] if cell.value is not None]
            if not headers:
                raise ValueError(f"No dates in {origin}")
            months = {cell.column: reporting_month(cell.value) for cell in headers}
            counts = Counter(months.values())
            for cell in headers:
                period = months[cell.column]
                if counts[period] > 1:
                    issue(quality, "duplicate_month_header", {**origin, "date": period,
                          "fund_category": category, "source_cell": cell.coordinate},
                          "Multiple date columns for this reporting month")
            start, end = min(counts), max(counts)
            first, last = date.fromisoformat(start), date.fromisoformat(end)
            for month_index in range(first.year * 12 + first.month - 1,
                                     last.year * 12 + last.month):
                year, month = divmod(month_index, 12)
                period = date(year, month + 1, 1).isoformat()
                if period not in counts:
                    issue(quality, "missing_month", {**origin, "date": period,
                          "fund_category": category}, "Missing header in release")
            side = root = subtotal = None
            for row in body:
                label = row[0]
                if not isinstance(label.value, str) or not label.value.strip():
                    raise ValueError(f"Unlabelled populated row in {origin}: {label.coordinate}")
                name = normalized_label(label.value)
                if name in SIDES:
                    side, root, subtotal = SIDES[name], name, None
                    parent = None
                elif label.alignment.indent == 0:
                    parent, subtotal = root, f"{root}/{name}"
                elif label.alignment.indent == 3 and subtotal:
                    parent = subtotal
                else:
                    raise ValueError(f"Unexpected hierarchy in {origin}: {label.coordinate}")
                if side is None or any(c.value is not None and c.column not in months for c in row[1:]):
                    raise ValueError(f"Unmapped data in {origin}: {label.coordinate}")
                indicator_path = f"{parent}/{name}" if parent else name
                for header_cell in headers:
                    cell = row[header_cell.column - 1]
                    value, status, formula, raw = extract_number(
                        cell, cache[sheet.title][cell.coordinate])
                    record = {
                        **origin, "date": months[cell.column], "frequency": "monthly",
                        "fund_category": category,
                        "category_scope": "aggregate" if category == AGGREGATE else "subgroup",
                        "balance_sheet_side": side, "indicator": name,
                        "original_indicator": label.value, "indicator_path": indicator_path,
                        "parent_indicator": parent, "value": value, "unit": "MDH",
                        "currency": "MAD", "value_status": status, "source_cell": cell.coordinate,
                        "source_label_cell": label.coordinate, "source_date_cell": header_cell.coordinate,
                        "source_date": (header_cell.value.date() if isinstance(header_cell.value, datetime)
                                        else header_cell.value).isoformat(),
                        "source_vintage": vintage, "source_formula": formula, "source_raw_value": raw,
                    }
                    records.append(record)
                    if value is None or formula:
                        issue(quality, status, record, str(raw))
            members = [r for r in records if r["source_sheet"] == sheet.title]
            issue(quality, "sheet_inventory", {**origin, "fund_category": category}, json.dumps({
                "vintage": vintage, "months": len(counts), "date_columns": len(headers),
                "first_source_date": min(r["source_date"] for r in members),
                "last_source_date": max(r["source_date"] for r in members),
                "indicator_rows": len(body), "populated_rows": len(populated),
                "observations": len(members), "numeric": sum(r["value"] is not None for r in members),
                "formula_cells": sum(r["source_formula"] is not None for r in members),
            }, sort_keys=True))
    finally:
        book.close()
        cache.close()
    return records


def resolve(records, quality):
    """Select latest compatible month/category/path/unit; preserve all source rows."""
    groups = defaultdict(list)
    coverage = defaultdict(set)
    definitions = defaultdict(set)
    for row in records:
        key = tuple(row[field] for field in KEY_FIELDS)
        groups[key].append(row)
        coverage[key[:3]].add(row["source_vintage"])
        definitions[key[:4]].add(key[4:])
    canonical, audit = [], []
    for key, rows in sorted(groups.items()):
        latest = max(row["source_vintage"] for row in rows)
        candidates = [row for row in rows if row["source_vintage"] == latest]
        by_vintage = defaultdict(list)
        for row in rows:
            by_vintage[row["source_vintage"]].append(row)
        conflicting = {
            vintage for vintage, members in by_vintage.items()
            if len({(r["value"], r["value_status"] if r["value"] is None else None)
                    for r in members}) > 1
        }
        incompatible = len(definitions[key[:4]]) > 1
        selected = None if latest in conflicting else min(
            candidates, key=lambda r: (r["source_file"], r["source_sheet"], r["source_cell"]))
        unmatched = set(by_vintage) != coverage[key[:3]]
        for row in rows:
            if incompatible:
                issue(quality, "incompatible_unit_or_currency", row, "Kept in separate series")
            vintage = row["source_vintage"]
            if vintage in conflicting:
                status = "same_vintage_conflict"
                issue(quality, status, row, "Conflicting source cells")
            elif selected is None:
                status = "unresolved_latest"
            elif unmatched:
                status = "unmatched_indicator"
                issue(quality, status, row, "Indicator absent from another release covering this month")
            elif len(rows) == 1:
                status = "single_source"
            elif row is selected:
                status = "selected_latest"
            elif row["value"] is None or selected["value"] is None:
                status = "overlap_missing"
                issue(quality, status, row, "At least one source value is missing")
            elif row["value"] == selected["value"]:
                status = "identical_duplicate"
            else:
                status = "revised"
            audit.append({**row, "comparison": status, "is_canonical": row is selected})
        if selected is not None:
            canonical.append(selected)
    return canonical, audit


def validate_totals(records, quality):
    by_period = defaultdict(list)
    for row in records:
        by_period[(row["source_file"], row["source_sheet"], row["source_date_cell"])].append(row)
    for rows in by_period.values():
        children = defaultdict(list)
        roots = {}
        for row in rows:
            if row["parent_indicator"]:
                children[row["parent_indicator"]].append(row)
            else:
                roots[row["indicator_path"]] = row
        for parent in rows:
            components = children[parent["indicator_path"]]
            if components:
                check_total(parent, components, "subtotal", quality)
        check_total(roots["actif"], [roots["passif"]], "balance", quality)


def check_total(parent, components, name, quality):
    values = [row["value"] for row in [parent, *components]]
    detail = {"components": [row["source_cell"] for row in components],
              "tolerance_mdh": TOTAL_TOLERANCE_MDH}
    if any(value is None for value in values):
        issue(quality, f"{name}_uncheckable", parent, json.dumps(detail))
        return
    residual = values[0] - math.fsum(values[1:])
    if abs(residual) > TOTAL_TOLERANCE_MDH:
        detail["residual_mdh"] = residual
        issue(quality, f"{name}_difference", parent, json.dumps(detail))


def build(source_dir, output_dir):
    quality = []
    records = []
    for path in sorted(source_dir.glob("*.xlsx")):
        issue(quality, "source_sha256", {"source_file": path.name},
              hashlib.sha256(path.read_bytes()).hexdigest())
        records.extend(read_release(path, quality))
    expected = {(category, vintage) for category in CATEGORIES.values()
                for vintage in ("2023-09", "2026-08")}
    if {(row["fund_category"], row["source_vintage"]) for row in records} != expected:
        raise ValueError("Expected both releases for all four fund categories")
    validate_totals(records, quality)
    canonical, audit = resolve(records, quality)
    output_dir.mkdir(parents=True, exist_ok=True)
    outputs = (
        ("historical_opcvm.csv", FIELDS, canonical),
        ("historical_revisions.csv", (*FIELDS, "comparison", "is_canonical"), audit),
        ("historical_data_quality.csv", QUALITY_FIELDS, quality),
    )
    with tempfile.TemporaryDirectory(dir=output_dir) as staging:
        for filename, fields, rows in outputs:
            with (Path(staging) / filename).open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fields, lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
        for filename, _, _ in outputs:
            (Path(staging) / filename).replace(output_dir / filename)
    return {
        "extracted": len(records), "canonical": len(canonical),
        "comparisons": dict(Counter(row["comparison"] for row in audit)),
        "quality": dict(Counter(row["check"] for row in quality)),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, default=ROOT / "data" / "opa")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data" / "processed")
    args = parser.parse_args()
    print(json.dumps(build(args.source_dir, args.output_dir), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
