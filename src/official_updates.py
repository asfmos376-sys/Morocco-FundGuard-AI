"""Manually stage official AMMC releases outside the application's datasets."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
from html.parser import HTMLParser
from io import BytesIO
import json
import os
from pathlib import Path
import re
import ssl
from tempfile import NamedTemporaryFile
from urllib.parse import unquote, urljoin, urlsplit
from zipfile import BadZipFile, ZipFile

import httpx

INDEX = "https://www.ammc.ma/fr/publication/donnees-statistiques"
HOST = "www.ammc.ma"
ROOT = Path(__file__).resolve().parents[1] / ".updates" / "ammc"
LIMIT = 2 * 1024 * 1024
UNPACKED_LIMIT = 20 * 1024 * 1024
WEEKLY_FILE = re.compile(r"stat[ _-]+opcvm[ _-]+hebdo[ _-]+ammc[ _-]*[0-9 _-]+\.xlsx?", re.I)
OLE_SIGNATURE = bytes.fromhex("d0cf11e0a1b11ae1")


class UpdateError(ValueError):
    pass


class _Links(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.urls = {}

    def handle_starttag(self, tag, attrs):
        href = dict(attrs).get("href")
        if tag != "a" or not href:
            return
        url = urljoin(INDEX, href)
        target = urlsplit(url)
        filename = unquote(target.path.removeprefix("/sites/default/files/"))
        if (target.scheme, target.netloc) != ("https", HOST) or target.query or target.fragment:
            return
        if not target.path.startswith("/sites/default/files/") or not WEEKLY_FILE.fullmatch(filename):
            return
        self.urls[url] = filename


def discover(html):
    parser = _Links()
    parser.feed(html)
    return list(parser.urls.items())


def _download(client, url):
    with client.stream("GET", url, follow_redirects=False, headers={"Accept-Encoding": "identity"}) as response:
        response.raise_for_status()
        content = bytearray()
        for chunk in response.iter_bytes(chunk_size=65536):
            content.extend(chunk)
            if len(content) > LIMIT:
                raise UpdateError("The official response exceeded the staging size limit.")
        return bytes(content)


def _container_type(filename, raw):
    if filename.lower().endswith(".xls"):
        if not raw.startswith(OLE_SIGNATURE):
            raise UpdateError("The .xls resource is not an OLE workbook container.")
        return "ole_container_only"
    try:
        with ZipFile(BytesIO(raw)) as book:
            details = book.infolist()
            names = book.namelist()
            if (len(names) != len(set(names)) or sum(member.file_size for member in details) > UNPACKED_LIMIT
                    or not {"xl/workbook.xml", "[Content_Types].xml"} <= set(names)):
                raise UpdateError("The .xlsx resource is not a supported workbook container.")
    except BadZipFile as exc:
        raise UpdateError("The .xlsx resource is not a ZIP workbook container.") from exc
    return "ooxml_container_only"


def _atomic_write(path, data):
    with NamedTemporaryFile(dir=path.parent, mode="wb", delete=False) as artifact:
        temporary = Path(artifact.name)
        try:
            artifact.write(data)
            artifact.flush()
            os.fsync(artifact.fileno())
        except BaseException:
            artifact.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def stage(client, directory, limit=3):
    if type(limit) is not int or not 1 <= limit <= 10:
        raise UpdateError("Select between one and ten attachments.")
    candidates = discover(_download(client, INDEX).decode("utf-8"))
    if not candidates:
        raise UpdateError("No matching weekly attachments were discovered.")
    # Finish all downloads and container checks before writing the new manifest.
    pending = []
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for url, filename in candidates[:limit]:
        raw = _download(client, url)
        validation = _container_type(filename, raw)
        file_hash = sha256(raw).hexdigest()
        staged_name = f"{file_hash}{Path(filename).suffix.lower()}"
        pending.append((staged_name, raw, {
            "source_url": url, "source_file": filename, "sha256": file_hash,
            "bytes": len(raw), "staged_file": staged_name, "container_validation": validation,
            "status": "awaiting_financial_normalization",
        }))
    directory.mkdir(parents=True, exist_ok=True)
    for name, raw, item in pending:
        target = directory / name
        if not target.is_file() or sha256(target.read_bytes()).hexdigest() != item["sha256"]:
            _atomic_write(target, raw)
    result = {"source_index": INDEX, "staged_at_utc": now, "attachments": [item for _, _, item in pending]}
    _atomic_write(directory / "manifest.json", json.dumps(result, indent=2).encode("utf-8"))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=3)
    args = parser.parse_args()
    try:
        with httpx.Client(timeout=10, follow_redirects=False, trust_env=False,
                          verify=ssl.create_default_context()) as client:
            result = stage(client, ROOT, args.limit)
    except (httpx.HTTPError, OSError, ValueError):
        parser.exit(1, "Could not stage official attachments. The previous manifest remains available.\n")
    print(f"Staged {len(result['attachments'])} AMMC attachments for financial review.")


if __name__ == "__main__":
    main()
