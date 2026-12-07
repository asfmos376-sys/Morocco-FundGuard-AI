import csv
from collections import Counter
from datetime import date, datetime

import pytest
from openpyxl import Workbook, load_workbook

from src.data_loader import ASSETS, FIELDS, load_workbook as load_weekly
from src.validation import CATEGORY
from src.historical_opcvm import (
    AGGREGATE, KEY_FIELDS, ROOT, build, extract_number, reporting_month, resolve,
)


def test_reporting_month():
    assert reporting_month(datetime(2023, 9, 25)) == "2023-09-01"
    assert reporting_month(date(2026, 8, 2)) == "2026-08-01"
    with pytest.raises(ValueError):
        reporting_month("08/02/26")


def test_numeric_extraction_and_formula_cache():
    sheet = Workbook().active
    for raw in (0, 3.25, -7):
        sheet["A1"] = raw
        assert extract_number(sheet["A1"], sheet["B1"]) == (raw, "numeric", None, raw)
    assert extract_number(sheet["C1"], sheet["B1"]) == (None, "blank", None, None)
    sheet["A1"] = "=1+1"
    assert extract_number(sheet["A1"], sheet["B1"]) == (
        None, "formula_without_cache", "=1+1", None)
    sheet["B1"] = 2
    assert extract_number(sheet["A1"], sheet["B1"]) == (2, "formula_cached", "=1+1", 2)
    for raw in (True, "#N/A", "0"):
        sheet["A1"] = raw
        assert extract_number(sheet["A1"], sheet["B1"])[:2] == (None, "invalid_value")


def observation(value=1, vintage="2023-09", **changes):
    return {
        "date": "2023-09-01", "frequency": "monthly", "fund_category": "Actions",
        "indicator_path": "actif", "value": value, "unit": "MDH", "currency": "MAD",
        "source_vintage": vintage, "source_file": vintage + ".xlsx",
        "source_sheet": "Sheet", "source_cell": "B5",
        "value_status": "blank" if value is None else "numeric", **changes,
    }


@pytest.mark.parametrize(("new_value", "status"), [
    (1, "identical_duplicate"), (2, "revised"), (None, "overlap_missing"),
])
def test_overlap_selects_latest(new_value, status):
    old, new = observation(), observation(new_value, "2026-08")
    canonical, audit = resolve([new, old], [])
    assert canonical == [new]
    assert [row["comparison"] for row in audit] == ["selected_latest", status]
    assert [row["is_canonical"] for row in audit] == [True, False]


def test_same_vintage_conflict_and_exact_duplicate():
    old = observation()
    second = observation(source_cell="C5")
    canonical, audit = resolve([second, old], [])
    assert canonical == [old]
    assert [row["comparison"] for row in audit] == ["identical_duplicate", "selected_latest"]
    quality = []
    canonical, audit = resolve([old, {**second, "value": 2}], quality)
    assert canonical == []
    assert len(audit) == len(quality) == 2
    assert all(row["comparison"] == "same_vintage_conflict" for row in audit)


def test_unmatched_indicators_and_incompatible_units_are_preserved():
    quality = []
    canonical, audit = resolve([
        observation(), observation(vintage="2026-08", unit="MAD"),
        observation(indicator_path="actif/credits"),
    ], quality)
    assert len(canonical) == len(audit) == 3
    assert Counter(row["check"] for row in quality) == {
        "incompatible_unit_or_currency": 2, "unmatched_indicator": 3,
    }


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def test_pipeline_reproduces_audit_and_traces_every_observation(tmp_path):
    inputs = ROOT / "data" / "opa"
    summary = build(inputs, tmp_path)
    assert summary["extracted"] == 47101
    assert summary["canonical"] == 25843
    assert summary["comparisons"] == {
        "identical_duplicate": 21081, "revised": 177,
        "selected_latest": 21258, "single_source": 4585,
    }
    assert summary["quality"] == {
        "sheet_inventory": 8, "empty_sheet": 8, "source_sha256": 8,
        "subtotal_difference": 2599,
    }
    for generated in tmp_path.glob("*.csv"):
        expected = (ROOT / "data" / "processed" / generated.name).read_bytes()
        assert generated.read_bytes() == expected.replace(b"\r\n", b"\n")
    canonical = read_csv(tmp_path / "historical_opcvm.csv")
    audit = read_csv(tmp_path / "historical_revisions.csv")
    assert len({tuple(r[field] for field in KEY_FIELDS) for r in canonical}) == len(canonical)
    assert {(r["unit"], r["currency"], r["frequency"]) for r in audit} == {("MDH", "MAD", "monthly")}
    assert {r["fund_category"] for r in canonical if r["category_scope"] == "aggregate"} == {AGGREGATE}
    assert {r["fund_category"] for r in canonical if r["category_scope"] == "subgroup"} == {
        "Actions", "Diversifiés", "Obligations",
    }
    paths = {(r["source_file"], r["date"], r["indicator_path"]) for r in audit}
    by_file = {}
    for row in audit:
        by_file.setdefault(row["source_file"], []).append(row)
        if row["parent_indicator"]:
            assert (row["source_file"], row["date"], row["parent_indicator"]) in paths
    for name, rows in by_file.items():
        workbook = load_workbook(inputs / name, data_only=True)
        try:
            for row in rows:
                sheet = workbook[row["source_sheet"]]
                assert float(row["value"]) == sheet[row["source_cell"]].value
                assert row["original_indicator"] == sheet[row["source_label_cell"]].value
                header = sheet[row["source_date_cell"]].value
                assert row["source_date"] == header.date().isoformat()
                assert row["date"] == reporting_month(header)
        finally:
            workbook.close()


def test_weekly_loader_keeps_published_tables():
    tables = load_weekly()
    assert tuple(tables) == tuple(FIELDS)
    assert sorted(map(len, tables.values())) == [220, 308, 308, 528]
    assert set(tables[ASSETS][CATEGORY]) >= {"Obligations CT", "Obligations MLT"}
