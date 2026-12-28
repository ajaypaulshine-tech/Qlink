"""Quotations (ACCOUNTS_API 6.4). Numbered when saved; they never post to the ledger. Mirrors the mock's
`quotationService`."""

import datetime as dt

from src.app.api.accounts import engine
from src.app.api.accounts.access import Books
from src.app.api.accounts.fx import documents as fxdocs
from src.app.api.accounts.sales import common, invoice_service
from src.app.api.accounts.sales import schemas as s
from src.core.artifacts.constants.default import ACC_SALES, ACCOUNTS, ACTION, COL, IDS
from src.core.exceptions import BadRequestError, ConflictError
from src.core.lib import db, query
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models.accounts import AccQuotation, AccQuotationLine, AccSalesInvoice, AccSalesInvoiceLine


async def _fetch(books: Books, quotation_id: str, tx: query.Runner = None) -> AccQuotation:
    """The quotation, or 404 (also for another company's)."""
    row = await query.fetch_one(AccQuotation, common.company(books, query.eq(COL.ID, quotation_id)), tx=tx)
    if row is None:
        raise common.not_found(ACC_SALES.LABEL_QUOTATION)
    return row


def _header(body: s.QuotationIn, lines: list[common.LineData], doc: fxdocs.DocFx) -> dict:
    """The stored header values of a quotation form; amounts in KWD. Pure."""
    return {
        COL.CUSTOMER_ID: body.customer_id, COL.DOC_DATE: body.date, COL.VALID_UNTIL: body.due_date,
        COL.JOB_ID: body.job_id or None, COL.REFERENCE: body.reference, COL.NOTES: body.notes,
        COL.ATTENTION: body.attention, COL.CONTACT: body.contact, COL.DOC_TITLE: body.doc_title,
        COL.RFQ_DATE: body.rfq_date, COL.QUOTE_BY: body.quote_by, COL.DELIVERY_LEAD_TIME: body.delivery_lead_time,
        COL.PAYMENT_TERMS: body.payment_terms, COL.GENERAL_NOTE: body.general_note,
        COL.DISCOUNT: doc.kwd(body.discount),
        COL.TOTAL: common.net_of(lines, doc.kwd(body.discount)),
    }  # fmt: skip


async def _outs(books: Books, rows: list[AccQuotation], tx: query.Runner = None) -> list[s.QuotationOut]:
    m = Meter(ACC_SALES.METER_QT_OUT)
    try:
        lines = await common.load_lines(books, AccQuotationLine, COL.QUOTATION_ID, [r.id for r in rows], tx)
        margin = books.can(ACCOUNTS.PERM_VIEW_MARGIN)
        return [s.QuotationOut.of(r, lines[r.id], margin) for r in rows]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def list_quotations(
    books: Books, customer_id: str | None, status: str | None, search: str | None
) -> list[s.QuotationOut]:
    m = Meter(ACC_SALES.METER_QT_LIST)
    try:
        rows = await query.fetch_all(
            AccQuotation,
            common.company(
                books, query.eq_if(COL.CUSTOMER_ID, customer_id), query.eq_if(COL.STATUS, status),
                query.search([COL.NUMBER, COL.REFERENCE], search),
            ),
        )  # fmt: skip
        rows.sort(key=lambda r: (r.doc_date, r.number), reverse=True)
        return await _outs(books, rows)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def get_quotation(books: Books, quotation_id: str, tx: query.Runner = None) -> s.QuotationOut:
    m = Meter(ACC_SALES.METER_QT_GET)
    try:
        return (await _outs(books, [await _fetch(books, quotation_id, tx)], tx))[0]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def create_quotation(books: Books, body: s.QuotationIn) -> s.QuotationOut:
    m = Meter(ACC_SALES.METER_QT_CREATE)
    try:
        async with db.transaction() as tx:
            customer = await common.get_customer(books, body.customer_id, tx)
            await engine.open_job(tx, books, body.job_id)
            if body.due_date < body.date:
                raise BadRequestError(ACC_SALES.MSG_VALID_UNTIL)
            doc = await fxdocs.resolve(
                books, body.currency_code, body.exchange_rate, body.date, tx, default=customer.currency_code
            )
            lines = await common.build_lines(tx, books, fxdocs.lines_in_kwd(body.lines, doc))
            header = _header(body, lines, doc)
            number = await engine.next_number(tx, books, ACCOUNTS.QUOTATION)
            quotation_id = new_id(IDS.ACC_QUOTATION_PREFIX)
            await query.insert(
                AccQuotation,
                {
                    COL.ID: quotation_id, COL.COMPANY_ID: books.company_id, COL.NUMBER: number,
                    COL.STATUS: ACCOUNTS.DRAFT, **header,
                },
                actor=books.actor,
                tx=tx,
            )  # fmt: skip
            await common.save_lines(tx, books, AccQuotationLine, COL.QUOTATION_ID, quotation_id, lines, estimate=True)
            await fxdocs.store(
                tx, books, AccQuotation, quotation_id, doc, line_model=AccQuotationLine, fk_column=COL.QUOTATION_ID,
                lines=body.lines, discount=body.discount,
            )  # fmt: skip
            await common.log(
                books, ACTION.CREATED, ACC_SALES.TARGET_QUOTATION.format(number=number), tx,
                ACC_SALES.DETAIL_TOTAL.format(total=header[COL.TOTAL]),
            )  # fmt: skip
            return await get_quotation(books, quotation_id, tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def update_quotation(books: Books, quotation_id: str, body: s.QuotationIn) -> s.QuotationOut:
    m = Meter(ACC_SALES.METER_QT_UPDATE)
    try:
        async with db.transaction() as tx:
            row = await _fetch(books, quotation_id, tx)
            if row.status == ACC_SALES.QT_CONVERTED:
                raise ConflictError(ACC_SALES.MSG_QT_CONVERTED_EDIT)
            customer = await common.get_customer(books, body.customer_id, tx)
            await engine.open_job(tx, books, body.job_id)
            if body.due_date < body.date:
                raise BadRequestError(ACC_SALES.MSG_VALID_UNTIL)
            doc = await fxdocs.resolve(
                books, body.currency_code, body.exchange_rate, body.date, tx, default=customer.currency_code
            )
            lines = await common.build_lines(tx, books, fxdocs.lines_in_kwd(body.lines, doc))
            await query.update(
                AccQuotation, _header(body, lines, doc), [query.eq(COL.ID, quotation_id)], actor=books.actor, tx=tx
            )
            await common.drop_lines(tx, books, AccQuotationLine, COL.QUOTATION_ID, quotation_id)
            await common.save_lines(tx, books, AccQuotationLine, COL.QUOTATION_ID, quotation_id, lines, estimate=True)
            await fxdocs.store(
                tx, books, AccQuotation, quotation_id, doc, line_model=AccQuotationLine, fk_column=COL.QUOTATION_ID,
                lines=body.lines, discount=body.discount,
            )  # fmt: skip
            await common.log(books, ACTION.UPDATED, ACC_SALES.TARGET_QUOTATION.format(number=row.number), tx)
            return await get_quotation(books, quotation_id, tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def set_status(books: Books, quotation_id: str, status: str) -> s.QuotationOut:
    m = Meter(ACC_SALES.METER_QT_STATUS)
    try:
        async with db.transaction() as tx:
            row = await _fetch(books, quotation_id, tx)
            if row.status == ACC_SALES.QT_CONVERTED:
                raise ConflictError(ACC_SALES.MSG_QT_CONVERTED)
            await query.update(
                AccQuotation, {COL.STATUS: status}, [query.eq(COL.ID, quotation_id)], actor=books.actor, tx=tx
            )
            await common.log(
                books, ACTION.UPDATED, ACC_SALES.TARGET_QUOTATION.format(number=row.number), tx,
                ACC_SALES.DETAIL_MARKED.format(status=status.lower()),
            )  # fmt: skip
            return await get_quotation(books, quotation_id, tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def convert_to_invoice(books: Books, quotation_id: str, proforma: bool = False) -> s.InvoiceOut:
    """One click: copies customer, job, lines and discount into a draft invoice (BR-SAL-02), or with `proforma` into
    a proforma invoice that takes its PI- number now and is converted to an invoice later."""
    m = Meter(ACC_SALES.METER_QT_CONVERT)
    try:
        async with db.transaction() as tx:
            row = await _fetch(books, quotation_id, tx)
            if row.status == ACC_SALES.QT_CONVERTED:
                raise ConflictError(ACC_SALES.MSG_QT_CONVERTED)
            if row.status == ACC_SALES.QT_REJECTED:
                raise ConflictError(ACC_SALES.MSG_QT_REJECTED)
            customer = await common.get_customer(books, row.customer_id, tx)
            today = common.today()
            source = (await common.load_lines(books, AccQuotationLine, COL.QUOTATION_ID, [row.id], tx))[row.id]
            # A foreign quotation becomes an invoice in its currency, at its rate, from its foreign prices.
            doc = fxdocs.of(row)
            entered = [s.LineIn(item_id=x.item_id, qty=x.qty, rate=fxdocs.entered_rate(x, doc)) for x in source]
            lines = await common.build_lines(tx, books, fxdocs.lines_in_kwd(entered, doc))
            proforma_number = await engine.next_number(tx, books, ACCOUNTS.PROFORMA_INVOICE) if proforma else None
            invoice_id = await invoice_service.insert_draft(
                tx, books, customer_id=row.customer_id, date=today,
                due_date=today + dt.timedelta(days=customer.payment_terms_days), job_id=row.job_id,
                reference=row.reference or row.number, notes=row.notes, lines=lines, discount=row.discount,
                quotation_id=row.id, proforma_number=proforma_number,
                commercial={
                    COL.ATTENTION: row.attention, COL.CONTACT: row.contact, COL.DOC_TITLE: row.doc_title,
                    COL.RFQ_REFERENCE: row.reference, COL.RFQ_DATE: row.rfq_date, COL.QUOTE_BY: row.quote_by,
                },
            )  # fmt: skip
            await fxdocs.store(
                tx, books, AccSalesInvoice, invoice_id, doc, line_model=AccSalesInvoiceLine,
                fk_column=COL.SALES_INVOICE_ID, lines=entered, discount=fxdocs.entered_discount(row, doc),
            )  # fmt: skip
            await query.update(
                AccQuotation,
                {COL.STATUS: ACC_SALES.QT_CONVERTED, COL.INVOICE_ID: invoice_id},
                [query.eq(COL.ID, row.id)],
                actor=books.actor,
                tx=tx,
            )
            target = (
                ACC_SALES.TARGET_PROFORMA_FROM.format(proforma=proforma_number, number=row.number)
                if proforma_number
                else ACC_SALES.TARGET_DRAFT_FROM.format(number=row.number)
            )
            await common.log(books, ACTION.CREATED, target, tx)
            return await invoice_service.get_invoice(books, invoice_id, tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
