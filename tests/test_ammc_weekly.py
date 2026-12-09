from hashlib import sha256
from io import BytesIO
import json

from openpyxl import Workbook, load_workbook as read_excel
import pandas as pd
import pytest
from navigation_testing import open_view

from src.ammc_weekly import normalize_release
from src import executive_home, weekly_distribution
from src.copilot_language import normalize
from src.data_loader import AMOUNT, ASSETS, FIELDS, FLOWS, HOLDINGS, INDICES, PROVENANCE, REDS, SUBS, VARIATIONS, WORKBOOK, load_workbook
from src.validation import CATEGORY, DATE
from src.weekly_publication import approve, approved_tables, build_snapshot, rollback
from src.weekly_distribution import bundle, resolved_tables, validate_package


@pytest.fixture(scope="module")
def original():
    return load_workbook()


def source_bytes(original, alter=None):
    """Rearranged synthetic layout using a baseline snapshot as the numeric fixture."""
    book = Workbook()
    sheet = book.active
    sheet.title = "Français "
    source = {name: frame.loc[frame[DATE].eq(pd.Timestamp("2026-11-09"))] for name, frame in original.items()}
    sheet.append([None, "Actif net par catégorie OPCVM"])
    sheet.append([None, None, None, None, None, "Variation (%)"])
    periods = ["Variation Hebdomadaire", "Variation Mensuelle", "Variation Annuelle"]
    sheet.append([None, "Catégorie", "Nombre OPCVM", "Montant", "Structure", *periods])
    for row in source[ASSETS].to_dict("records"):
        sheet.append([None, row[CATEGORY], *[row[key] for key in FIELDS[ASSETS]]])
    sheet.append([None, "Indices de performance"])
    sheet.append([None, "Catégorie", "Indices", *periods])
    for row in source[INDICES].to_dict("records"):
        sheet.append([None, row["Catégorie source"], row["Indice"], *[row[key] for key in VARIATIONS]])
    sheet.append([None, "1 les indices tiennent compte des opérations sur titres"])
    sheet.append([None, "Actif Total Par Catégorie De Valeurs"])
    sheet.append([None, "Catégorie", "Montant", "Structure", *periods])
    for row in source[HOLDINGS].to_dict("records"):
        sheet.append([None, row[CATEGORY], *[row[key] for key in FIELDS[HOLDINGS]]])
    sheet.append([None, "Souscriptions et rachats par Catégorie OPCVM"])
    flow = source[FLOWS].set_index(CATEGORY)
    names = [name for name in flow.index if name != "TOTAL"]
    sheet.append([None, "Catégorie", *names, None, "TOTAL"])
    for key in (SUBS, REDS):
        sheet.append([None, key, *flow.loc[names, key], None, flow.at["TOTAL", key]])
    if alter is not None:
        alter(sheet)
    raw = BytesIO()
    book.save(raw)
    book.close()
    return raw.getvalue()


def stage(staging, name, raw):
    staged = sha256(raw).hexdigest()
    file = f"{staged}.xlsx"
    staging.mkdir(exist_ok=True)
    (staging / file).write_bytes(raw)
    (staging / "manifest.json").write_text(json.dumps({
        "attachments": [{"source_file": name, "sha256": staged, "staged_file": file}],
    }), encoding="utf-8")


def test_consolidated_raw_and_normalized_counts_reconcile(original):
    raw = pd.read_excel(WORKBOOK, sheet_name="Détail intégral")
    line = PROVENANCE[3]
    references = set().union(*(set(frame[line]) for frame in original.values()),
                             set(original[FLOWS]["Ligne rachats"]))
    assert sum(map(len, original.values())) == 1364
    assert len(raw) == 2601 and len(references) == 1144
    assert references <= set(raw[line])
    types = set(raw.loc[~raw[line].isin(references), "Type de ligne"].map(normalize))
    assert types == {"vide", "section", "en tete", "libelle", "note", "titre du rapport"}


def test_supported_sections_and_cell_traceability(original):
    raw = source_bytes(original, lambda sheet: setattr(sheet["F4"], "value", "—"))
    release = normalize_release("STAT_OPCVM_HEBDO_AMMC_13112026.xlsx", raw)
    assert release.audit["report_date"] == "2026-11-13"
    assert release.audit["checks"] == {ASSETS: 7, INDICES: 5, HOLDINGS: 12, FLOWS: 7}
    assert len(release.audit["measurements"]) == 136
    assert [item["cell"] for item in release.audit["measurements"] if item["missing"]] == ["F4"]
    assert pd.isna(release.tables[ASSETS].iloc[0][VARIATIONS[0]])
    assert (release.tables[HOLDINGS][AMOUNT] == 0).any()
    assert any(item["indicator"] == REDS for item in release.audit["measurements"])
    assert not any(item["cell"] == "F4" for item in release.audit["raw_nonempty_cells"] if item["value"] == "0")


def test_rejects_unmapped_observations_and_financial_gap(original):
    with pytest.raises(ValueError, match="Unmapped financial column"):
        normalize_release("weekly_13112026.xlsx", source_bytes(original, lambda sheet: setattr(sheet["J4"], "value", 29)))
    with pytest.raises(ValueError, match="Unreconciled"):
        normalize_release("weekly_13112026.xlsx", source_bytes(original, lambda sheet: setattr(sheet["D4"], "value", 9999)))


def test_approval_and_rollback_leave_original_bytes_unchanged(tmp_path, original):
    before = sha256(WORKBOOK.read_bytes()).hexdigest()
    root, staging = tmp_path / "weekly", tmp_path / "staging"
    stage(staging, "STAT_OPCVM_HEBDO_AMMC_13112026.xlsx", source_bytes(original))
    candidate = build_snapshot(root, staging)
    assert candidate["row_counts"][ASSETS] == 315 and candidate["releases"][0]["status"] == "new"
    assert approved_tables(original, root)[1] is None
    approve(root, candidate["snapshot_id"])
    updated, active, error = approved_tables(original, root)
    assert active == candidate["snapshot_id"] and error is None
    assert updated[ASSETS][DATE].max() == pd.Timestamp("2026-11-13")
    assert updated[ASSETS].attrs["source_repository"].endswith("/weekly.xlsx")
    assert build_snapshot(root, staging)["releases"][0]["status"] == "duplicate"
    assert rollback(root) == "baseline"
    assert approved_tables(original, root)[0] is original
    assert sha256(WORKBOOK.read_bytes()).hexdigest() == before


def test_repository_package_survives_missing_local_storage_and_rolls_back(tmp_path, original):
    local, staging, repository = tmp_path / "weekly", tmp_path / "staging", tmp_path / "repository"
    stage(staging, "STAT_OPCVM_HEBDO_AMMC_13112026.xlsx", source_bytes(original))
    version = build_snapshot(local, staging)["snapshot_id"]
    with pytest.raises(ValueError, match="locally approved"):
        bundle(version, local=local, package=repository)
    approve(local, version)
    index = bundle(version, local=local, package=repository)
    assert validate_package(repository) == index
    tables, active, warning = resolved_tables(original, package=repository, local=tmp_path / "empty")
    assert active == version and warning is None
    assert tables[ASSETS][DATE].max() == pd.Timestamp("2026-11-13")
    evidence = repository / "snapshots" / version / "audit.json"
    content = evidence.read_bytes()
    evidence.write_bytes(content + b" ")
    actual, active, warning = resolved_tables(original, package=repository, local=local)
    assert actual is original and active is None and warning
    evidence.write_bytes(content)
    assert rollback(local) == "baseline"
    bundle("baseline", local=local, package=repository)
    assert validate_package(repository)["previous"] == version
    assert resolved_tables(original, package=repository, local=tmp_path / "empty") == (original, None, None)


@pytest.mark.parametrize("approved", [False, True], ids=["baseline", "approved-package"])
def test_homepage_preserves_two_argument_renderer_contract(tmp_path, original, monkeypatch, approved):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("GEMINI_FREE_TIER_CONFIRMED", "false")
    monkeypatch.setattr("src.dataset_status._staged_status", lambda *_: ())
    local, staging, repository = tmp_path / "weekly", tmp_path / "staging", tmp_path / "repository"
    if approved:
        stage(staging, "STAT_OPCVM_HEBDO_AMMC_13112026.xlsx", source_bytes(original))
        version = build_snapshot(local, staging)["snapshot_id"]
        approve(local, version)
        bundle(version, local=local, package=repository)
    resolve = weekly_distribution.resolved_tables
    monkeypatch.setattr(weekly_distribution, "resolved_tables",
                        lambda tables: resolve(tables, package=repository, local=tmp_path / "empty"))
    render = executive_home.render_executive_home

    def two_argument_renderer(tables, status):
        assert status["original_observation"] == "2026-11-09"
        return render(tables, status)

    monkeypatch.setattr(executive_home, "render_executive_home", two_argument_renderer)
    app = open_view("Executive Dashboard", "English")
    assert not app.exception
    html = "\n".join(node.proto.body for node in app.get("html") if 'class="fg-freshness"' in node.proto.body)
    day = "2026-11-13" if approved else "2026-11-09"
    label = "Approved active data" if approved else "Active validated baseline"
    assert f"{label} · {day}" in html
    assert any("Main contributions" in node.proto.body for node in app.get("html"))
    assert any(button.key == "brief-investigate" for button in app.button)


def test_corrupt_candidate_and_revision_audit(tmp_path, original):
    root, staging = tmp_path / "weekly", tmp_path / "staging"
    raw = source_bytes(original, lambda sheet: setattr(sheet["F4"], "value", 1.2345678))
    stage(staging, "STAT_OPCVM_HEBDO_AMMC_09112026.xlsx", raw)
    candidate = build_snapshot(root, staging)
    releases = candidate["releases"]
    assert releases[0]["status"] == "revision"
    assert any(change["indicator"] == VARIATIONS[0] and change["after"] == 1.2345678
               for change in releases[0]["revisions"])
    path = root / "snapshots" / candidate["snapshot_id"] / "weekly.xlsx"
    path.write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="integrity"):
        approve(root, candidate["snapshot_id"])
    assert approved_tables(original, root)[0] is original
