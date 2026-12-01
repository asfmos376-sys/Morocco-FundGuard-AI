import ast
from hashlib import sha256
import json
from pathlib import Path

from streamlit.testing.v1 import AppTest

from src.copilot_tools import load_monthly
from src.data_loader import load_workbook
from src.data_quality import QUALITY, _read_artifacts, inventory, source_checks
from src.data_quality import REVISIONS

ROOT = Path(__file__).resolve().parents[1]


def digest(value):
    return sha256(value).hexdigest()


def test_explainability_sources_wiring_and_workbooks_are_protected():
    manifest = json.loads((ROOT / "docs/v3_protected_baseline.json").read_text(encoding="utf8"))
    for path, expected in manifest["sources"].items():
        assert digest((ROOT / path).read_text(encoding="utf8").encode()) == expected, path
    for path, expected in manifest["workbooks"].items():
        assert digest((ROOT / path).read_bytes()) == expected, path
    text = (ROOT / "app.py").read_text(encoding="utf8")
    wiring = {}
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.With) and isinstance(node.items[0].context_expr, ast.Name):
            key = node.items[0].context_expr.id
            if key in ("xai", "smartflow"):
                wiring[key] = node
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr == "set_page_config":
                wiring["page_config"] = node
            if node.func.attr == "markdown" and any(item.arg == "unsafe_allow_html" for item in node.keywords):
                assert "global_css" not in wiring
                wiring["global_css"] = node
        if isinstance(node, ast.FunctionDef) and node.name == "get_data":
            wiring["get_data"] = node
    assert {key: digest(ast.get_source_segment(text, node).encode()) for key, node in wiring.items()} == manifest["app"]
    pins = dict(line.split("==", 1) for line in (ROOT / "requirements.txt").read_text().splitlines() if "==" in line)
    assert {key: pins[key] for key in manifest["dependencies"]} == manifest["dependencies"]


def test_quality_inventory_reconciles_with_local_artifacts():
    data = inventory(load_workbook(), load_monthly())
    assert data.loc[data.frequency.eq("weekly"), "records"].sum() == 1364
    assert data.loc[data.frequency.eq("monthly"), "records"].sum() == 25843
    assert data.missing_values.sum() == 4 and data.duplicate_records.sum() == 0
    findings, revisions = _read_artifacts(QUALITY.stat().st_mtime_ns, REVISIONS.stat().st_mtime_ns)
    assert revisions.set_index("disposition").at["revised", "records"] == 177
    assert source_checks(findings).status.tolist() == ["matches"] * 8
    assert set(inventory(load_workbook(), None).frequency) == {"weekly"}


def test_quality_tab_renders_downloads():
    app = AppTest.from_file(str(ROOT / "app.py")).run(timeout=30)
    assert not app.exception
    quality = next(tab for tab in app.tabs if tab.label == "Data Quality Center")
    assert len(quality.get("download_button")) == 3
