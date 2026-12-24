"""Renumbering journal vouchers, payments and receipts (Admin only).

A run takes one series and a start date. Every document of that series dated on or after the date gets a new
number in date order (then in the order it was entered), continuing from the numbers used before the date.
Cancelled documents keep their place. The number changes on the document and on its ledger entries (the posting
and any reversal) together, every change is kept in ACC_RENUMBER, and the series continues after the last new
number. Nothing dated on or before the lock date is touched.
"""

from src.app.api.accounts import engine
from src.app.api.accounts.access import Books
from src.app.api.accounts.renumber import schemas as s
from src.app.api.common import activity
from src.core.artifacts.constants.default import ACC_RENUMBER, ACCOUNTS, ACTION, COL, IDS, MODULE_NAME, ROLE, TEXT
from src.core.exceptions import BadRequestError, ForbiddenError, NotFoundError
from src.core.lib import db, query
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models.accounts import (
    AccJournalEntry,
    AccNumberSeries,
    AccReceipt,
    AccRenumber,
    AccVendorPayment,
    AccVoucher,
)

_MODELS: dict[str, type[query.Entity]] = {
    ACC_RENUMBER.SOURCE_RECEIPT: AccReceipt,
    ACC_RENUMBER.SOURCE_VENDOR_PAYMENT: AccVendorPayment,
}


def _assert_admin(books: Books) -> None:
    """Renumbering is authorised by the company Admin only, not by Accountants. Pure."""
    if books.caller.role != ROLE.ADMIN:
        raise ForbiddenError(ACC_RENUMBER.MSG_ADMIN_ONLY)


def _sequence(number: str, prefix: str) -> int:
    """The running number in `BP-00042` (42), or 0 when the number is not from this series. Pure."""
    # R07: technical - reads the counter out of a number this series generated; decides nothing about the document
    tail = number[len(prefix) :] if number.startswith(prefix) else TEXT.EMPTY
    return int(tail) if tail.isdigit() else 0


async def _docs(books: Books, doc_type: str, tx: query.Runner) -> list[s.RenumberDoc]:
    m = Meter(ACC_RENUMBER.METER_DOCS)
    try:
        binds = dict(company_id=books.company_id, doc_type=doc_type)
        runner = tx if tx is not None else db
        return await runner.fetch_all_as(s.RenumberDoc, ACC_RENUMBER.SQL_DOCS, binds, name=ACC_RENUMBER.METER_DOCS)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _plan(books: Books, body: s.RenumberIn, series: AccNumberSeries, tx: query.Runner) -> s.RenumberPlanOut:
    """What a run would do: every document from the start date with its old and new number."""
    m = Meter(ACC_RENUMBER.METER_PLAN)
    try:
        settings = await engine.get_settings(books, tx=tx)
        if settings.lock_date and body.date_from <= settings.lock_date:
            raise BadRequestError(ACC_RENUMBER.MSG_LOCKED.format(lock=settings.lock_date.isoformat()))
        docs = await _docs(books, body.doc_type, tx)
        before = [d for d in docs if d.doc_date < body.date_from]
        after = [d for d in docs if d.doc_date >= body.date_from]
        minimum = max((_sequence(d.number, series.prefix) for d in before), default=0) + 1
        start = body.start_number or minimum
        if start < minimum:
            raise BadRequestError(
                ACC_RENUMBER.MSG_START_TOO_LOW.format(minimum=minimum, date=body.date_from.isoformat())
            )
        rows = [
            s.RenumberRowOut(
                id=d.id, source=d.source, description=d.description, doc_date=d.doc_date, status=d.status,
                amount=d.amount, old_number=d.number,
                new_number=series.prefix + str(start + i).zfill(series.padding),
            )
            for i, d in enumerate(after)
        ]  # fmt: skip
        return s.RenumberPlanOut(
            doc_type=series.doc_type, label=series.label, prefix=series.prefix, date_from=body.date_from,
            start_number=start, next_number=start + len(rows) if rows else series.next_number,
            changed=sum(1 for r in rows if r.old_number != r.new_number), rows=rows,
        )  # fmt: skip
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _series(books: Books, doc_type: str, tx: query.Runner) -> AccNumberSeries:
    m = Meter(ACC_RENUMBER.METER_SERIES)
    try:
        series = await query.fetch_one(
            AccNumberSeries, [query.eq(COL.COMPANY_ID, books.company_id), query.eq(COL.DOC_TYPE, doc_type)], tx=tx
        )
        if series is None:
            raise NotFoundError(ACCOUNTS.MSG_NO_SERIES.format(doc_type=doc_type))
        return series
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def preview(books: Books, body: s.RenumberIn) -> s.RenumberPlanOut:
    m = Meter(ACC_RENUMBER.METER_PREVIEW)
    try:
        _assert_admin(books)
        return await _plan(books, body, await _series(books, body.doc_type, None), None)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _set_number(books: Books, row: s.RenumberRowOut, number: str, tx: query.Runner) -> None:
    """Gives the document (receipt, vendor payment or voucher) a number."""
    m = Meter(ACC_RENUMBER.METER_SET_NUMBER)
    try:
        model = _MODELS.get(row.source, AccVoucher)
        conds = [query.eq(COL.COMPANY_ID, books.company_id), query.eq(COL.ID, row.id)]
        await query.update(model, {COL.NUMBER: number}, conds, actor=books.actor, tx=tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def apply(books: Books, body: s.RenumberIn) -> s.RenumberResultOut:
    """Runs the renumbering in one transaction, with the series locked so no new document takes a number meanwhile."""
    m = Meter(ACC_RENUMBER.METER_APPLY)
    try:
        _assert_admin(books)
        async with db.transaction() as tx:
            await tx.fetch_one(
                ACCOUNTS.SQL_LOCK_SERIES,
                dict(company_id=books.company_id, doc_type=body.doc_type),
                name=ACC_RENUMBER.METER_APPLY,
            )
            series = await _series(books, body.doc_type, tx)
            plan = await _plan(books, body, series, tx)
            changed = [r for r in plan.rows if r.old_number != r.new_number]
            if not changed:
                return s.RenumberResultOut(changed=0, next_number=series.next_number)
            # Two passes: park every number first, so swapping BP-00007 and BP-00008 never collides.
            for row in changed:
                await _set_number(books, row, ACC_RENUMBER.TEMP_NUMBER.format(id=row.id), tx)
            run_id = new_id(IDS.ACC_RENUMBER_RUN_PREFIX)
            for row in changed:
                await _set_number(books, row, row.new_number, tx)
                await query.update(
                    AccJournalEntry, {COL.NUMBER: row.new_number},
                    [query.eq(COL.COMPANY_ID, books.company_id), query.eq(COL.SOURCE_ID, row.id)],
                    actor=books.actor, tx=tx,
                )  # fmt: skip
                await query.insert(
                    AccRenumber,
                    dict(
                        id=new_id(IDS.ACC_RENUMBER_PREFIX), company_id=books.company_id, run_id=run_id,
                        doc_type=body.doc_type, source_id=row.id, doc_date=row.doc_date,
                        old_number=row.old_number, new_number=row.new_number,
                    ),
                    actor=books.actor,
                    tx=tx,
                )  # fmt: skip
            await query.update(
                AccNumberSeries, {COL.NEXT_NUMBER: plan.next_number}, [query.eq(COL.ID, series.id)],
                actor=books.actor, tx=tx,
            )  # fmt: skip
            await activity.record(
                books.caller, action=ACTION.UPDATED, module=MODULE_NAME.ACCOUNTS,
                target=ACC_RENUMBER.TARGET.format(label=plan.label),
                details=ACC_RENUMBER.DETAIL.format(
                    count=len(changed), date=body.date_from.isoformat(),
                    first=plan.rows[0].new_number, last=plan.rows[-1].new_number,
                ),
                company_id=books.company_id, tx=tx,
            )  # fmt: skip
            return s.RenumberResultOut(run_id=run_id, changed=len(changed), next_number=plan.next_number)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def history(books: Books, search: str | None) -> list[s.RenumberHistoryOut]:
    """Past changes, newest first; `search` finds an old or new number, e.g. one quoted from an old printout."""
    m = Meter(ACC_RENUMBER.METER_HISTORY)
    try:
        _assert_admin(books)
        rows = await query.fetch_all(
            AccRenumber,
            [
                query.eq(COL.COMPANY_ID, books.company_id),
                query.search([COL.OLD_NUMBER, COL.NEW_NUMBER], search),
            ],
            order_by=[(COL.CREATION_DATE, True), (COL.NEW_NUMBER, False)],
        )
        return [
            s.RenumberHistoryOut(
                run_id=r.run_id, doc_type=r.doc_type, source_id=r.source_id, doc_date=r.doc_date,
                old_number=r.old_number, new_number=r.new_number, created_by=r.created_by,
                creation_date=r.creation_date,
            )
            for r in rows[: ACC_RENUMBER.HISTORY_LIMIT]
        ]  # fmt: skip
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
