"""Credit notes / sales returns (ACCOUNTS_API 6.7). Posted when saved. Mirrors the mock's `creditNoteService`.

    Dr Sales returns (job) total / Cr Receivables (customer, job) total
    restock: Dr Inventory / Cr Cost of goods sold, at the cost the goods left at
Then matched to the linked invoice (`engine.allocate`); any excess stays as customer credit."""

import datetime as dt
from decimal import Decimal

from src.app.api.accounts import engine
from src.app.api.accounts.access import Books
from src.app.api.accounts.fx import documents as fxdocs
from src.app.api.accounts.sales import common
from src.app.api.accounts.sales import schemas as s
from src.core.artifacts.constants.default import ACC_SALES, ACCOUNTS, ACTION, COL, IDS, TEXT
from src.core.exceptions import BadRequestError, ConflictError
from src.core.lib import db, query
from src.core.lib.money import ZERO, line_amount
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models.accounts import AccAllocation, AccCreditNote, AccCreditNoteLine, AccSalesInvoice, AccSalesInvoiceLine


async def _fetch(books: Books, note_id: str, tx: query.Runner = None) -> AccCreditNote:
    row = await query.fetch_one(AccCreditNote, common.company(books, query.eq(COL.ID, note_id)), tx=tx)
    if row is None:
        raise common.not_found(ACC_SALES.LABEL_CREDIT_NOTE)
    return row


async def _outs(books: Books, rows: list[AccCreditNote], tx: query.Runner = None) -> list[s.CreditNoteOut]:
    m = Meter(ACC_SALES.METER_CN_OUT)
    try:
        ids = [r.id for r in rows]
        lines = await common.load_lines(books, AccCreditNoteLine, COL.CREDIT_NOTE_ID, ids, tx)
        applied: dict[str, list[s.AllocationOut]] = {i: [] for i in ids}
        if ids:
            allocations = await query.fetch_all(
                AccAllocation,
                common.company(
                    books, query.eq(COL.PAYMENT_TYPE, ACCOUNTS.ALLOC_CREDIT_NOTE), query.in_(COL.PAYMENT_ID, ids)
                ),
                tx=tx,
            )
            numbers = {
                i.id: i.number
                for i in await query.fetch_all(
                    AccSalesInvoice,
                    common.company(books, query.in_(COL.ID, sorted({a.document_id for a in allocations}) or ids)),
                    tx=tx,
                )
            }
            for a in allocations:
                applied[a.payment_id].append(
                    s.AllocationOut(
                        document_id=a.document_id,
                        document_number=numbers.get(a.document_id) or TEXT.EMPTY,
                        amount=a.amount,
                        fx_amount=a.fx_amount,
                    )
                )
        margin = books.can(ACCOUNTS.PERM_VIEW_MARGIN)
        return [s.CreditNoteOut.of(r, lines[r.id], applied[r.id], margin) for r in rows]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def list_notes(books: Books, customer_id: str | None, invoice_id: str | None) -> list[s.CreditNoteOut]:
    m = Meter(ACC_SALES.METER_CN_LIST)
    try:
        rows = await query.fetch_all(
            AccCreditNote,
            common.company(books, query.eq_if(COL.CUSTOMER_ID, customer_id), query.eq_if(COL.INVOICE_ID, invoice_id)),
        )
        rows.sort(key=lambda r: (r.doc_date, r.number), reverse=True)
        return await _outs(books, rows)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def get_note(books: Books, note_id: str, tx: query.Runner = None) -> s.CreditNoteOut:
    m = Meter(ACC_SALES.METER_CN_GET)
    try:
        return (await _outs(books, [await _fetch(books, note_id, tx)], tx))[0]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _check_returns(
    tx: query.Runner, books: Books, invoice: AccSalesInvoice, lines: list[common.LineData]
) -> None:
    """Each returned item must be on the invoice, and `qty + earlier returns <= invoiced qty` (409 OVER_RETURN)."""
    m = Meter(ACC_SALES.METER_CN_RETURNED)
    try:
        sold_lines = (await common.load_lines(books, AccSalesInvoiceLine, COL.SALES_INVOICE_ID, [invoice.id], tx))[
            invoice.id
        ]
        rows = await tx.fetch_all(
            ACC_SALES.SQL_RETURNED,
            dict(company_id=books.company_id, invoice_id=invoice.id, status=ACCOUNTS.POSTED),
            name=ACC_SALES.METER_CN_RETURNED,
        )
        returned = {r[COL.ITEM_ID]: Decimal(r[COL.QTY]) for r in rows}
        asked: dict[str, Decimal] = {}
        for line in lines:
            sold = sum((x.qty for x in sold_lines if x.item_id == line.item_id), ZERO)
            if not sold:
                raise BadRequestError(
                    ACC_SALES.MSG_CN_NOT_ON_INVOICE.format(code=line.item_code, number=invoice.number)
                )
            asked[line.item_id] = asked.get(line.item_id, ZERO) + line.qty
            before = returned.get(line.item_id, ZERO)
            if asked[line.item_id] + before > sold:
                raise ConflictError(
                    ACC_SALES.MSG_CN_OVER.format(
                        code=line.item_code, left=common.fmt_qty(sold - before), uom=line.uom, number=invoice.number
                    ),
                    code=ACCOUNTS.CODE_OVER_RETURN,
                )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def create_note(books: Books, body: s.CreditNoteIn) -> s.CreditNoteOut:
    m = Meter(ACC_SALES.METER_CN_CREATE)
    try:
        async with db.transaction() as tx:
            customer = await common.get_customer(books, body.customer_id, tx)
            await engine.open_job(tx, books, body.job_id)
            await engine.assert_open_period(tx, books, body.date)
            invoice: AccSalesInvoice | None = None
            sold_lines: list[AccSalesInvoiceLine] = []
            if body.invoice_id:
                await common.lock_row(tx, books, ACC_SALES.SQL_LOCK_INVOICE, body.invoice_id, ACC_SALES.LABEL_INVOICE)
                invoice = await query.fetch_one(
                    AccSalesInvoice, common.company(books, query.eq(COL.ID, body.invoice_id)), tx=tx
                )
                if invoice is None:
                    raise common.not_found(ACC_SALES.LABEL_INVOICE)
                if invoice.customer_id != customer.id:
                    raise BadRequestError(ACC_SALES.MSG_CN_OTHER_CUSTOMER)
                if invoice.status != ACCOUNTS.POSTED:
                    raise BadRequestError(ACC_SALES.MSG_CN_ONLY_POSTED)
                sold_lines = (
                    await common.load_lines(books, AccSalesInvoiceLine, COL.SALES_INVOICE_ID, [invoice.id], tx)
                )[invoice.id]
            # A credit note is in the currency, and at the rate, of its invoice; rates are entered in that currency.
            doc = (
                fxdocs.of(invoice) if invoice
                else await fxdocs.resolve(books, None, None, body.date, tx, default=customer.currency_code)
            )  # fmt: skip
            lines = await common.build_lines(tx, books, fxdocs.lines_in_kwd(body.lines, doc))
            if invoice:
                await _check_returns(tx, books, invoice, lines)
            total = common.total_of(lines)
            if total <= 0:
                raise BadRequestError(ACC_SALES.MSG_CN_TOTAL)

            note_id = new_id(IDS.ACC_CREDIT_NOTE_PREFIX)
            number = await engine.next_number(tx, books, ACCOUNTS.SALES_RETURN)
            job_id = body.job_id or (invoice.job_id if invoice else None)
            accounts = await engine.system_accounts(books, tx=tx)
            meta = engine.MovementMeta(body.date, ACCOUNTS.SALES_RETURN, note_id, number, customer.name)
            entry = [
                engine.EntryLine(accounts[ACCOUNTS.SYS_SALES_RETURNS].id, debit=total, job_id=job_id),
                engine.EntryLine(
                    accounts[ACCOUNTS.SYS_RECEIVABLES].id, credit=total, customer_id=customer.id, job_id=job_id
                ),
            ]
            unit_costs: dict[int, Decimal] = {}
            if body.restock:
                items = await common.lock_items(tx, books, [x.item_id for x in lines])
                value = ZERO
                for position, line in enumerate(lines, start=1):
                    item = items[line.item_id]
                    if item.kind != ACCOUNTS.KIND_STOCK:
                        continue
                    # The cost the goods left at on the linked invoice; otherwise the current average.
                    cost = next((x.unit_cost for x in sold_lines if x.item_id == line.item_id), None)
                    cost = item.avg_cost if cost is None else cost
                    items[line.item_id] = await engine.stock_in(tx, books, item, line.qty, cost, meta)
                    unit_costs[position] = cost
                    value += line_amount(line.qty, cost)
                if value:
                    entry.append(
                        engine.EntryLine(accounts[ACCOUNTS.SYS_INVENTORY].id, debit=value, memo=ACC_SALES.MEMO_RESTOCK)
                    )
                    entry.append(
                        engine.EntryLine(
                            accounts[ACCOUNTS.SYS_COGS].id, credit=value, job_id=job_id, memo=ACC_SALES.MEMO_RESTOCK
                        )
                    )
            await query.insert(
                AccCreditNote,
                {
                    COL.ID: note_id, COL.COMPANY_ID: books.company_id, COL.NUMBER: number,
                    COL.CUSTOMER_ID: customer.id, COL.INVOICE_ID: invoice.id if invoice else None,
                    COL.DOC_DATE: body.date, COL.RESTOCK: body.restock, COL.JOB_ID: job_id,
                    COL.REFERENCE: body.reference, COL.NOTES: body.notes, COL.TOTAL: total, COL.ALLOCATED: ZERO,
                    COL.STATUS: ACCOUNTS.POSTED, COL.POSTED_AT: dt.datetime.now(dt.UTC),
                },
                actor=books.actor,
                tx=tx,
            )  # fmt: skip
            await common.save_lines(
                tx, books, AccCreditNoteLine, COL.CREDIT_NOTE_ID, note_id, lines, unit_costs=unit_costs
            )
            await fxdocs.store(
                tx, books, AccCreditNote, note_id, doc, line_model=AccCreditNoteLine, fk_column=COL.CREDIT_NOTE_ID,
                lines=body.lines,
            )  # fmt: skip
            await engine.post(
                tx, books, date=body.date, doc_type=ACCOUNTS.SALES_RETURN, source_id=note_id, number=number,
                narration=ACC_SALES.NARRATION_RETURN.format(name=customer.name), lines=entry,
            )  # fmt: skip
            if invoice:
                fx_amount = None
                amount = min(total, invoice.total - invoice.paid)
                if doc.foreign:
                    fx_amount = min(fxdocs.foreign_total(body.lines), fxdocs.open_fx(invoice))
                    amount = min(total, fxdocs.kwd_share(invoice, fx_amount))
                if amount > 0:
                    await engine.allocate(
                        tx, books, payment_type=ACCOUNTS.ALLOC_CREDIT_NOTE, payment_id=note_id,
                        document_type=ACCOUNTS.DOC_INVOICE, document_id=invoice.id, amount=amount,
                        fx_amount=fx_amount, date=body.date,
                    )  # fmt: skip
            await common.log(
                books, ACTION.CREATED, ACC_SALES.TARGET_CREDIT_NOTE.format(number=number), tx,
                ACC_SALES.DETAIL_PARTY_TOTAL.format(party=customer.name, total=total),
            )  # fmt: skip
            return await get_note(books, note_id, tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def cancel_note(books: Books, note_id: str, reason: str) -> s.CreditNoteOut:
    m = Meter(ACC_SALES.METER_CN_CANCEL)
    try:
        async with db.transaction() as tx:
            await common.lock_row(tx, books, ACC_SALES.SQL_LOCK_CREDIT_NOTE, note_id, ACC_SALES.LABEL_CREDIT_NOTE)
            note = await _fetch(books, note_id, tx)
            if note.status != ACCOUNTS.POSTED:
                raise ConflictError(ACC_SALES.MSG_CN_CANCEL)
            clean = reason.strip()
            if len(clean) < ACCOUNTS.CANCEL_REASON_MIN:
                raise BadRequestError(ACC_SALES.MSG_REASON)
            customer = await common.get_customer(books, note.customer_id, tx)
            await engine.reverse_entries(tx, books, note.id, note.number)
            if note.restock:
                lines = (await common.load_lines(books, AccCreditNoteLine, COL.CREDIT_NOTE_ID, [note.id], tx))[note.id]
                items = await common.lock_items(tx, books, [x.item_id for x in lines])
                meta = engine.MovementMeta(
                    common.today(), ACCOUNTS.SALES_RETURN, note.id,
                    ACC_SALES.NUMBER_CANCELLED.format(number=note.number), customer.name,
                )  # fmt: skip
                for line in lines:
                    if line.unit_cost is None:
                        continue
                    items[line.item_id] = await engine.stock_out_at_cost(
                        tx, books, items[line.item_id], line.qty, line.unit_cost, meta
                    )
            await engine.release_allocations(tx, books, payment_type=ACCOUNTS.ALLOC_CREDIT_NOTE, payment_id=note.id)
            await query.update(
                AccCreditNote,
                {COL.STATUS: ACCOUNTS.CANCELLED, COL.CANCELLED_AT: dt.datetime.now(dt.UTC), COL.CANCEL_REASON: clean},
                [query.eq(COL.ID, note.id)],
                actor=books.actor,
                tx=tx,
            )
            await common.log(
                books, ACTION.CANCELLED, ACC_SALES.TARGET_CREDIT_NOTE.format(number=note.number), tx, clean
            )
            return await get_note(books, note_id, tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
