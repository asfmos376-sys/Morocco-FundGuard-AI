"""Normalize supported AMMC weekly worksheets without changing the originals."""
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from io import BytesIO
from math import fsum, isclose, isfinite
from pathlib import Path
import re

import pandas as pd
from openpyxl import load_workbook as read_xlsx
from openpyxl.utils import get_column_letter

from src.copilot_language import normalize
from src.copilot_tools import WEEKLY_COMPONENTS
from src.data_loader import AMOUNT, ASSETS, COUNT, FIELDS, FLOWS, HOLDINGS, INDICES, PROVENANCE, REDS, SHARE, SUBS
from src.official_updates import _container_type
from src.validation import CATEGORY, DATE

SECTIONS = ("actif net par categorie opcvm", "indices de performance",
            "actif total par categorie de valeurs", "souscriptions et rachats par categorie opcvm")
FUND_NAMES = ("Actions", "Diversifiés", "Monétaire", "Obligations CT", "Obligations MLT", "Contractuel", "TOTAL")
INDEX_NAMES = FUND_NAMES[:5]
HOLDING_NAMES = (*WEEKLY_COMPONENTS, "VC Actions", "VC Obligations privées",
                 "VC Obligations émises ou garanties par l'état", "VNC Actions", "VNC Obligations privées",
                 "VNC Obligations émises ou garanties par l'état", "VNC Titres de créance négociables",
                 "VNC Titres d'OPCVM", "Actif total")
KEYS = {ASSETS: FUND_NAMES, INDICES: INDEX_NAMES, HOLDINGS: HOLDING_NAMES, FLOWS: FUND_NAMES}
VAR = ("variation hebdomadaire", "variation mensuelle", "variation annuelle")
HEADERS = {ASSETS: ("categorie", "nombre opcvm", "montant", "structure", *VAR),
           INDICES: ("categorie", "indices", *VAR),
           HOLDINGS: ("categorie", "montant", "structure", *VAR)}
BASE_PATTERN = re.compile(r"(?<!\d)(\d{2})[ _-]?(\d{2})[ _-]?(20\d{2})(?!\d)")


@dataclass
class WeeklyRelease:
    tables: dict
    audit: dict


def report_date(filename):
    dates = {date(int(y), int(m), int(d)).isoformat() for d, m, y in BASE_PATTERN.findall(Path(filename).stem)}
    if len(dates) != 1:
        raise ValueError("Attachment filename must contain one explicit report date.")
    return dates.pop()


def _grid(name, payload):
    _container_type(name, payload)
    if name.lower().endswith(".xls"):
        import xlrd

        book = xlrd.open_workbook(file_contents=payload, formatting_info=True)
        sheets = [sheet for sheet in book.sheets() if normalize(sheet.name) == "francais"]
        if len(sheets) != 1:
            raise ValueError("Expected one official French worksheet.")
        sheet = sheets[0]
        if sheet.nrows > 1500 or sheet.ncols > 80:
            raise ValueError("Unsupported worksheet dimensions.")
        def legacy_cell(cell):
            style = book.format_map[book.xf_list[cell.xf_index].format_key].format_str if cell.xf_index is not None else ""
            if cell.ctype == xlrd.XL_CELL_ERROR:
                return f"#XLS_ERROR_{cell.value}", style
            if cell.ctype == xlrd.XL_CELL_BOOLEAN:
                return bool(cell.value), style
            return cell.value, style

        return sheet.name, [[legacy_cell(cell) for cell in sheet.row(index)] for index in range(sheet.nrows)]
    with BytesIO(payload) as stream:
        book = read_xlsx(stream, data_only=True, read_only=True)
        try:
            names = [name for name in book.sheetnames if normalize(name) == "francais"]
            if len(names) != 1:
                raise ValueError("Expected one official French worksheet.")
            sheet = book[names[0]]
            if sheet.max_row > 1500 or sheet.max_column > 80:
                raise ValueError("Unsupported worksheet dimensions.")
            return sheet.title, [[(cell.value, getattr(cell, "number_format", "") or "") for cell in row] for row in sheet]
        finally:
            book.close()


def _text(value):
    return normalize(value) if isinstance(value, str) else ""


def _content(row):
    return [(index, cell) for index, cell in enumerate(row) if cell[0] is not None and str(cell[0]).strip()]


def _numeric(cell, percentage):
    value, style = cell
    if value is None or isinstance(value, str) and value.strip() in ("", "-", "–", "—"):
        return None
    if isinstance(value, bool):
        raise ValueError("Unexpected boolean financial value.")
    if isinstance(value, str):
        raw = re.sub(r"\s+", "", value).replace("−", "-")
        explicit_pct = raw.endswith("%")
        if explicit_pct and not percentage:
            raise ValueError("Unexpected percent unit on an amount.")
        value = raw.removesuffix("%").replace(",", ".")
    elif "%" in style:
        if not percentage:
            raise ValueError("Unexpected Excel percent unit on an amount.")
        value *= 100
    result = float(value)
    if not isfinite(result):
        raise ValueError("Non-finite numerical observation.")
    return result


def _category(value, sheet):
    label = _text(value)
    if sheet == INDICES:
        label = re.sub(r"(?:\s*[12])$", "", label)
    known = {_text(name): name for name in KEYS[sheet]}
    if label not in known:
        raise ValueError(f"Unexpected financial category in {sheet}: {value!r}")
    return known[label]


def _cell(row, col):
    return f"{get_column_letter(col + 1)}{row + 1}"


def normalize_release(name, payload):
    day = report_date(name)
    title, grid = _grid(name, payload)
    sections = {}
    for index, row in enumerate(grid):
        hits = {_text(cell[0]) for _, cell in _content(row)} & set(SECTIONS)
        for label in hits:
            if label in sections:
                raise ValueError("Repeated financial section.")
            sections[label] = index
        for _, cell in _content(row):
            if re.search(r"\b(?:mdh|kdh|millions? de dirhams|milliers? de dirhams|milliards? de dirhams)\b",
                         _text(cell[0])):
                raise ValueError("An explicit amount scale requires a verified conversion mapping.")
    positions = [sections.get(label, -1) for label in SECTIONS]
    if -1 in positions or positions != sorted(positions):
        raise ValueError("Expected the four official weekly sections in order.")
    values, sources = {}, []
    mapped_cells = set()
    for sheet, start, end in zip(FIELDS, positions, positions[1:] + [len(grid)], strict=True):
        rows = []
        data = [(index, _content(grid[index])) for index in range(start + 1, end)]
        header = [(index, cells) for index, cells in data
                  if cells and _text(cells[0][1][0]) == "categorie"]
        if len(header) != 1:
            raise ValueError("Missing or ambiguous category header.")
        header_index, cells = header[0]
        for index, fields in data:
            if index < header_index and fields and (
                len(fields) != 1 or _text(fields[0][1][0]) != "variation"
            ):
                raise ValueError("Unrecognized content before the financial category header.")

        def record(category, index, fields, original=None, redemption_line=None):
            item = dict(zip(PROVENANCE, (day, name, name, index + 1, category), strict=True))
            for field, (row_index, column, cell) in zip(FIELDS[sheet], fields):
                item[field] = _numeric(cell, field == SHARE or field.endswith("(%)"))
                reference = _cell(row_index, column)
                mapped_cells.add(reference)
                sources.append({"table": sheet, "category": category, "indicator": field, "cell": reference,
                                "value": item[field], "missing": item[field] is None})
            if original is not None:
                item["Catégorie source"] = original
            if redemption_line is not None:
                item["Ligne rachats"] = redemption_line
            rows.append(item)

        if sheet == FLOWS:
            headers = [(column, _category(cell[0], sheet)) for column, cell in cells[1:]]
            volumes = {_text(SUBS): None, _text(REDS): None}
            for index, fields in data:
                if index <= header_index or not fields:
                    continue
                token = _text(fields[0][1][0])
                if token not in volumes or volumes[token] is not None:
                    raise ValueError("Unrecognized or repeated flow row.")
                volumes[token] = index
                if set(dict(fields)) - {fields[0][0], *(column for column, _ in headers)}:
                    raise ValueError("Unmapped flow column.")
            if any(index is None for index in volumes.values()):
                raise ValueError("Missing flow observation row.")
            sub, red = (volumes[_text(key)] for key in (SUBS, REDS))
            for col, category in headers:
                record(category, sub, [(index, col, grid[index][col] if col < len(grid[index]) else (None, ""))
                                       for index in (sub, red)], redemption_line=red + 1)
        else:
            found = tuple(_text(cell[0]).removesuffix(" pourcentage") for _, cell in cells)
            if found != HEADERS[sheet]:
                raise ValueError(f"Unsupported financial column layout in {sheet}.")
            columns = [column for column, _ in cells]
            for index, fields in data:
                if index <= header_index or not fields:
                    continue
                first_col, first = fields[0]
                if sheet == INDICES and first_col == columns[0] and len(fields) == 1 and re.match(r"^[12] les indices\b", _text(first[0])):
                    continue
                if first_col != columns[0] and len(fields) == 1 and isinstance(first[0], str):
                    raise ValueError("Unexpected populated cell outside the financial columns.")
                category = _category(first[0], sheet)
                if set(dict(fields)) - set(columns):
                    raise ValueError("Unmapped financial column.")
                record(category, index, [(index, col, grid[index][col] if col < len(grid[index]) else (None, ""))
                                         for col in columns[1:]], original=first[0] if sheet == INDICES else None)
        values[sheet] = pd.DataFrame(rows, columns=[*PROVENANCE, *FIELDS[sheet]])
        values[sheet][DATE] = pd.to_datetime(values[sheet][DATE])
    audit = {"filename": name, "sha256": sha256(payload).hexdigest(), "report_date": day,
             "date_basis": "official attachment filename", "sheet": title,
             "raw_nonempty_cells": [{"cell": _cell(i, j), "value": str(cell[0]), "format": cell[1],
                                      "mapped_metric": _cell(i, j) in mapped_cells}
                                     for i, row in enumerate(grid) for j, cell in _content(row)],
             "measurements": sources, "checks": validate_release(values)}
    return WeeklyRelease(values, audit)


def validate_release(tables):
    checks = {}
    for sheet, categories in KEYS.items():
        frame = tables[sheet]
        if frame.empty or frame.duplicated(CATEGORY).any() or set(frame[CATEGORY]) != set(categories):
            raise ValueError(f"Unexpected or duplicate category rows in {sheet}.")
        checks[sheet] = len(frame)
    assets = tables[ASSETS].set_index(CATEGORY)
    holdings = tables[HOLDINGS].set_index(CATEGORY)
    flows = tables[FLOWS].set_index(CATEGORY)
    indices = tables[INDICES]["Indice"]
    if indices.isna().any() or (indices <= 0).any():
        raise ValueError("Indices require positive published values.")

    def reconcile(frame, parent, children, field, tolerance):
        total, amounts = frame.at[parent, field], frame.loc[list(children), field]
        if pd.isna(total) or total < 0 or amounts.isna().any() or (amounts < 0).any():
            raise ValueError(f"Missing or negative reconciliation input for {parent} / {field}.")
        if not isclose(fsum(amounts), total, rel_tol=0, abs_tol=tolerance):
            raise ValueError(f"Unreconciled {parent} / {field}.")

    for field, tolerance in ((AMOUNT, .05), (COUNT, 0), (SHARE, .01)):
        reconcile(assets, "TOTAL", FUND_NAMES[:-1], field, tolerance)
    if (assets[COUNT] % 1 != 0).any():
        raise ValueError("Fund counts must be integers.")
    for field, tolerance in ((AMOUNT, .05), (SHARE, .01)):
        reconcile(holdings, "Actif total", WEEKLY_COMPONENTS, field, tolerance)
    for field in (SUBS, REDS):
        reconcile(flows, "TOTAL", FUND_NAMES[:-1], field, .05)
    return checks
