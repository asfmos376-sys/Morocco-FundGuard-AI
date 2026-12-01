"""Shared report views and locally rendered PDF, CSV and JSON exports."""
from collections import defaultdict
from dataclasses import asdict
from datetime import date
from html import escape
from io import BytesIO, StringIO
import csv
import json

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.graphics.shapes import Drawing, Line, PolyLine, String
from reportlab.platypus import LongTable, PageBreak, Paragraph, SimpleDocTemplate, Spacer, TableStyle

from src.financial_report import KINDS, METHODOLOGY, QUESTIONS, SECTIONS, phrase, validate_report

HEADINGS = {
    "title": ("Financial report", "Rapport financier"),
    "summary": ("Executive summary", "Synthèse"),
    "coverage": ("Actual data coverage", "Couverture effective des données"),
    "questions": ("Investigation questions", "Questions à approfondir"),
    "method": ("Methodology and model configuration", "Méthodologie et configuration des modèles"),
    "limits": ("Limitations", "Limites"),
    "sources": ("Source references", "Références des sources"),
    "empty": ("No validated results for this section.", "Aucun résultat validé pour cette section."),
    "excerpt": ("Selected rows shown. The CSV and JSON contain the full results.",
                "Extrait du tableau. Les fichiers CSV et JSON contiennent les résultats complets."),
    "ai": ("AI-assisted selection of verified statements", "Sélection des énoncés vérifiés assistée par IA"),
    "local": ("Deterministic narrative", "Narration déterministe"),
    "period": ("Reporting period", "Période de référence"),
    "date": ("Generated", "Date de génération"),
    "categories": ("Categories", "Catégories"),
    "weekly": ("Weekly consolidated reports", "Rapports hebdomadaires consolidés"),
    "monthly": ("Monthly balance sheets", "Bilans mensuels"),
    "chart": ("Observations from the reporting series", "Observations issues des séries de référence"),
}
TABLE_FIELDS = {
    "series": ("date", "category", "value", "unit"),
    "growth": ("start_date", "end_date", "category", "value", "unit"),
    "comparison": ("date", "category", "value", "unit"),
    "exposure": ("date", "category", "component", "value", "unit"),
    "signals": ("date", "category", "classification", "max_robust_z", "isolation_tail"),
    "agreement": ("category", "jointly_scored", "both_signals", "statistical_only", "isolation_only"),
    "features": ("date", "feature", "value", "prior_median", "robust_z", "unit"),
    "flows": ("date", "category", "subscriptions", "redemptions", "value", "unit"),
    "stress": ("financial_indicator", "shock_percentage", "before", "change", "after", "unit"),
}


COLUMN_LABELS = {
    "date": ("Date", "Date"), "category": ("Category", "Catégorie"),
    "value": ("Value", "Valeur"), "unit": ("Unit", "Unité"),
    "first_report": ("First report", "Premier rapport"), "last_report": ("Last report", "Dernier rapport"),
    "usable_observations": ("Usable reports", "Rapports exploitables"),
    "missing_values": ("Missing values", "Valeurs manquantes"),
    "start_date": ("Start date", "Date de début"), "end_date": ("End date", "Date de fin"),
    "component": ("Component", "Composante"), "classification": ("Classification", "Classification"),
    "max_robust_z": ("Max robust Z", "Z robuste max"), "isolation_tail": ("Isolation tail rank", "Rang Isolation Forest"),
    "jointly_scored": ("Jointly scored", "Évalués ensemble"), "both_signals": ("Both flagged", "Deux signaux"),
    "statistical_only": ("Statistical only", "Statistique seul"), "isolation_only": ("Isolation only", "Isolement seul"),
    "feature": ("Feature", "Caractéristique"), "prior_median": ("Archive median", "Médiane d’archive"),
    "robust_z": ("Robust Z", "Z robuste"), "financial_indicator": ("Exposure", "Exposition"),
    "shock_percentage": ("Shock (%)", "Choc (%)"), "before": ("Before", "Avant"),
    "change": ("Change", "Variation"), "after": ("After", "Après"),
    "portfolio_before": ("Portfolio before", "Portefeuille avant"),
    "portfolio_after": ("Portfolio after", "Portefeuille après"),
    "cash_outflow": ("Cash demand", "Besoin de liquidités"),
    "subscriptions": ("Subscriptions", "Souscriptions"), "redemptions": ("Redemptions", "Rachats"),
    "gross_portfolio_impact": ("Gross asset impact", "Effet sur les actifs bruts"),
}


def label(report, key):
    return phrase(HEADINGS[key], report.config.language)


def evidence_json(report):
    validate_report(report)
    data = asdict(report) | {"source_index": report.source_files()}
    return json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2).encode("utf-8")


def _csv_cell(value):
    if isinstance(value, (list, tuple, dict)):
        return json.dumps(value, ensure_ascii=False, allow_nan=False)
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def financial_csv(report):
    validate_report(report)
    records = [
        {"evidence_id": evidence_id, "section": entry["section"], "kind": entry["kind"], "tool": entry["tool"]}
        | {key: value for key, value in row.items() if key != "sources"}
        for evidence_id, entry in report.evidence.items() for row in entry["rows"]
    ]
    columns = list(dict.fromkeys(key for row in records for key in row)) or ["evidence_id", "row_id"]
    stream = StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=columns)
    writer.writeheader()
    writer.writerows({key: _csv_cell(value) for key, value in row.items()} for row in records)
    return stream.getvalue().encode("utf-8-sig")


def chart_series(report, section):
    if section not in ("market", "trends"):
        return []
    return [
        (evidence_id, entry["rows"][0]["category"], entry["rows"][0]["unit"], entry["rows"])
        for evidence_id, entry in report.evidence.items()
        if entry["section"] == section and entry["role"] == "series" and entry["rows"]
        and any(row["value"] is not None for row in entry["rows"])
    ]


def _format(value):
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:,.4g}" if 0 < abs(value) < .01 else f"{value:,.2f}"
    return str(value)


def _drawing(series, width):
    """Draw from source points on a separate page-safe scale per series."""
    evidence_id, name, unit, rows = series
    data = [row["value"] for row in rows if row["value"] is not None]
    low, high = min(data), max(data)
    drawing = Drawing(width, 124)
    drawing.add(String(0, 111, f"{name}  |  {evidence_id}  |  {unit}", fontSize=9))
    left, right, bottom, top = 87, width - 15, 27, 94
    for y, value in ((bottom, low), (top, high)):
        drawing.add(Line(left, y, right, y, strokeColor=colors.HexColor("#D5DEE6")))
        drawing.add(String(left - 5, y - 2, _format(value), textAnchor="end", fontSize=8))
    first = date.fromisoformat(rows[0]["date"])
    span = max(1, (date.fromisoformat(rows[-1]["date"]) - first).days)
    segments, run = [], []
    for row in rows:
        value = row["value"]
        if value is None:
            if run:
                segments.append(run)
                run = []
        else:
            offset = (date.fromisoformat(row["date"]) - first).days
            x = left + (right - left) * offset / span
            y = (top + bottom) / 2 if high == low else bottom + (top - bottom) * (value - low) / (high - low)
            run.append((x, y))
    if run:
        segments.append(run)
    for segment in segments:
        points = [coordinate for point in segment for coordinate in point]
        if len(segment) == 1:
            x, y = segment[0]
            points += [x + 1, y]
        drawing.add(PolyLine(points, strokeColor=colors.HexColor("#12655E"), strokeWidth=1.6))
    drawing.add(String(left, 10, rows[0]["date"], fontSize=8))
    if rows[-1]["date"] != rows[0]["date"]:
        drawing.add(String(right, 10, rows[-1]["date"], textAnchor="end", fontSize=8))
    return drawing


def _pdf_rows(entry):
    rows = entry["rows"]
    if entry["role"] == "signals":
        flagged = [row for row in rows if row["classification"] not in ("neither", "unscored", "partial_no_signal")]
        return (flagged or rows)[-8:]
    return rows[-8:] if entry["role"] in ("series", "flows") else rows[:8]


def report_pdf(report):
    validate_report(report)
    stream = BytesIO()
    title = label(report, "title")
    doc = SimpleDocTemplate(stream, pagesize=A4, topMargin=54, bottomMargin=50,
                            leftMargin=48, rightMargin=48, title=title, author="Morocco FundGuard AI",
                            pageCompression=0)
    ink = colors.HexColor("#142D41")
    teal = colors.HexColor("#12655E")
    body = ParagraphStyle("body", fontName="Helvetica", fontSize=10, leading=15, textColor=ink)
    heading = ParagraphStyle("heading", parent=body, fontName="Helvetica-Bold", fontSize=17,
                             spaceBefore=15, spaceAfter=8, leading=21, keepWithNext=True)
    small = ParagraphStyle("small", parent=body, fontSize=8, leading=11, spaceAfter=4,
                           splitLongWords=True, alignment=TA_LEFT)
    cover = ParagraphStyle("cover", parent=heading, fontSize=32, leading=36)
    story = []

    def paragraph(text, style=body):
        story.append(Paragraph(escape(str(text)), style))

    def table(columns, rows):
        headers = [phrase(COLUMN_LABELS[key], report.config.language) for key in columns]
        if columns == TABLE_FIELDS["flows"]:
            headers[4] = phrase(("Net flows", "Flux nets"), report.config.language)
        values = [headers, *rows]
        grid = LongTable([[Paragraph(escape(_format(value)), small) for value in row] for row in values],
                         colWidths=[doc.width / len(columns)] * len(columns), repeatRows=1)
        grid.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#D9EBE9")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F0F4F7")]),
            ("LINEBELOW", (0, 0), (-1, 0), .8, teal),
        ]))
        story.extend([grid, Spacer(1, 9)])

    story.append(Spacer(1, 135))
    paragraph("MOROCCO FUNDGUARD AI", small)
    paragraph(title, cover)
    story.append(Spacer(1, 24))
    paragraph(label(report, report.config.frequency), heading)
    paragraph(f"{label(report, 'period')}  {report.config.start_date} — {report.config.end_date}")
    paragraph(f"{label(report, 'date')}  {report.generated_date}")
    paragraph(f"{label(report, 'categories')}  {', '.join(report.config.categories)}")
    story.append(PageBreak())

    paragraph(label(report, "summary"), heading)
    paragraph(label(report, "ai" if report.model["narrative"] == "gemini_validated" else "local"), small)
    if not report.claims:
        paragraph(label(report, "empty"))
    for claim in report.claims:
        paragraph(f"{phrase(KINDS[claim['kind']], report.config.language)}  ·  "
                  f"{claim['text']}  [{', '.join(claim['evidence_ids'])}]")
    paragraph(label(report, "coverage"), heading)
    fields = ("category", "first_report", "last_report", "usable_observations", "missing_values")
    table(fields, [[row[key] for key in fields] for row in report.coverage])

    entries = defaultdict(list)
    for evidence_id, entry in report.evidence.items():
        entries[entry["section"]].append((evidence_id, entry))
    for section in report.config.sections:
        paragraph(phrase(SECTIONS[section], report.config.language), heading)
        for note in (item["text"] for item in report.limitations if item["section"] == section):
            paragraph(note)
        if not entries[section]:
            paragraph(label(report, "empty"))
        for series in chart_series(report, section):
            story.append(_drawing(series, doc.width))
        for evidence_id, entry in entries[section]:
            if not entry["rows"]:
                continue
            paragraph(f"{evidence_id}  ·  {phrase(KINDS[entry['kind']], report.config.language)}  ·  {entry['tool']}", small)
            selected = _pdf_rows(entry)
            fields = TABLE_FIELDS[entry["role"]]
            table(fields, [[row.get(key) for key in fields] for row in selected])
            if len(selected) < len(entry["rows"]):
                paragraph(label(report, "excerpt"), small)
            if entry["role"] == "stress":
                row = entry["rows"][0]
                measures = ("portfolio_before", "portfolio_after",
                            "cash_outflow" if row["shock_type"] == "redemption" else "gross_portfolio_impact")
                table(measures, [[row.get(key) for key in measures]])
    paragraph(label(report, "questions"), heading)
    for entry in QUESTIONS:
        paragraph(phrase(entry, report.config.language))
    paragraph(label(report, "method"), heading)
    for entry in METHODOLOGY:
        paragraph(phrase(entry, report.config.language))
    paragraph(json.dumps(report.model, ensure_ascii=False), small)
    paragraph(label(report, "limits"), heading)
    for note in dict.fromkeys(item["text"] for item in report.limitations):
        paragraph(note)
    paragraph(label(report, "sources"), heading)
    for name, ids in report.source_files().items():
        paragraph(f"{name}  [{', '.join(ids)}]", small)

    def decorate(canvas, template):
        width, height = A4
        canvas.setFillColor(teal)
        canvas.rect(0, height - 11, width, 11, fill=1, stroke=0)
        canvas.setFillColor(ink)
        canvas.setFont("Helvetica", 8)
        canvas.drawString(template.leftMargin, 29, "MOROCCO FUNDGUARD AI")
        canvas.drawRightString(width - template.rightMargin, 29, str(template.page))

    doc.build(story, onFirstPage=decorate, onLaterPages=decorate)
    return stream.getvalue()
