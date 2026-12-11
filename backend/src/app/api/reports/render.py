"""Turns tables into CSV / XLSX / PDF bytes. Pure functions: nothing here reads the database."""

import csv
import io
from dataclasses import dataclass

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from src.core.artifacts.constants.default import REPORTS, TEXT

Cell = str | int | float


@dataclass(frozen=True)
class Section:
    """A titled table. A report is one or more sections."""

    title: str
    headers: tuple[str, ...]
    rows: list[list[Cell]]


def _safe(row: list[Cell]) -> list[Cell]:
    """Spreadsheet formula-injection guard: text starting with = + - @ is prefixed with a quote."""
    return [TEXT.QUOTE + c if isinstance(c, str) and c[:1] in REPORTS.FORMULA_STARTS else c for c in row]


def to_csv(sections: list[Section]) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out)
    for section in sections:
        writer.writerow([section.title])
        writer.writerow(section.headers)
        writer.writerows(_safe(row) for row in section.rows)
        writer.writerow([])
    return out.getvalue().encode(REPORTS.CSV_ENCODING)


def _sheet_name(title: str, index: int, used: set[str]) -> str:
    name = (title or REPORTS.SHEET_TITLE)[: REPORTS.SHEET_NAME_MAX]
    for bad in REPORTS.SHEET_BAD_CHARS:
        name = name.replace(bad, TEXT.SPACE)
    if name in used:
        room = REPORTS.SHEET_NAME_MAX - REPORTS.SHEET_SUFFIX_ROOM
        name = REPORTS.SHEET_INDEXED.format(name=name[:room], index=index)
    used.add(name)
    return name


def to_xlsx(sections: list[Section]) -> bytes:
    workbook = Workbook()
    workbook.remove(workbook.active)
    used: set[str] = set()
    for index, section in enumerate(sections):
        sheet = workbook.create_sheet(_sheet_name(section.title, index, used))
        sheet.append(list(section.headers))
        for cell in sheet[1]:
            cell.font = Font(bold=True, color=REPORTS.XLSX_HEADER_FONT)
            cell.fill = PatternFill(REPORTS.XLSX_FILL, fgColor=REPORTS.XLSX_HEADER_FILL)
        for row in section.rows:
            sheet.append(_safe(row))
        for position, header in enumerate(section.headers, start=1):
            widest = max([len(str(header))] + [len(str(r[position - 1])) for r in section.rows if position <= len(r)])
            width = min(widest + REPORTS.XLSX_COLUMN_PADDING, REPORTS.XLSX_COLUMN_MAX)
            sheet.column_dimensions[get_column_letter(position)].width = width
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


def _escape(text: str) -> str:
    for raw, escaped in REPORTS.PDF_ESCAPES:
        text = text.replace(raw, escaped)
    return text


def to_pdf(sections: list[Section]) -> bytes:
    out = io.BytesIO()
    margin = REPORTS.PDF_MARGIN
    document = SimpleDocTemplate(
        out, pagesize=landscape(A4), leftMargin=margin, rightMargin=margin, topMargin=margin, bottomMargin=margin
    )
    styles = getSampleStyleSheet()
    start, end, head = REPORTS.PDF_ALL_CELLS_START, REPORTS.PDF_ALL_CELLS_END, REPORTS.PDF_HEADER_ROW_END
    story: list = []
    for section in sections:
        story.append(Paragraph(_escape(section.title), styles[REPORTS.PDF_HEADING_STYLE]))
        data = [list(section.headers)] + [[str(cell) for cell in row] for row in section.rows]
        table = Table(data, repeatRows=1)
        table.setStyle(
            TableStyle(
                [
                    (REPORTS.PDF_CMD_BACKGROUND, start, head, colors.HexColor(REPORTS.PDF_HEADER_COLOR)),
                    (REPORTS.PDF_CMD_TEXTCOLOR, start, head, colors.white),
                    (REPORTS.PDF_CMD_FONTSIZE, start, end, REPORTS.PDF_FONT_SIZE),
                    (REPORTS.PDF_CMD_GRID, start, end, REPORTS.PDF_GRID_WIDTH, colors.lightgrey),
                ]
            )
        )
        story.extend([table, Spacer(1, margin)])
    document.build(story)
    return out.getvalue()


def render(fmt: str, sections: list[Section]) -> bytes:
    if fmt == REPORTS.CSV:
        return to_csv(sections)
    if fmt == REPORTS.PDF:
        return to_pdf(sections)
    return to_xlsx(sections)
