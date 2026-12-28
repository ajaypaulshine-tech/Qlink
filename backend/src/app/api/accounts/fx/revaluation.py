"""Month-end revaluation of open foreign-currency invoices and bills (unrealised exchange gain / loss).

Each open document's unpaid foreign amount is valued at the month-end rate; the difference from what the books carry
for it is posted on the last day of the month (receivables / payables against Exchange Gain / Loss (unrealised))
and reversed on the first day of the next, so only realised differences, booked when documents are paid, stay.
Documents are revalued as they stand when the run is made; run it at month end.
"""

import datetime as dt
from decimal import Decimal
from typing import Any

from src.app.api.accounts import engine
from src.app.api.accounts.access import Books
from src.app.api.accounts.fx import documents as fxdocs
from src.app.api.accounts.fx import schemas as s
from src.app.api.accounts.fx import service as fx
from src.app.api.attendance import service as attendance
from src.core.artifacts.constants.default import ACC_FX, ACCOUNTS, ACTION, COL, IDS, TEXT
from src.core.exceptions import BadRequestError, ConflictError, NotFoundError
from src.core.lib import db, query
from src.core.lib.money import ZERO, total
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models.accounts import (
    AccCustomer,
    AccFxRevaluation,
    AccFxRevaluationLine,
    AccPurchaseBill,
    AccSalesInvoice,
    AccVendor,
)


def _company(books: Books, *conds: query.Cond | None) -> list[query.Cond | None]:
    return [query.eq(COL.COMPANY_ID, books.company_id), *conds]


def revalue(document: Any, doc_type: str, closing: Decimal, revaluation_id: str = TEXT.EMPTY) -> AccFxRevaluationLine:
    """One open document valued at `closing`. Pure, no I/O."""
    fx_balance = fxdocs.open_fx(document)
    book = document.total - document.paid
    revalued = fx.to_kwd(fx_balance, closing)
    return AccFxRevaluationLine(
        id=new_id(IDS.ACC_FX_REVALUATION_LINE_PREFIX), company_id=document.company_id, revaluation_id=revaluation_id,
        doc_type=doc_type, doc_id=document.id, doc_number=document.number or TEXT.EMPTY,
        customer_id=getattr(document, COL.CUSTOMER_ID, None) if doc_type == ACC_FX.DOC_INVOICE else None,
        vendor_id=getattr(document, COL.VENDOR_ID, None) if doc_type == ACC_FX.DOC_BILL else None,
        currency_code=document.currency_code, fx_balance=fx_balance, book_balance=book, closing_rate=closing,
        revalued_balance=revalued, difference=revalued - book,
    )  # fmt: skip


def net_gain(lines: list[AccFxRevaluationLine]) -> Decimal:
    """Receivables worth more and payables worth less are gains. Pure, no I/O."""
    return total([x.difference if x.doc_type == ACC_FX.DOC_INVOICE else -x.difference for x in lines])


def entry_lines(
    lines: list[AccFxRevaluationLine], receivables: str, payables: str, gain_loss: str, *, reverse: bool = False
) -> list[engine.EntryLine]:
    """The revaluation entry (or its reversal). Pure, no I/O."""
    result: list[engine.EntryLine] = []
    for x in lines:
        amount = -x.difference if reverse else x.difference
        if not amount:
            continue
        up, size = amount > 0, abs(amount)
        if x.doc_type == ACC_FX.DOC_INVOICE:
            party = engine.EntryLine(
                receivables, debit=size if up else ZERO, credit=ZERO if up else size, customer_id=x.customer_id
            )
            other = engine.EntryLine(gain_loss, debit=ZERO if up else size, credit=size if up else ZERO)
        else:
            party = engine.EntryLine(
                payables, debit=ZERO if up else size, credit=size if up else ZERO, vendor_id=x.vendor_id
            )
            other = engine.EntryLine(gain_loss, debit=size if up else ZERO, credit=ZERO if up else size)
        result += [party, other]
    return result  # fmt: skip


async def _open_documents(books: Books, period_end: dt.date, tx: query.Runner = None) -> list[tuple[Any, str]]:
    """Posted foreign invoices and bills dated by `period_end` with something unpaid in their currency."""
    m = Meter(ACC_FX.METER_OPEN_DOCUMENTS)
    try:
        found: list[tuple[Any, str]] = []
        for model, doc_type in ((AccSalesInvoice, ACC_FX.DOC_INVOICE), (AccPurchaseBill, ACC_FX.DOC_BILL)):
            rows = await query.fetch_all(
                model,
                _company(books, query.eq(COL.STATUS, ACCOUNTS.POSTED), query.ne(COL.CURRENCY_CODE, ACC_FX.BASE),
                         query.lte(COL.DOC_DATE, period_end)),
                tx=tx,
            )  # fmt: skip
            found += [(r, doc_type) for r in rows if r.fx_total is not None and fxdocs.open_fx(r) > 0]
        return found
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _work_out(books: Books, body: s.RevaluationIn, tx: query.Runner = None) -> list[AccFxRevaluationLine]:
    """Checks the date and values every open foreign document at its currency's month-end rate."""
    m = Meter(ACC_FX.METER_REVALUATION_WORK)
    try:
        if attendance.month_range(body.period_end.month, body.period_end.year)[1] != body.period_end:
            raise BadRequestError(ACC_FX.MSG_NOT_MONTH_END)
        documents = await _open_documents(books, body.period_end, tx)
        if not documents:
            raise BadRequestError(ACC_FX.MSG_NOTHING_TO_REVALUE.format(date=body.period_end))
        rates: dict[str, Decimal] = {code: fx.clean_rate(rate) for code, rate in body.rates.items() if rate > 0}
        lines = []
        for document, doc_type in documents:
            if document.currency_code not in rates:
                rates[document.currency_code] = await fx.rate_on(books, document.currency_code, body.period_end, tx)
            lines.append(revalue(document, doc_type, rates[document.currency_code]))
        return lines
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _out(
    books: Books, row: AccFxRevaluation | None, lines: list[AccFxRevaluationLine], period_end: dt.date
) -> s.RevaluationOut:
    """The run (or a preview, without `row`) with each document's customer or vendor name."""
    m = Meter(ACC_FX.METER_REVALUATION_OUT)
    try:
        customers = {c.id: c.name for c in await query.fetch_all(AccCustomer, _company(books))}
        vendors = {v.id: v.name for v in await query.fetch_all(AccVendor, _company(books))}
        outs = [
            s.RevaluationLineOut.of(
                x, customers.get(x.customer_id or TEXT.EMPTY) or vendors.get(x.vendor_id or TEXT.EMPTY) or TEXT.EMPTY
            )
            for x in lines
        ]
        if row is not None:
            return s.RevaluationOut.of(row, outs)
        return s.RevaluationOut(
            period_end=period_end, total_difference=net_gain(lines), document_count=len(lines), lines=outs
        )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def preview(books: Books, body: s.RevaluationIn) -> s.RevaluationOut:
    """What a revaluation would post; nothing is saved."""
    m = Meter(ACC_FX.METER_REVALUATION_PREVIEW)
    try:
        return await _out(books, None, await _work_out(books, body), body.period_end)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def post(books: Books, body: s.RevaluationIn) -> s.RevaluationOut:
    """Posts the revaluation on the month end and its reversal on the next day."""
    m = Meter(ACC_FX.METER_REVALUATION_POST)
    try:
        async with db.transaction() as tx:
            done = await query.fetch_one(
                AccFxRevaluation,
                _company(books, query.eq(COL.PERIOD_END, body.period_end), query.eq(COL.STATUS, ACCOUNTS.POSTED)),
                tx=tx,
            )
            if done is not None:
                raise ConflictError(ACC_FX.MSG_REVALUED.format(date=body.period_end, number=done.number))
            lines = await _work_out(books, body, tx)
            revaluation_id = new_id(IDS.ACC_FX_REVALUATION_PREFIX)
            number = await engine.next_number(tx, books, ACCOUNTS.FX_REVALUATION)
            accounts = await engine.system_accounts(books, tx=tx)
            receivables, payables = accounts[ACCOUNTS.SYS_RECEIVABLES].id, accounts[ACCOUNTS.SYS_PAYABLES].id
            gain_loss = await engine.fx_account(tx, books, ACCOUNTS.SYS_FX_UNREALISED)
            gain = net_gain(lines)
            await query.insert(
                AccFxRevaluation,
                dict(
                    id=revaluation_id, company_id=books.company_id, period_end=body.period_end, number=number,
                    status=ACCOUNTS.POSTED, total_difference=gain, document_count=len(lines),
                ),
                actor=books.actor,
                tx=tx,
            )  # fmt: skip
            for line in lines:
                await query.insert(
                    AccFxRevaluationLine, line.model_copy(update={COL.REVALUATION_ID: revaluation_id}).model_dump(),
                    actor=books.actor, tx=tx,
                )  # fmt: skip
            posting = entry_lines(lines, receivables, payables, gain_loss)
            if posting:
                await engine.post(
                    tx, books, date=body.period_end, doc_type=ACCOUNTS.FX_REVALUATION, source_id=revaluation_id,
                    number=number, narration=ACC_FX.NARRATION_REVALUE.format(date=body.period_end), lines=posting,
                )  # fmt: skip
                # Posted as its own entry (not a reversal), so cancelling the run reverses both.
                await engine.post(
                    tx, books, date=body.period_end + dt.timedelta(days=1), doc_type=ACCOUNTS.FX_REVALUATION,
                    source_id=revaluation_id, number=number,
                    narration=ACC_FX.NARRATION_REVERSE.format(date=body.period_end),
                    lines=entry_lines(lines, receivables, payables, gain_loss, reverse=True),
                )  # fmt: skip
            details = ACC_FX.DETAILS_REVALUED.format(count=len(lines), amount=gain)
            await fx._log(books, ACTION.CREATED, ACC_FX.TARGET_REVALUATION.format(date=body.period_end), tx, details)
        return await get(books, revaluation_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def get(books: Books, revaluation_id: str) -> s.RevaluationOut:
    m = Meter(ACC_FX.METER_REVALUATION_GET)
    try:
        row = await query.fetch_one(AccFxRevaluation, _company(books, query.eq(COL.ID, revaluation_id)))
        if row is None:
            raise NotFoundError(ACC_FX.MSG_REVALUATION_NOT_FOUND)
        lines = await query.fetch_all(AccFxRevaluationLine, [query.eq(COL.REVALUATION_ID, row.id)])
        return await _out(books, row, lines, row.period_end)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def list_all(books: Books) -> list[s.RevaluationOut]:
    m = Meter(ACC_FX.METER_REVALUATIONS)
    try:
        rows = await query.fetch_all(AccFxRevaluation, _company(books), order_by=[(COL.PERIOD_END, True)])
        return [s.RevaluationOut.of(r, []) for r in rows]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def cancel(books: Books, revaluation_id: str, body: s.RevaluationCancelIn) -> s.RevaluationOut:
    """Reverses both entries of a revaluation, so the month can be revalued again."""
    m = Meter(ACC_FX.METER_REVALUATION_CANCEL)
    try:
        async with db.transaction() as tx:
            row = await query.fetch_one(AccFxRevaluation, _company(books, query.eq(COL.ID, revaluation_id)), tx=tx)
            if row is None:
                raise NotFoundError(ACC_FX.MSG_REVALUATION_NOT_FOUND)
            if row.status != ACCOUNTS.POSTED:
                raise ConflictError(ACC_FX.MSG_REVALUATION_NOT_FOUND)
            await engine.reverse_entries(tx, books, row.id, row.number)
            await query.update(
                AccFxRevaluation, dict(status=ACCOUNTS.CANCELLED), [query.eq(COL.ID, row.id)], actor=books.actor, tx=tx
            )
            details = ACC_FX.DETAILS_CANCELLED.format(reason=body.reason.strip())
            await fx._log(books, ACTION.CANCELLED, ACC_FX.TARGET_REVALUATION.format(date=row.period_end), tx, details)
        return await get(books, revaluation_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
