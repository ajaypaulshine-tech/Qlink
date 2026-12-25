"""Printing (ACCOUNTS_API 11): `GET /print/{docType}/{id}?format=pdf` as an A4 PDF built with reportlab.

Customer documents are built from the printable fields only: no unit cost, estimated cost or margin ever reaches
this module's output; delivery notes carry no prices or totals. Cancelled documents get a CANCELLED watermark.
Item lines show the Arabic name too (shaped by src/core/lib/arabic.py); without an Arabic font it is left out."""

import io
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from fastapi import Response
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from src.app.api.accounts.access import Books
from src.core.artifacts.constants.default import ACC_PRINT, ACCOUNTS, COL, REPORTS
from src.core.exceptions import BadRequestError, NotFoundError
from src.core.lib import arabic, query
from src.core.utils.metering import Meter
from src.db.models import accounts as m_
from src.db.models.accounts import AccAccount, AccCustomer, AccJournalEntry, AccJournalLine, AccVendor
from src.db.models.company import Company


@dataclass
class Sheet:
    """Everything one printed document shows."""

    title: str
    number: str
    status: str
    info: list[tuple[str, str]] = field(default_factory=list)
    headers: tuple[str, ...] = ()
    rows: list[list[str]] = field(default_factory=list)
    totals: list[tuple[str, Decimal]] = field(default_factory=list)
    notes: str | None = None


@dataclass(frozen=True)
class Spec:
    """How to read one document type: its header model, line model and the cells to print."""

    header: type[query.Entity]
    title: str
    lines: type[query.Entity] | None
    line_fk: str | None
    party: type[query.Entity] | None
    party_label: str
    columns: tuple[str, ...]
    cells: Callable[[Any], list[str]]
    info: Callable[[Any], list[tuple[str, str]]]
    total: str | None = ACC_PRINT.LABEL_TOTAL
    kind: str | None = None


def _priced(line: Any) -> list[str]:
    return [
        line.item_code,
        line.name_en,
        line.name_ar,
        line.uom,
        str(line.qty.normalize()),
        str(line.rate),
        str(line.amount),
    ]


def _unpriced(line: Any) -> list[str]:
    return [line.item_code, line.name_en, line.name_ar, line.uom, str(line.qty.normalize())]


def _adjusted(line: Any) -> list[str]:
    return [
        line.item_code,
        line.name_en,
        line.name_ar,
        line.uom,
        str(line.qty.normalize()),
        str(line.unit_cost),
        str(line.value),
    ]


def _dated(label: str, value: Any) -> tuple[str, str]:
    return (label, ACC_PRINT.BLANK if value is None else str(value))


SPECS: dict[str, Spec] = {
    ACC_PRINT.QUOTATION: Spec(
        m_.AccQuotation,
        ACC_PRINT.TITLE_QUOTATION,
        m_.AccQuotationLine,
        COL.QUOTATION_ID,
        AccCustomer,
        ACC_PRINT.LABEL_CUSTOMER,
        ACC_PRINT.COLS_PRICED,
        _priced,
        lambda d: [
            _dated(ACC_PRINT.LABEL_DATE, d.doc_date),
            _dated(ACC_PRINT.LABEL_VALID_UNTIL, d.valid_until),
            _dated(ACC_PRINT.LABEL_REFERENCE, d.reference),
        ],
    ),
    ACC_PRINT.INVOICE: Spec(
        m_.AccSalesInvoice,
        ACC_PRINT.TITLE_INVOICE,
        m_.AccSalesInvoiceLine,
        COL.SALES_INVOICE_ID,
        AccCustomer,
        ACC_PRINT.LABEL_CUSTOMER,
        ACC_PRINT.COLS_PRICED,
        _priced,
        lambda d: [
            _dated(ACC_PRINT.LABEL_DATE, d.doc_date),
            _dated(ACC_PRINT.LABEL_DUE, d.due_date),
            _dated(ACC_PRINT.LABEL_REFERENCE, d.reference),
        ],
    ),
    ACC_PRINT.DELIVERY_NOTE: Spec(
        m_.AccDeliveryNote,
        ACC_PRINT.TITLE_DELIVERY_NOTE,
        m_.AccDeliveryNoteLine,
        COL.DELIVERY_NOTE_ID,
        AccCustomer,
        ACC_PRINT.LABEL_CUSTOMER,
        ACC_PRINT.COLS_UNPRICED,
        _unpriced,
        lambda d: [_dated(ACC_PRINT.LABEL_DATE, d.doc_date), _dated(ACC_PRINT.LABEL_ADDRESS, d.delivery_address)],
        total=None,
    ),
    ACC_PRINT.CREDIT_NOTE: Spec(
        m_.AccCreditNote,
        ACC_PRINT.TITLE_CREDIT_NOTE,
        m_.AccCreditNoteLine,
        COL.CREDIT_NOTE_ID,
        AccCustomer,
        ACC_PRINT.LABEL_CUSTOMER,
        ACC_PRINT.COLS_PRICED,
        _priced,
        lambda d: [_dated(ACC_PRINT.LABEL_DATE, d.doc_date), _dated(ACC_PRINT.LABEL_REFERENCE, d.reference)],
    ),
    ACC_PRINT.RECEIPT: Spec(
        m_.AccReceipt,
        ACC_PRINT.TITLE_RECEIPT,
        None,
        None,
        AccCustomer,
        ACC_PRINT.LABEL_CUSTOMER,
        (),
        _unpriced,
        lambda d: [
            _dated(ACC_PRINT.LABEL_DATE, d.doc_date),
            _dated(ACC_PRINT.LABEL_METHOD, d.method),
            _dated(ACC_PRINT.LABEL_REFERENCE, d.reference),
        ],
    ),
    ACC_PRINT.VENDOR_PAYMENT: Spec(
        m_.AccVendorPayment,
        ACC_PRINT.TITLE_VENDOR_PAYMENT,
        None,
        None,
        AccVendor,
        ACC_PRINT.LABEL_VENDOR,
        (),
        _unpriced,
        lambda d: [
            _dated(ACC_PRINT.LABEL_DATE, d.doc_date),
            _dated(ACC_PRINT.LABEL_METHOD, d.method),
            _dated(ACC_PRINT.LABEL_REFERENCE, d.reference),
        ],
    ),
    ACC_PRINT.BILL: Spec(
        m_.AccPurchaseBill,
        ACC_PRINT.TITLE_BILL,
        m_.AccPurchaseBillLine,
        COL.PURCHASE_BILL_ID,
        AccVendor,
        ACC_PRINT.LABEL_VENDOR,
        ACC_PRINT.COLS_PRICED,
        _priced,
        lambda d: [
            _dated(ACC_PRINT.LABEL_DATE, d.doc_date),
            _dated(ACC_PRINT.LABEL_DUE, d.due_date),
            _dated(ACC_PRINT.LABEL_VENDOR_REF, d.vendor_ref),
        ],
    ),
    ACC_PRINT.JOURNAL: Spec(
        m_.AccVoucher,
        ACC_PRINT.TITLE_JOURNAL,
        None,
        None,
        None,
        ACC_PRINT.BLANK,
        ACC_PRINT.COLS_JOURNAL,
        _unpriced,
        lambda d: [_dated(ACC_PRINT.LABEL_DATE, d.doc_date), _dated(ACC_PRINT.LABEL_REFERENCE, d.reference)],
        kind=ACCOUNTS.JOURNAL,
    ),
    ACC_PRINT.CONTRA: Spec(
        m_.AccVoucher,
        ACC_PRINT.TITLE_CONTRA,
        None,
        None,
        None,
        ACC_PRINT.BLANK,
        ACC_PRINT.COLS_JOURNAL,
        _unpriced,
        lambda d: [_dated(ACC_PRINT.LABEL_DATE, d.doc_date), _dated(ACC_PRINT.LABEL_REFERENCE, d.reference)],
        kind=ACCOUNTS.CONTRA,
    ),
    ACC_PRINT.STOCK_ADJUSTMENT: Spec(
        m_.AccStockAdjustment,
        ACC_PRINT.TITLE_ADJUSTMENT,
        m_.AccStockAdjustmentLine,
        COL.STOCK_ADJUSTMENT_ID,
        None,
        ACC_PRINT.BLANK,
        ACC_PRINT.COLS_PRICED,
        _adjusted,
        lambda d: [_dated(ACC_PRINT.LABEL_DATE, d.doc_date), _dated(ACC_PRINT.LABEL_REASON, d.reason)],
    ),
}


async def _voucher_rows(books: Books, voucher: Any) -> list[list[str]]:
    """Journal / contra lines come from the voucher's posted (non-reversal) entry."""
    entries = await query.fetch_all(
        AccJournalEntry,
        [
            query.eq(COL.COMPANY_ID, books.company_id),
            query.eq(COL.SOURCE_ID, voucher.id),
            query.is_null(COL.REVERSAL_OF),
        ],
    )
    lines = (
        await query.fetch_all(
            AccJournalLine, [query.in_(COL.ENTRY_ID, [e.id for e in entries])], order_by=[(COL.LINE_NO, False)]
        )
        if entries
        else []
    )
    names = {a.id: a for a in await query.fetch_all(AccAccount, [query.eq(COL.COMPANY_ID, books.company_id)])}
    return [
        [names[x.account_id].code, names[x.account_id].name, x.memo or ACC_PRINT.BLANK, str(x.debit), str(x.credit)]
        for x in lines
    ]


async def build_sheet(books: Books, doc_type: str, doc_id: str) -> Sheet:
    """Reads one document of the caller's company into a printable sheet."""
    m = Meter(ACC_PRINT.METER_BUILD)
    try:
        spec = SPECS.get(doc_type)
        if spec is None:
            raise BadRequestError(ACC_PRINT.MSG_UNKNOWN_TYPE)
        doc = await query.fetch_one(spec.header, [query.eq(COL.COMPANY_ID, books.company_id), query.eq(COL.ID, doc_id)])
        if doc is None or (spec.kind is not None and doc.kind != spec.kind):
            raise NotFoundError(ACC_PRINT.MSG_NOT_FOUND)
        proforma = getattr(doc, COL.IS_PROFORMA, False)
        sheet = Sheet(
            title=ACC_PRINT.TITLE_PROFORMA if proforma else spec.title,
            number=(doc.proforma_number if proforma else getattr(doc, COL.NUMBER, None)) or ACC_PRINT.BLANK,
            status=getattr(doc, COL.STATUS, ACC_PRINT.BLANK), info=spec.info(doc),
        )  # fmt: skip
        if spec.party is not None:
            party_id = getattr(doc, COL.CUSTOMER_ID, None) or getattr(doc, COL.VENDOR_ID, None)
            party = await query.fetch_one(
                spec.party, [query.eq(COL.COMPANY_ID, books.company_id), query.eq(COL.ID, party_id)]
            )
            if party is not None:
                sheet.info.insert(0, (spec.party_label, ACC_PRINT.PARTY.format(code=party.code, name=party.name)))
        sheet.headers = spec.columns
        if spec.lines is not None and spec.line_fk is not None:
            lines = await query.fetch_all(spec.lines, [query.eq(spec.line_fk, doc.id)], order_by=[(COL.LINE_NO, False)])
            sheet.rows = [spec.cells(x) for x in lines]
        elif spec.kind is not None:
            sheet.rows = await _voucher_rows(books, doc)
        total = getattr(doc, COL.TOTAL, None)
        if total is None:
            total = getattr(doc, COL.AMOUNT, None)
        if spec.total and total is not None:
            sheet.totals.append((spec.total, total))
        sheet.notes = getattr(doc, COL.NOTES, None) or getattr(doc, COL.NARRATION, None)
        return sheet
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def _watermark(canvas: Canvas, _doc: Any) -> None:
    """CANCELLED across the page. Pure drawing."""
    canvas.saveState()
    canvas.setFont(ACC_PRINT.FONT_BOLD, ACC_PRINT.WATERMARK_SIZE)
    canvas.setFillColor(colors.Color(1, 0, 0, alpha=ACC_PRINT.WATERMARK_ALPHA))
    canvas.translate(A4[0] / ACC_PRINT.HALF, A4[1] / ACC_PRINT.HALF)
    canvas.rotate(ACC_PRINT.WATERMARK_ANGLE)
    canvas.drawCentredString(0, 0, ACC_PRINT.WATERMARK_TEXT)
    canvas.restoreState()


def render_pdf(company: Company | None, sheet: Sheet) -> bytes:
    """The sheet as an A4 PDF. Pure."""
    out = io.BytesIO()
    margin = ACC_PRINT.MARGIN
    document = SimpleDocTemplate(
        out, pagesize=A4, leftMargin=margin, rightMargin=margin, topMargin=margin, bottomMargin=margin
    )
    styles = getSampleStyleSheet()
    story: list[Any] = []
    if company is not None:
        story.append(Paragraph(company.name, styles[ACC_PRINT.STYLE_TITLE]))
        details = ACC_PRINT.COMMA.join(x for x in (company.address, company.city, company.phone, company.email) if x)
        if details:
            story.append(Paragraph(details, styles[ACC_PRINT.STYLE_BODY]))
    story.append(Spacer(1, margin))
    story.append(
        Paragraph(ACC_PRINT.HEADING.format(title=sheet.title, number=sheet.number), styles[ACC_PRINT.STYLE_HEADING])
    )
    for label, value in sheet.info:
        story.append(
            Paragraph(
                ACC_PRINT.INFO_LINE.format(label=label, value=value or ACC_PRINT.BLANK), styles[ACC_PRINT.STYLE_BODY]
            )
        )
    story.append(Spacer(1, margin))
    if sheet.rows:
        headers, rows = _with_arabic(list(sheet.headers), sheet.rows, styles)
        table = Table([headers, *rows], repeatRows=1)
        table.setStyle(
            TableStyle(
                [
                    (ACC_PRINT.CMD_BACKGROUND, (0, 0), (-1, 0), colors.HexColor(ACC_PRINT.HEADER_COLOR)),
                    (ACC_PRINT.CMD_TEXTCOLOR, (0, 0), (-1, 0), colors.white),
                    (ACC_PRINT.CMD_FONTSIZE, (0, 0), (-1, -1), ACC_PRINT.FONT_SIZE),
                    (ACC_PRINT.CMD_GRID, (0, 0), (-1, -1), ACC_PRINT.GRID_WIDTH, colors.lightgrey),
                ]
            )
        )
        story.append(table)
    for label, amount in sheet.totals:
        story.append(
            Paragraph(ACC_PRINT.TOTAL_LINE.format(label=label, amount=amount), styles[ACC_PRINT.STYLE_HEADING])
        )
    if sheet.notes:
        story.append(Spacer(1, margin))
        story.append(Paragraph(sheet.notes, styles[ACC_PRINT.STYLE_BODY]))
    cancelled = sheet.status == ACCOUNTS.CANCELLED
    document.build(
        story, onFirstPage=_watermark if cancelled else _blank, onLaterPages=_watermark if cancelled else _blank
    )
    return out.getvalue()


def _with_arabic(headers: list[str], rows: list[list[str]], styles: Any) -> tuple[list[str], list[Any]]:
    """Renders the Arabic-name column with the Arabic font, or drops it when no such font is available."""
    if ACC_PRINT.COL_NAME_AR not in headers:
        return headers, rows
    at = headers.index(ACC_PRINT.COL_NAME_AR)
    font = arabic.font_name()
    if font is None:
        return [h for i, h in enumerate(headers) if i != at], [[c for i, c in enumerate(r) if i != at] for r in rows]
    style = ParagraphStyle(
        ACC_PRINT.STYLE_ARABIC,
        parent=styles[ACC_PRINT.STYLE_BODY],
        fontName=font,
        fontSize=ACC_PRINT.FONT_SIZE,
        alignment=TA_RIGHT,
    )
    shaped = [[Paragraph(arabic.shape(c), style) if i == at else c for i, c in enumerate(r)] for r in rows]
    return headers, shaped


def _blank(_canvas: Canvas, _doc: Any) -> None:
    """No page decoration. Pure."""
    return None


async def print_document(books: Books, doc_type: str, doc_id: str, fmt: str) -> Response:
    m = Meter(ACC_PRINT.METER_PRINT)
    try:
        if (fmt or ACC_PRINT.FORMAT_PDF).lower() != ACC_PRINT.FORMAT_PDF:
            raise BadRequestError(ACC_PRINT.MSG_BAD_FORMAT)
        sheet = await build_sheet(books, doc_type, doc_id)
        company = await query.fetch_one(Company, [query.eq(COL.ID, books.company_id)])
        filename = ACC_PRINT.FILE_NAME.format(number=sheet.number or doc_id)
        return Response(
            content=render_pdf(company, sheet), media_type=REPORTS.MEDIA_TYPES[REPORTS.PDF],
            headers={REPORTS.HEADER_DISPOSITION: REPORTS.DISPOSITION.format(name=filename)},
        )  # fmt: skip
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
