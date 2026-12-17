"""Turns tables into CSV / XLSX / PDF bytes. Pure functions: nothing here reads the database."""

import csv
import datetime as dt
import io
from dataclasses import dataclass

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from src.core.artifacts.constants.default import REPORTS, TEXT

Cell = str | int | float


@dataclass(frozen=True)
class Section:
    """A titled table. A report is one or more sections."""

    title: str
    headers: tuple[str, ...]
    rows: list[list[Cell]]
    #: A line printed under the table on PDFs, such as the key to a grid of codes.
    note: str | None = None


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


def _is_number(cell: str) -> bool:
    """True for a plain number ("12", "-3.5", "1,250.000"), so its column is right-aligned. Pure."""
    # R07: technical - display alignment of generated report cells only, no business effect
    digits = cell.replace(TEXT.COMMA, TEXT.EMPTY).replace(TEXT.DOT, TEXT.EMPTY, 1).removeprefix(TEXT.DASH)
    return digits.isdigit()


def _natural_widths(data: list[list[str]], size: float) -> list[float]:
    """Each column's width at `size` with no wrapping: its widest cell plus padding. Pure."""
    pad = REPORTS.PDF_CELL_PAD + REPORTS.PDF_CELL_PAD
    font, bold = REPORTS.PDF_FONT, REPORTS.PDF_FONT_BOLD
    return [
        max(stringWidth(row[i], bold if r == 0 else font, size) for r, row in enumerate(data) if i < len(row)) + pad
        for i in range(len(data[0]))
    ]


def _fit(data: list[list[str]], room: float) -> tuple[float, list[float], bool]:
    """The largest font size at which the table fits `room`, its column widths, and whether cells must wrap.

    A table that is too wide even at the smallest size keeps that size and shares the room out in proportion,
    wrapping long text, so nothing is ever cut off at the page edge. Pure."""
    for size in REPORTS.PDF_FONT_SIZES:
        widths = _natural_widths(data, size)
        if sum(widths) <= room:
            return size, widths, False
    size = REPORTS.PDF_FONT_SIZES[-1]
    widths = _natural_widths(data, size)
    scale = room / sum(widths)
    return size, [w * scale for w in widths], True


def _page_decorations(heading: str | None, printed: str):
    """Draws the company name at the top and "Printed ... · Page n" at the foot of every page."""

    def draw(canvas, document) -> None:
        canvas.saveState()
        canvas.setFont(REPORTS.PDF_FONT, REPORTS.PDF_FOOTER_SIZE)
        canvas.setFillColor(colors.HexColor(REPORTS.PDF_MUTED_COLOR))
        width, _height = document.pagesize
        footer = REPORTS.PDF_FOOTER.format(printed=printed, page=document.page)
        canvas.drawRightString(width - document.rightMargin, REPORTS.PDF_FOOTER_Y, footer)
        if heading:
            canvas.drawString(document.leftMargin, REPORTS.PDF_FOOTER_Y, heading)
        canvas.restoreState()

    return draw


def to_pdf(sections: list[Section], heading: str | None = None) -> bytes:
    out = io.BytesIO()
    margin = REPORTS.PDF_MARGIN
    document = SimpleDocTemplate(
        out, pagesize=landscape(A4), leftMargin=margin, rightMargin=margin, topMargin=margin,
        bottomMargin=REPORTS.PDF_BOTTOM_MARGIN,
    )  # fmt: skip
    styles = getSampleStyleSheet()
    start, end, head = REPORTS.PDF_ALL_CELLS_START, REPORTS.PDF_ALL_CELLS_END, REPORTS.PDF_HEADER_ROW_END
    story: list = []
    if heading:
        story.append(Paragraph(_escape(heading), styles[REPORTS.PDF_COMPANY_STYLE]))
    for section in sections:
        story.append(Paragraph(_escape(section.title), styles[REPORTS.PDF_HEADING_STYLE]))
        data = [[str(h) for h in section.headers]] + [[str(cell) for cell in row] for row in section.rows]
        size, widths, wrap = _fit(data, document.width)
        commands = [
            (REPORTS.PDF_CMD_BACKGROUND, start, head, colors.HexColor(REPORTS.PDF_HEADER_COLOR)),
            (REPORTS.PDF_CMD_TEXTCOLOR, start, head, colors.white),
            (REPORTS.PDF_CMD_FONTNAME, start, head, REPORTS.PDF_FONT_BOLD),
            (REPORTS.PDF_CMD_FONTSIZE, start, end, size),
            (REPORTS.PDF_CMD_GRID, start, end, REPORTS.PDF_GRID_WIDTH, colors.lightgrey),
            (REPORTS.PDF_CMD_VALIGN, start, end, REPORTS.PDF_VALIGN_MIDDLE),
            (REPORTS.PDF_CMD_LEFTPADDING, start, end, REPORTS.PDF_CELL_PAD),
            (REPORTS.PDF_CMD_RIGHTPADDING, start, end, REPORTS.PDF_CELL_PAD),
        ]
        for column in range(len(data[0])):
            body = [row[column] for row in data[1:] if column < len(row) and row[column]]
            if body and all(_is_number(cell) for cell in body):
                commands.append((REPORTS.PDF_CMD_ALIGN, (column, 0), (column, -1), REPORTS.PDF_ALIGN_RIGHT))
        if wrap:
            cell_style = ParagraphStyle(
                REPORTS.PDF_CELL_STYLE, fontName=REPORTS.PDF_FONT, fontSize=size, leading=size + 1
            )
            data = [data[0]] + [[Paragraph(_escape(cell), cell_style) for cell in row] for row in data[1:]]
        table = Table(data, colWidths=widths, repeatRows=1, hAlign=REPORTS.PDF_ALIGN_LEFT)
        table.setStyle(TableStyle(commands))
        story.append(table)
        if section.note:
            story.append(Paragraph(_escape(section.note), styles[REPORTS.PDF_NOTE_STYLE]))
        story.append(Spacer(1, margin))
    decorate = _page_decorations(heading, dt.datetime.now().strftime(REPORTS.PDF_PRINTED_FORMAT))
    document.build(story, onFirstPage=decorate, onLaterPages=decorate)
    return out.getvalue()


def render(fmt: str, sections: list[Section], heading: str | None = None) -> bytes:
    """`heading` (the company name) is printed on PDFs only."""
    if fmt == REPORTS.CSV:
        return to_csv(sections)
    if fmt == REPORTS.PDF:
        return to_pdf(sections, heading)
    return to_xlsx(sections)
