"""Sales invoices (ACCOUNTS_API 6.5, 6.6 remaining). Mirrors the mock's `invoiceService`: drafts are free to edit,
posting takes the number, moves stock and posts the entry, cancelling reverses it all."""

import datetime as dt
from decimal import Decimal
from typing import Any

from src.app.api.accounts import engine
from src.app.api.accounts.access import Books
from src.app.api.accounts.credits import service as credits
from src.app.api.accounts.fx import documents as fxdocs
from src.app.api.accounts.fx.schemas import fx_fields
from src.app.api.accounts.sales import common
from src.app.api.accounts.sales import schemas as s
from src.core.artifacts.constants.default import ACC_CREDITS, ACC_SALES, ACC_SETUP, ACCOUNTS, ACTION, COL, IDS, TEXT
from src.core.exceptions import BadRequestError, ConflictError
from src.core.lib import db, query
from src.core.lib.money import ZERO, line_amount
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models.accounts import AccCreditNote, AccItem, AccQuotation, AccSalesInvoice, AccSalesInvoiceLine


async def _fetch(books: Books, invoice_id: str, tx: query.Runner = None) -> AccSalesInvoice:
    """The invoice, or 404 (also for another company's)."""
    row = await query.fetch_one(AccSalesInvoice, common.company(books, query.eq(COL.ID, invoice_id)), tx=tx)
    if row is None:
        raise common.not_found(ACC_SALES.LABEL_INVOICE)
    return row


def _payment_status(row: AccSalesInvoice) -> str:
    """PROFORMA / DRAFT / CANCELLED, else PAID, OVERDUE, PARTIAL or UNPAID. Pure."""
    if row.status == ACCOUNTS.POSTED:
        return engine.payment_status(row.total, row.paid, row.due_date)
    if row.is_proforma:
        return ACC_SALES.PROFORMA_STATUS
    return row.status


def _draft_target(row: AccSalesInvoice) -> str:
    """The activity-log target of an unposted invoice. Pure."""
    if row.proforma_number:
        return ACC_SALES.TARGET_PROFORMA.format(number=row.proforma_number)
    return ACC_SALES.TARGET_DRAFT_INVOICE


async def _views(books: Books, rows: list[AccSalesInvoice], tx: query.Runner = None) -> list[s.InvoiceOut]:
    """Invoice read models: payment status, balance and (margin rights only) cost and margin per the cost captured at
    posting, estimated from the item's average cost for drafts."""
    m = Meter(ACC_SALES.METER_INV_VIEWS)
    try:
        lines = await common.load_lines(books, AccSalesInvoiceLine, COL.SALES_INVOICE_ID, [r.id for r in rows], tx)
        margin = books.can(ACCOUNTS.PERM_VIEW_MARGIN)
        items: dict[str, AccItem] = {}
        if margin:
            need = sorted({x.item_id for r in rows for x in lines[r.id] if x.unit_cost is None})
            if need:
                found = await query.fetch_all(AccItem, common.company(books, query.in_(COL.ID, need)), tx=tx)
                items = {i.id: i for i in found}
        out: list[s.InvoiceOut] = []
        for row in rows:
            cost = ZERO
            for line in lines[row.id]:
                unit = line.unit_cost
                if unit is None:
                    item = items.get(line.item_id)
                    unit = ZERO if item is None else (
                        item.avg_cost if item.kind == ACCOUNTS.KIND_STOCK and item.avg_cost else item.purchase_price
                    )  # fmt: skip
                cost += line_amount(line.qty, unit)
            balance = row.total - row.paid if row.status == ACCOUNTS.POSTED else ZERO
            out.append(
                s.InvoiceOut.of(
                    row, lines[row.id], payment_status=_payment_status(row), balance=balance, cost=cost, margin=margin
                )
            )
        return out
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def list_invoices(
    books: Books, customer_id: str | None, status: str | None, job_id: str | None, search: str | None,
    date_from: dt.date | None, date_to: dt.date | None,
) -> list[s.InvoiceOut]:  # fmt: skip
    m = Meter(ACC_SALES.METER_INV_LIST)
    try:
        doc_statuses = (ACCOUNTS.DRAFT, ACCOUNTS.POSTED, ACCOUNTS.CANCELLED)
        rows = await query.fetch_all(
            AccSalesInvoice,
            common.company(
                books, query.eq_if(COL.CUSTOMER_ID, customer_id), query.eq_if(COL.JOB_ID, job_id),
                query.eq_if(COL.STATUS, status if status in doc_statuses else None),
                query.gte_if(COL.DOC_DATE, date_from), query.lte_if(COL.DOC_DATE, date_to),
                query.search([COL.NUMBER, COL.REFERENCE], search),
            ),
        )  # fmt: skip
        # Proformas are DRAFT rows; they answer to their own filter, not to Draft.
        if status and status != ACCOUNTS.POSTED and status != ACCOUNTS.CANCELLED:
            rows = [r for r in rows if _payment_status(r) == status]
        rows.sort(key=lambda r: (r.doc_date, r.number or TEXT.EMPTY), reverse=True)  # drafts (no number) last
        return await _views(books, rows)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def get_invoice(books: Books, invoice_id: str, tx: query.Runner = None) -> s.InvoiceOut:
    m = Meter(ACC_SALES.METER_INV_GET)
    try:
        return (await _views(books, [await _fetch(books, invoice_id, tx)], tx))[0]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _validate(tx: query.Runner, books: Books, body: s.SalesDocIn) -> None:
    m = Meter(ACC_SALES.METER_INV_VALIDATE)
    try:
        await common.get_customer(books, body.customer_id, tx, active=True)
        await engine.open_job(tx, books, body.job_id)
        if body.due_date < body.date:
            raise BadRequestError(ACC_SALES.MSG_DUE_DATE)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def commercial_of(body: s.InvoiceIn) -> dict[str, Any]:
    """The commercial header as column values, blanks stored as NULL. Pure helper, no Meter needed."""
    return {
        COL.ATTENTION: body.attention or None, COL.CONTACT: body.contact or None,
        COL.DOC_TITLE: body.doc_title or None, COL.RFQ_REFERENCE: body.rfq_reference or None,
        COL.RFQ_DATE: body.rfq_date, COL.QUOTE_BY: body.quote_by or None,
    }  # fmt: skip


async def insert_draft(
    tx: query.Runner, books: Books, *, customer_id: str, date: dt.date, due_date: dt.date, job_id: str | None,
    reference: str | None, notes: str | None, lines: list[common.LineData], discount: Decimal = ZERO,
    quotation_id: str | None = None, proforma_number: str | None = None, commercial: dict[str, Any] | None = None,
) -> str:  # fmt: skip
    """Stores a draft invoice with its lines and returns its id (also used by quotation conversion). With a
    `proforma_number` the draft is a proforma; `commercial` is the attention-to-RFQ header (`commercial_of`)."""
    m = Meter(ACC_SALES.METER_INV_DRAFT)
    try:
        invoice_id = new_id(IDS.ACC_INVOICE_PREFIX)
        await query.insert(
            AccSalesInvoice,
            {
                COL.ID: invoice_id, COL.COMPANY_ID: books.company_id, COL.CUSTOMER_ID: customer_id,
                COL.DOC_DATE: date, COL.DUE_DATE: due_date, COL.JOB_ID: job_id or None, COL.REFERENCE: reference,
                COL.NOTES: notes, COL.DISCOUNT: discount, COL.TOTAL: common.net_of(lines, discount), COL.PAID: ZERO,
                COL.STATUS: ACCOUNTS.DRAFT,
                COL.QUOTATION_ID: quotation_id, COL.IS_PROFORMA: proforma_number is not None,
                COL.PROFORMA_NUMBER: proforma_number, **(commercial or {}),
            },
            actor=books.actor,
            tx=tx,
        )  # fmt: skip
        await common.save_lines(tx, books, AccSalesInvoiceLine, COL.SALES_INVOICE_ID, invoice_id, lines)
        return invoice_id
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _post(tx: query.Runner, books: Books, invoice_id: str) -> str:
    """Posts a draft (converting a proforma into an invoice) and returns its number:
    Dr Receivables (customer, job) total / Dr Sales discounts the discount / Cr Sales or Service income per line /
    Dr COGS, Cr Inventory at cost."""
    m = Meter(ACC_SALES.METER_INV_POSTING)
    try:
        inv = await _fetch(books, invoice_id, tx)
        lines = (await common.load_lines(books, AccSalesInvoiceLine, COL.SALES_INVOICE_ID, [inv.id], tx))[inv.id]
        await engine.assert_open_period(tx, books, inv.doc_date)
        if inv.total <= 0:
            raise BadRequestError(ACC_SALES.MSG_INV_TOTAL)
        customer = await common.get_customer(books, inv.customer_id, tx)
        accounts = await engine.system_accounts(books, tx=tx)
        number = await engine.next_number(tx, books, ACCOUNTS.SALES_INVOICE)
        items = await common.lock_items(tx, books, [x.item_id for x in lines])
        meta = engine.MovementMeta(inv.doc_date, ACCOUNTS.SALES_INVOICE, inv.id, number, customer.name)
        entry = [
            engine.EntryLine(
                accounts[ACCOUNTS.SYS_RECEIVABLES].id, debit=inv.total, customer_id=customer.id, job_id=inv.job_id
            )
        ]
        if inv.discount:
            if ACCOUNTS.SYS_SALES_DISCOUNT not in accounts:
                raise BadRequestError(ACCOUNTS.MSG_NO_SYSTEM_ACCOUNT.format(key=ACCOUNTS.SYS_SALES_DISCOUNT))
            entry.append(
                engine.EntryLine(
                    accounts[ACCOUNTS.SYS_SALES_DISCOUNT].id, debit=inv.discount, job_id=inv.job_id,
                    memo=ACC_SALES.MEMO_DISCOUNT,
                )
            )  # fmt: skip
        cogs = ZERO
        for line in lines:
            item = items[line.item_id]
            income = ACCOUNTS.SYS_SALES if item.kind == ACCOUNTS.KIND_STOCK else ACCOUNTS.SYS_SERVICE_INCOME
            entry.append(
                engine.EntryLine(accounts[income].id, credit=line.amount, job_id=inv.job_id, memo=line.item_code)
            )
            items[line.item_id], unit_cost = await engine.stock_out(tx, books, item, line.qty, meta)
            await query.update(
                AccSalesInvoiceLine, {COL.UNIT_COST: unit_cost}, [query.eq(COL.ID, line.id)], actor=books.actor, tx=tx
            )
            if item.kind == ACCOUNTS.KIND_STOCK:
                cogs += line_amount(line.qty, unit_cost)
        if cogs:
            entry.append(
                engine.EntryLine(
                    accounts[ACCOUNTS.SYS_COGS].id, debit=cogs, job_id=inv.job_id, memo=ACC_SALES.MEMO_COGS
                )
            )
            entry.append(engine.EntryLine(accounts[ACCOUNTS.SYS_INVENTORY].id, credit=cogs, memo=ACC_SALES.MEMO_COGS))
        await engine.post(
            tx, books, date=inv.doc_date, doc_type=ACCOUNTS.SALES_INVOICE, source_id=inv.id, number=number,
            narration=ACC_SALES.NARRATION_INVOICE.format(name=customer.name), lines=entry,
        )  # fmt: skip
        await query.update(
            AccSalesInvoice,
            {
                COL.NUMBER: number, COL.STATUS: ACCOUNTS.POSTED, COL.POSTED_AT: dt.datetime.now(dt.UTC),
                COL.IS_PROFORMA: False,
            },
            [query.eq(COL.ID, inv.id)],
            actor=books.actor,
            tx=tx,
        )  # fmt: skip
        # A receipt on account or a credit note the customer still holds settles the new invoice straight away.
        details = ACC_SALES.DETAIL_PARTY_TOTAL.format(party=customer.name, total=inv.total)
        if inv.proforma_number:
            details = ACC_SALES.DETAIL_FROM_PROFORMA.format(details=details, number=inv.proforma_number)
        applied = await credits.auto_apply(
            tx, books, ACC_SETUP.KIND_CUSTOMER, customer.id, inv.id, inv.total - inv.paid, inv
        )
        if applied:
            details = ACC_CREDITS.DETAILS_WITH_CREDITS.format(details=details, credits=applied)
        await common.log(books, ACTION.CREATED, ACC_SALES.TARGET_INVOICE.format(number=number), tx, details)
        return number
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _currency(tx: query.Runner, books: Books, body: s.InvoiceIn) -> fxdocs.DocFx:
    """The invoice's currency and rate (the customer's currency when none is chosen). Thin: runs inside the
    caller's try."""
    customer = await common.get_customer(books, body.customer_id, tx)
    return await fxdocs.resolve(
        books, body.currency_code, body.exchange_rate, body.date, tx, default=customer.currency_code
    )


async def _store_fx(tx: query.Runner, books: Books, invoice_id: str, doc: fxdocs.DocFx, body: s.InvoiceIn) -> None:
    await fxdocs.store(
        tx, books, AccSalesInvoice, invoice_id, doc, line_model=AccSalesInvoiceLine, fk_column=COL.SALES_INVOICE_ID,
        lines=body.lines, discount=body.discount,
    )  # fmt: skip


async def create_invoice(books: Books, body: s.InvoiceIn, post: bool) -> s.InvoiceOut:
    """A draft, a posted invoice, or (with `proforma`) a proforma that takes its PI- number and posts nothing."""
    m = Meter(ACC_SALES.METER_INV_CREATE)
    try:
        if body.proforma and post:
            raise BadRequestError(ACC_SALES.MSG_PROFORMA_POST)
        async with db.transaction() as tx:
            await _validate(tx, books, body)
            doc = await _currency(tx, books, body)
            lines = await common.build_lines(tx, books, fxdocs.lines_in_kwd(body.lines, doc))
            total = common.net_of(lines, doc.kwd(body.discount))
            proforma_number = await engine.next_number(tx, books, ACCOUNTS.PROFORMA_INVOICE) if body.proforma else None
            invoice_id = await insert_draft(
                tx, books, customer_id=body.customer_id, date=body.date, due_date=body.due_date,
                job_id=body.job_id, reference=body.reference, notes=body.notes, lines=lines,
                discount=doc.kwd(body.discount), proforma_number=proforma_number, commercial=commercial_of(body),
            )  # fmt: skip
            await _store_fx(tx, books, invoice_id, doc, body)
            if post:
                await _post(tx, books, invoice_id)
            elif proforma_number:
                await common.log(
                    books, ACTION.CREATED, ACC_SALES.TARGET_PROFORMA.format(number=proforma_number), tx,
                    ACC_SALES.DETAIL_TOTAL.format(total=total),
                )  # fmt: skip
            else:
                await common.log(
                    books, ACTION.CREATED, ACC_SALES.TARGET_DRAFT_INVOICE, tx,
                    ACC_SALES.DETAIL_TOTAL.format(total=total),
                )  # fmt: skip
            return await get_invoice(books, invoice_id, tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def update_invoice(books: Books, invoice_id: str, body: s.InvoiceIn, post: bool) -> s.InvoiceOut:
    """Edits a draft or a proforma (which keeps its type and number); `post` posts it, converting a proforma."""
    m = Meter(ACC_SALES.METER_INV_UPDATE)
    try:
        async with db.transaction() as tx:
            await common.lock_row(tx, books, ACC_SALES.SQL_LOCK_INVOICE, invoice_id, ACC_SALES.LABEL_INVOICE)
            inv = await _fetch(books, invoice_id, tx)
            if inv.status != ACCOUNTS.DRAFT:
                raise ConflictError(ACC_SALES.MSG_INV_EDIT)
            await _validate(tx, books, body)
            doc = await _currency(tx, books, body)
            lines = await common.build_lines(tx, books, fxdocs.lines_in_kwd(body.lines, doc))
            discount = doc.kwd(body.discount)
            await query.update(
                AccSalesInvoice,
                {
                    COL.CUSTOMER_ID: body.customer_id, COL.DOC_DATE: body.date, COL.DUE_DATE: body.due_date,
                    COL.JOB_ID: body.job_id or None, COL.REFERENCE: body.reference, COL.NOTES: body.notes,
                    COL.DISCOUNT: discount, COL.TOTAL: common.net_of(lines, discount),
                    **commercial_of(body),
                },
                [query.eq(COL.ID, invoice_id)],
                actor=books.actor,
                tx=tx,
            )  # fmt: skip
            await common.drop_lines(tx, books, AccSalesInvoiceLine, COL.SALES_INVOICE_ID, invoice_id)
            await common.save_lines(tx, books, AccSalesInvoiceLine, COL.SALES_INVOICE_ID, invoice_id, lines)
            await _store_fx(tx, books, invoice_id, doc, body)
            if post:
                await _post(tx, books, invoice_id)
            else:
                await common.log(books, ACTION.UPDATED, _draft_target(inv), tx)
            return await get_invoice(books, invoice_id, tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def post_invoice(books: Books, invoice_id: str) -> s.InvoiceOut:
    m = Meter(ACC_SALES.METER_INV_POST)
    try:
        async with db.transaction() as tx:
            await common.lock_row(tx, books, ACC_SALES.SQL_LOCK_INVOICE, invoice_id, ACC_SALES.LABEL_INVOICE)
            inv = await _fetch(books, invoice_id, tx)
            if inv.status != ACCOUNTS.DRAFT:
                raise ConflictError(ACC_SALES.MSG_INV_POST)
            await _post(tx, books, invoice_id)
            return await get_invoice(books, invoice_id, tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def delete_draft(books: Books, invoice_id: str) -> None:
    """Drafts only; a linked quotation goes back to ACCEPTED."""
    m = Meter(ACC_SALES.METER_INV_DELETE)
    try:
        async with db.transaction() as tx:
            await common.lock_row(tx, books, ACC_SALES.SQL_LOCK_INVOICE, invoice_id, ACC_SALES.LABEL_INVOICE)
            inv = await _fetch(books, invoice_id, tx)
            if inv.status != ACCOUNTS.DRAFT:
                raise ConflictError(ACC_SALES.MSG_INV_DELETE)
            await common.drop_lines(tx, books, AccSalesInvoiceLine, COL.SALES_INVOICE_ID, invoice_id)
            await query.soft_delete(AccSalesInvoice, [query.eq(COL.ID, invoice_id)], actor=books.actor, tx=tx)
            await query.update(
                AccQuotation,
                {COL.STATUS: ACC_SALES.QT_ACCEPTED, COL.INVOICE_ID: None},
                common.company(books, query.eq(COL.INVOICE_ID, invoice_id)),
                actor=books.actor,
                tx=tx,
            )
            await common.log(books, ACTION.DELETED, _draft_target(inv), tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def cancel_invoice(books: Books, invoice_id: str, reason: str) -> s.InvoiceOut:
    """Reverses the postings and puts sold stock back at the cost it left at. The number is kept."""
    m = Meter(ACC_SALES.METER_INV_CANCEL)
    try:
        async with db.transaction() as tx:
            await common.lock_row(tx, books, ACC_SALES.SQL_LOCK_INVOICE, invoice_id, ACC_SALES.LABEL_INVOICE)
            inv = await _fetch(books, invoice_id, tx)
            if inv.status != ACCOUNTS.POSTED:
                raise ConflictError(ACC_SALES.MSG_INV_CANCEL)
            if inv.paid > 0:
                raise ConflictError(ACC_SALES.MSG_HAS_PAYMENTS, code=ACCOUNTS.CODE_HAS_PAYMENTS)
            linked = await query.exists(
                AccCreditNote,
                common.company(books, query.eq(COL.INVOICE_ID, invoice_id), query.eq(COL.STATUS, ACCOUNTS.POSTED)),
                tx=tx,
            )
            if linked:
                raise ConflictError(ACC_SALES.MSG_HAS_CREDIT_NOTES)
            clean = reason.strip()
            if len(clean) < ACCOUNTS.CANCEL_REASON_MIN:
                raise BadRequestError(ACC_SALES.MSG_REASON)
            customer = await common.get_customer(books, inv.customer_id, tx)
            await engine.reverse_entries(tx, books, inv.id, inv.number or TEXT.EMPTY)
            lines = (await common.load_lines(books, AccSalesInvoiceLine, COL.SALES_INVOICE_ID, [inv.id], tx))[inv.id]
            items = await common.lock_items(tx, books, [x.item_id for x in lines])
            meta = engine.MovementMeta(
                common.today(), ACCOUNTS.SALES_INVOICE, inv.id,
                ACC_SALES.NUMBER_CANCELLED.format(number=inv.number), customer.name,
            )  # fmt: skip
            # An imported invoice's goods left stock in the old system, so cancelling it returns none.
            for line in lines if not inv.is_opening else []:
                items[line.item_id] = await engine.stock_in(
                    tx, books, items[line.item_id], line.qty, line.unit_cost or ZERO, meta
                )
            await query.update(
                AccSalesInvoice,
                {COL.STATUS: ACCOUNTS.CANCELLED, COL.CANCELLED_AT: dt.datetime.now(dt.UTC), COL.CANCEL_REASON: clean},
                [query.eq(COL.ID, inv.id)],
                actor=books.actor,
                tx=tx,
            )
            await common.log(books, ACTION.CANCELLED, ACC_SALES.TARGET_INVOICE.format(number=inv.number), tx, clean)
            return await get_invoice(books, invoice_id, tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def open_for_customer(books: Books, customer_id: str) -> list[s.OpenInvoiceOut]:
    """Posted, unpaid invoices of a customer, oldest first (for receipts and credit notes)."""
    m = Meter(ACC_SALES.METER_INV_OPEN)
    try:
        await common.get_customer(books, customer_id, None)
        today = common.today()
        rows = await query.fetch_all(
            AccSalesInvoice,
            common.company(
                books, query.eq(COL.CUSTOMER_ID, customer_id), query.eq(COL.STATUS, ACCOUNTS.POSTED),
                query.lte_if(COL.DOC_DATE, today),
            ),
        )  # fmt: skip
        open_rows = sorted((r for r in rows if r.total > r.paid), key=lambda r: (r.doc_date, r.number or TEXT.EMPTY))
        return [
            s.OpenInvoiceOut(
                **fx_fields(r),
                id=r.id, number=r.number or TEXT.EMPTY, date=r.doc_date, due_date=r.due_date, total=r.total,
                paid=r.paid,
                balance=r.total - r.paid, days_overdue=max(0, (today - r.due_date).days),
            )
            for r in open_rows
        ]  # fmt: skip
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def delivery_remaining(books: Books, invoice_id: str) -> list[s.DeliveryRemainingOut]:
    """Stock lines grouped per item with what is already delivered (ACCOUNTS_API 6.6)."""
    m = Meter(ACC_SALES.METER_INV_REMAINING)
    try:
        inv = await _fetch(books, invoice_id)
        lines = (await common.load_lines(books, AccSalesInvoiceLine, COL.SALES_INVOICE_ID, [inv.id]))[inv.id]
        if not lines:
            return []
        delivered = await db.fetch_all(
            ACC_SALES.SQL_DELIVERED,
            dict(company_id=books.company_id, invoice_id=inv.id),
            name=ACC_SALES.METER_INV_REMAINING,
        )
        done = {r[COL.ITEM_ID]: Decimal(r[COL.QTY]) for r in delivered}
        kinds = {
            i.id: i.kind
            for i in await query.fetch_all(
                AccItem, common.company(books, query.in_(COL.ID, sorted({x.item_id for x in lines})))
            )
        }
        grouped: dict[str, s.DeliveryRemainingOut] = {}
        for line in lines:
            if kinds.get(line.item_id) != ACCOUNTS.KIND_STOCK:
                continue
            row = grouped.get(line.item_id) or s.DeliveryRemainingOut(
                item_id=line.item_id, item_code=line.item_code, name_en=line.name_en, name_ar=line.name_ar,
                uom=line.uom, invoiced=ZERO, delivered=done.get(line.item_id, ZERO),
            )  # fmt: skip
            row.invoiced += line.qty
            grouped[line.item_id] = row
        return list(grouped.values())
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
