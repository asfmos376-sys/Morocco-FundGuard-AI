from io import BytesIO
import json
from zipfile import ZipFile

import httpx
import pytest

from src.gemini_budget import GeminiBudget
from src.official_updates import HOST, INDEX, UpdateError, discover, stage

XLSX = "/sites/default/files/STAT_OPCVM_HEBDO_AMMC_13112026.xlsx"
OFFICIAL_HTML = f"""
<a href="{XLSX}">Official weekly release</a>
<a href="{XLSX}">Duplicate link</a>
<a href="//example.test{XLSX}">Untrusted host</a>
<a href="{XLSX}?next=other">Unexpected attachment URL</a>
<a href="/sites/default/files/Indicateurs_mensuels.pdf">Unrelated report</a>
"""


def test_discovery_allows_only_official_attachment_links():
    assert discover(OFFICIAL_HTML) == [(f"https://{HOST}{XLSX}", XLSX.rsplit("/", 1)[1])]


def test_failed_update_preserves_previous_manifest_and_bytes(tmp_path):
    blob = BytesIO()
    with ZipFile(blob, "w") as fixture:
        fixture.writestr("xl/workbook.xml", "<workbook/>")
        fixture.writestr("[Content_Types].xml", "<Types/>")
    good = blob.getvalue()
    attachment = [good]

    def transport(request):
        url = str(request.url)
        if url == INDEX:
            return httpx.Response(200, text=OFFICIAL_HTML)
        assert request.url.host == HOST and request.url.path == XLSX
        return httpx.Response(200, content=attachment[0])

    with httpx.Client(transport=httpx.MockTransport(transport), follow_redirects=False) as client:
        manifest = stage(client, tmp_path)
        record = manifest["attachments"][0]
        assert record["status"] == "awaiting_financial_normalization"
        archived = tmp_path / record["staged_file"]
        assert archived.read_bytes() == good
        touched = archived.stat().st_mtime_ns
        stage(client, tmp_path)
        valid = (tmp_path / "manifest.json").read_bytes()
        assert archived.stat().st_mtime_ns == touched
        attachment[0] = b"<html>Unexpected response</html>"
        with pytest.raises(UpdateError):
            stage(client, tmp_path)
        assert (tmp_path / "manifest.json").read_bytes() == valid
        assert archived.read_bytes() == good
        assert len(json.loads(valid)["attachments"]) == 1


def test_per_session_call_budget_and_quota_cooldown():
    budget = GeminiBudget(maximum=2, window_seconds=60, cooldown_seconds=60)
    assert budget.permit(now=1)
    assert budget.permit(now=2)
    assert not budget.permit(now=3)
    assert budget.permit(now=61)
    budget.record(429, now=62)
    assert not budget.permit(now=121.9)
    assert budget.permit(now=122)
    assert GeminiBudget().permit(now=62)
