"""The accounting rules every Accounts document goes through (ACCOUNTS_API 5): numbering, double-entry
posting, reversal and weighted-average stock. Mirrors the frontend mock's `engine.ts`.

Every function takes the caller's `Books` and the open transaction `tx` (`async with db.transaction()`),
so a document, its journal entry, stock movements and the next number commit or roll back together.

    async with db.transaction() as tx:
        number = await engine.next_number(tx, books, ACCOUNTS.SALES_INVOICE)
        item = await engine.lock_item(tx, books, item_id)
        cost = await engine.stock_out(tx, books, item, qty, meta)
        await engine.post(tx, books, date=..., doc_type=..., source_id=..., number=number, narration=..., lines=[...])
"""

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from src.app.api.accounts.access import Books
from src.core.artifacts.constants.default import ACC_FX, ACCOUNTS, COL, IDS, STATE, TEXT
from src.core.exceptions import BadRequestError, ConflictError, NotFoundError
from src.core.lib import db, query
from src.core.lib.money import ZERO, average_cost, line_amount, round3, to_decimal
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models.accounts import (
    AccAccount,
    AccAllocation,
    AccCreditNote,
    AccItem,
    AccJob,
    AccJournalEntry,
    AccJournalLine,
    AccNumberSeries,
    AccPurchaseBill,
    AccPurchaseReturn,
    AccReceipt,
    AccSalesInvoice,
    AccSettings,
    AccStockMovement,
    AccVehicle,
    AccVendorPayment,
)
from src.db.models.attendance import Employee


@dataclass(frozen=True)
class EntryLine:
    """One side of a journal entry. A line has a debit or a credit, not both."""

    account_id: str
    debit: Decimal = ZERO
    credit: Decimal = ZERO
    customer_id: str | None = None
    vendor_id: str | None = None
    job_id: str | None = None
    employee_id: str | None = None
    vehicle_id: str | None = None
    memo: str | None = None


@dataclass(frozen=True)
class ExpenseTags:
    """The employee and vehicle an expense line is for (travel, fuel, maintenance). Either, both or neither."""

    employee_id: str | None = None
    vehicle_id: str | None = None


@dataclass(frozen=True)
class MovementMeta:
    """What a stock movement records about the document that caused it."""

    date: dt.date
    doc_type: str
    source_id: str
    number: str
    party_name: str | None = None


# ── Settings, numbers and accounts ───────────────────────────────────────────


async def get_settings(books: Books, *, tx: query.Runner = None) -> AccSettings:
    m = Meter(ACCOUNTS.METER_SETTINGS)
    try:
        row = await query.fetch_one(AccSettings, [query.eq(COL.COMPANY_ID, books.company_id)], tx=tx)
        if row is None:
            raise NotFoundError(ACCOUNTS.MSG_NOT_PERMITTED)
        return row
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def assert_open_period(tx: query.Runner, books: Books, date: dt.date) -> None:
    """409 PERIOD_LOCKED when the books are locked up to or past `date`."""
    m = Meter(ACCOUNTS.METER_ASSERT_OPEN)
    try:
        settings = await get_settings(books, tx=tx)
        if settings.lock_date and date <= settings.lock_date:
            raise ConflictError(
                ACCOUNTS.MSG_PERIOD_LOCKED.format(date=settings.lock_date.isoformat()), code=ACCOUNTS.CODE_PERIOD_LOCKED
            )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def next_number(tx: query.Runner, books: Books, doc_type: str) -> str:
    """Takes the next number of a series (`INV-00042`). The series row is locked, so numbers are gapless."""
    m = Meter(ACCOUNTS.METER_NEXT_NUMBER)
    try:
        row = await tx.fetch_one(
            ACCOUNTS.SQL_LOCK_SERIES,
            dict(company_id=books.company_id, doc_type=doc_type),
            name=ACCOUNTS.METER_NEXT_NUMBER,
        )
        if row is None:
            raise BadRequestError(ACCOUNTS.MSG_NO_SERIES.format(doc_type=doc_type))
        number = str(row[COL.PREFIX]) + str(row[COL.NEXT_NUMBER]).zfill(row[COL.PADDING])
        await query.update(
            AccNumberSeries,
            {COL.NEXT_NUMBER: row[COL.NEXT_NUMBER] + 1},
            [query.eq(COL.ID, row[COL.ID])],
            actor=books.actor,
            tx=tx,
        )
        return number
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def system_accounts(books: Books, *, tx: query.Runner = None) -> dict[str, AccAccount]:
    """The posting engine's accounts by system key (CASH, RECEIVABLES, ...)."""
    m = Meter(ACCOUNTS.METER_SYSTEM_ACCOUNTS)
    try:
        rows = await query.fetch_all(
            AccAccount, [query.eq(COL.COMPANY_ID, books.company_id), query.not_null(COL.SYSTEM_KEY)], tx=tx
        )
        found = {row.system_key: row for row in rows if row.system_key}
        for key in (
            ACCOUNTS.SYS_RECEIVABLES, ACCOUNTS.SYS_PAYABLES, ACCOUNTS.SYS_INVENTORY, ACCOUNTS.SYS_OPENING_EQUITY,
            ACCOUNTS.SYS_SALES, ACCOUNTS.SYS_SALES_RETURNS, ACCOUNTS.SYS_SERVICE_INCOME, ACCOUNTS.SYS_COGS,
            ACCOUNTS.SYS_PURCHASES_EXPENSE, ACCOUNTS.SYS_STOCK_ADJUSTMENT,
        ):  # fmt: skip
            if key not in found:
                raise BadRequestError(ACCOUNTS.MSG_NO_SYSTEM_ACCOUNT.format(key=key))
        return found
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Journal ──────────────────────────────────────────────────────────────────


async def post(
    tx: query.Runner,
    books: Books,
    *,
    date: dt.date,
    doc_type: str,
    source_id: str,
    number: str,
    narration: str,
    lines: list[EntryLine],
    reversal_of: str | None = None,
) -> str:
    """Posts a balanced entry and returns its id. Zero lines are dropped; debits must equal credits."""
    m = Meter(ACCOUNTS.METER_POST)
    try:
        await assert_open_period(tx, books, date)
        kept = [line for line in lines if line.debit != 0 or line.credit != 0]
        if len(kept) < ACCOUNTS.MIN_ENTRY_LINES:
            raise BadRequestError(ACCOUNTS.MSG_ENTRY_LINES)
        accounts = {
            a.id: a
            for a in await query.fetch_all(
                AccAccount,
                [query.eq(COL.COMPANY_ID, books.company_id), query.in_(COL.ID, sorted({x.account_id for x in kept}))],
                tx=tx,
            )
        }
        for line in kept:
            if line.debit < 0 or line.credit < 0:
                raise BadRequestError(ACCOUNTS.MSG_NEGATIVE)
            if line.debit and line.credit:
                raise BadRequestError(ACCOUNTS.MSG_BOTH_SIDES)
            account = accounts.get(line.account_id)
            if account is None:
                raise BadRequestError(ACCOUNTS.MSG_ACCOUNT_NOT_FOUND)
            if account.is_group:
                raise BadRequestError(ACCOUNTS.MSG_ACCOUNT_IS_GROUP.format(name=account.name))
            if account.status != STATE.ACTIVE and reversal_of is None:
                raise BadRequestError(ACCOUNTS.MSG_ACCOUNT_INACTIVE.format(name=account.name))
        debit = round3(sum((x.debit for x in kept), ZERO))
        credit = round3(sum((x.credit for x in kept), ZERO))
        if debit != credit:
            raise BadRequestError(
                ACCOUNTS.MSG_UNBALANCED.format(debit=debit, credit=credit), code=ACCOUNTS.CODE_UNBALANCED
            )
        entry_id = new_id(IDS.ACC_ENTRY_PREFIX)
        await query.insert(
            AccJournalEntry,
            dict(
                id=entry_id, company_id=books.company_id, entry_date=date, doc_type=doc_type, source_id=source_id,
                number=number, narration=narration, reversal_of=reversal_of,
            ),
            actor=books.actor,
            tx=tx,
        )  # fmt: skip
        for position, line in enumerate(kept, start=1):
            await query.insert(
                AccJournalLine,
                dict(
                    id=new_id(IDS.ACC_ENTRY_LINE_PREFIX), company_id=books.company_id, entry_id=entry_id,
                    line_no=position,
                    account_id=line.account_id, debit=line.debit, credit=line.credit, customer_id=line.customer_id,
                    vendor_id=line.vendor_id, job_id=line.job_id, employee_id=line.employee_id,
                    vehicle_id=line.vehicle_id, memo=line.memo,
                ),
                actor=books.actor,
                tx=tx,
            )  # fmt: skip
        return entry_id
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def reverse_entries(tx: query.Runner, books: Books, source_id: str, number: str) -> None:
    """Cancels a document's postings with equal and opposite entries dated `max(today, original date)`.
    Posted entries are never edited or deleted."""
    m = Meter(ACCOUNTS.METER_REVERSE)
    try:
        originals = await query.fetch_all(
            AccJournalEntry,
            [
                query.eq(COL.COMPANY_ID, books.company_id),
                query.eq(COL.SOURCE_ID, source_id),
                query.is_null(COL.REVERSAL_OF),
            ],
            order_by=[(COL.ENTRY_DATE, False), (COL.ID, False)],
            tx=tx,
        )
        for original in originals:
            if await query.exists(AccJournalEntry, [query.eq(COL.REVERSAL_OF, original.id)], tx=tx):
                continue
            rows = await query.fetch_all(
                AccJournalLine, [query.eq(COL.ENTRY_ID, original.id)], order_by=[(COL.LINE_NO, False)], tx=tx
            )
            await post(
                tx,
                books,
                date=max(dt.date.today(), original.entry_date),
                doc_type=original.doc_type,
                source_id=source_id,
                number=number,
                narration=ACCOUNTS.NARRATION_CANCELLED.format(narration=original.narration),
                reversal_of=original.id,
                lines=[
                    EntryLine(
                        account_id=r.account_id, debit=r.credit, credit=r.debit, customer_id=r.customer_id,
                        vendor_id=r.vendor_id, job_id=r.job_id, employee_id=r.employee_id,
                        vehicle_id=r.vehicle_id, memo=r.memo,
                    )
                    for r in rows
                ],
            )  # fmt: skip
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def party_balance(
    books: Books, account_id: str, party_id: str, *, customer: bool, as_of: dt.date | None = None
) -> Decimal:
    """A party's postings on a control account, debit minus credit (customer: what they owe; vendor: negative)."""
    m = Meter(ACCOUNTS.METER_BALANCE)
    try:
        sql = ACCOUNTS.SQL_BALANCE_CUSTOMER if customer else ACCOUNTS.SQL_BALANCE_VENDOR
        value = await db.fetch_value(
            sql,
            dict(company_id=books.company_id, account_id=account_id, party_id=party_id, as_of=as_of),
            name=ACCOUNTS.METER_BALANCE,
        )
        return to_decimal(value)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Stock (weighted average cost) ────────────────────────────────────────────


async def lock_item(tx: query.Runner, books: Books, item_id: str) -> AccItem:
    """Reads an item `FOR UPDATE`, so two documents cannot oversell the same stock."""
    m = Meter(ACCOUNTS.METER_LOCK_ITEM)
    try:
        item = await tx.fetch_one_as(
            AccItem,
            ACCOUNTS.SQL_LOCK_ITEM,
            dict(id=item_id, company_id=books.company_id),
            name=ACCOUNTS.METER_LOCK_ITEM,
        )
        if item is None:
            raise NotFoundError(ACCOUNTS.MSG_ITEM_NOT_FOUND)
        return item
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _record(
    tx: query.Runner, books: Books, item: AccItem, qty: Decimal, unit_cost: Decimal, meta: MovementMeta
) -> None:
    await query.insert(
        AccStockMovement,
        dict(
            id=new_id(IDS.ACC_MOVEMENT_PREFIX), company_id=books.company_id, item_id=item.id, move_date=meta.date,
            doc_type=meta.doc_type, source_id=meta.source_id, number=meta.number, qty=qty, unit_cost=unit_cost,
            balance_qty=item.stock_qty, party_name=meta.party_name,
        ),
        actor=books.actor,
        tx=tx,
    )  # fmt: skip


async def stock_in(
    tx: query.Runner, books: Books, item: AccItem, qty: Decimal, unit_cost: Decimal, meta: MovementMeta
) -> AccItem:
    """Receives stock at a unit cost and re-averages the item's cost. Returns the updated item."""
    m = Meter(ACCOUNTS.METER_STOCK_IN)
    try:
        if item.kind != ACCOUNTS.KIND_STOCK or qty <= 0:
            return item
        new_cost = average_cost(item.stock_qty, item.avg_cost, qty, unit_cost)
        item = item.model_copy(update={COL.STOCK_QTY: item.stock_qty + qty, COL.AVG_COST: new_cost})
        await query.update(
            AccItem,
            {COL.STOCK_QTY: item.stock_qty, COL.AVG_COST: item.avg_cost},
            [query.eq(COL.ID, item.id)],
            actor=books.actor,
            tx=tx,
        )
        await _record(tx, books, item, qty, unit_cost, meta)
        return item
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def stock_out(
    tx: query.Runner, books: Books, item: AccItem, qty: Decimal, meta: MovementMeta
) -> tuple[AccItem, Decimal]:
    """Issues stock at the current average cost. Returns the updated item and that cost per unit.
    409 INSUFFICIENT_STOCK when negative stock is off and there is not enough."""
    m = Meter(ACCOUNTS.METER_STOCK_OUT)
    try:
        if item.kind != ACCOUNTS.KIND_STOCK or qty <= 0:
            return item, (item.avg_cost if item.kind == ACCOUNTS.KIND_STOCK else item.purchase_price)
        settings = await get_settings(books, tx=tx)
        if not settings.allow_negative_stock and item.stock_qty < qty:
            raise ConflictError(
                ACCOUNTS.MSG_NO_STOCK.format(
                    code=item.code,
                    name=item.name_en,
                    available=format(item.stock_qty.normalize(), ACCOUNTS.FMT_PLAIN),
                    uom=item.uom,
                    needed=format(qty.normalize(), ACCOUNTS.FMT_PLAIN),
                ),
                code=ACCOUNTS.CODE_INSUFFICIENT_STOCK,
            )
        unit_cost = item.avg_cost
        item = item.model_copy(update={COL.STOCK_QTY: item.stock_qty - qty})
        await query.update(
            AccItem, {COL.STOCK_QTY: item.stock_qty}, [query.eq(COL.ID, item.id)], actor=books.actor, tx=tx
        )
        await _record(tx, books, item, -qty, unit_cost, meta)
        return item, unit_cost
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def stock_out_at_cost(
    tx: query.Runner, books: Books, item: AccItem, qty: Decimal, unit_cost: Decimal, meta: MovementMeta
) -> AccItem:
    """Takes stock back out at a specific cost (cancelling a receipt of goods) and re-averages the rest."""
    m = Meter(ACCOUNTS.METER_STOCK_OUT_AT_COST)
    try:
        if item.kind != ACCOUNTS.KIND_STOCK or qty <= 0:
            return item
        settings = await get_settings(books, tx=tx)
        if not settings.allow_negative_stock and item.stock_qty < qty:
            raise ConflictError(
                ACCOUNTS.MSG_NO_STOCK_REVERSE.format(code=item.code), code=ACCOUNTS.CODE_INSUFFICIENT_STOCK
            )
        remaining = line_amount(item.stock_qty, item.avg_cost) - line_amount(qty, unit_cost)
        new_qty = item.stock_qty - qty
        new_cost = max(ZERO, round3(remaining / new_qty)) if new_qty > 0 else item.avg_cost
        item = item.model_copy(update={COL.STOCK_QTY: new_qty, COL.AVG_COST: new_cost})
        await query.update(
            AccItem,
            {COL.STOCK_QTY: item.stock_qty, COL.AVG_COST: item.avg_cost},
            [query.eq(COL.ID, item.id)],
            actor=books.actor,
            tx=tx,
        )
        await _record(tx, books, item, -qty, unit_cost, meta)
        return item
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Documents ────────────────────────────────────────────────────────────────


async def open_job(tx: query.Runner, books: Books, job_id: str | None) -> AccJob | None:
    """The job on a new document: it must exist in this company and be open (409 JOB_CLOSED)."""
    m = Meter(ACCOUNTS.METER_BUILD_LINES)
    try:
        if not job_id:
            return None
        job = await query.fetch_one(
            AccJob, [query.eq(COL.ID, job_id), query.eq(COL.COMPANY_ID, books.company_id)], tx=tx
        )
        if job is None:
            raise NotFoundError(ACCOUNTS.MSG_JOB_NOT_FOUND)
        if job.status != ACCOUNTS.OPEN:
            raise ConflictError(ACCOUNTS.MSG_JOB_CLOSED.format(code=job.code), code=ACCOUNTS.CODE_JOB_CLOSED)
        return job
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def expense_tags(
    tx: query.Runner,
    books: Books,
    account: AccAccount,
    employee_id: str | None,
    vehicle_id: str | None,
    label: str,
) -> ExpenseTags:
    """Checks the employee and vehicle of a new line: only an expense account takes them (the report reads expenses
    only, so a tag elsewhere would never show), both must belong to this company, and the vehicle must be active.
    Empty values mean no tag."""
    m = Meter(ACCOUNTS.METER_EXPENSE_TAGS)
    try:
        employee_id = employee_id or None
        vehicle_id = vehicle_id or None
        if (employee_id or vehicle_id) and account.type != ACCOUNTS.EXPENSE:
            raise BadRequestError(ACCOUNTS.MSG_TAG_NOT_EXPENSE.format(label=label, name=account.name))
        mine = [query.eq(COL.COMPANY_ID, books.company_id)]
        if employee_id and not await query.exists(Employee, [query.eq(COL.ID, employee_id), *mine], tx=tx):
            raise BadRequestError(ACCOUNTS.MSG_TAG_EMPLOYEE.format(label=label))
        if vehicle_id:
            vehicle = await query.fetch_one(AccVehicle, [query.eq(COL.ID, vehicle_id), *mine], tx=tx)
            if vehicle is None:
                raise BadRequestError(ACCOUNTS.MSG_TAG_VEHICLE.format(label=label))
            if vehicle.status != STATE.ACTIVE:
                raise BadRequestError(ACCOUNTS.MSG_TAG_VEHICLE_INACTIVE.format(label=label, code=vehicle.code))
        return ExpenseTags(employee_id=employee_id, vehicle_id=vehicle_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def payment_status(total: Decimal, paid: Decimal, due_date: dt.date) -> str:
    """PAID, OVERDUE, PARTIAL or UNPAID for a posted invoice or bill. Pure, no I/O."""
    if paid >= total:
        return ACCOUNTS.PAID
    if due_date < dt.date.today():
        return ACCOUNTS.OVERDUE
    return ACCOUNTS.PARTIAL if paid > 0 else ACCOUNTS.UNPAID


async def cutover_date(books: Books, *, tx: query.Runner = None) -> dt.date:
    """The company's cut-over: the date of its earliest OPENING entry, else today (spec 6.1)."""
    m = Meter(ACCOUNTS.METER_CUTOVER)
    try:
        value = await (tx or db).fetch_value(
            ACCOUNTS.SQL_CUTOVER,
            dict(company_id=books.company_id, doc_type=ACCOUNTS.OPENING),
            name=ACCOUNTS.METER_CUTOVER,
        )
        return value or dt.date.today()
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Allocations: money and credit matched to invoices and bills ──────────────


def _allocation_models(payment_type: str, document_type: str) -> tuple[type, str | None, type, str]:
    """(payment model, its `allocated` column or None, document model, document `paid` column). Pure lookup."""
    document = (AccSalesInvoice, COL.PAID) if document_type == ACCOUNTS.DOC_INVOICE else (AccPurchaseBill, COL.PAID)
    sources = {
        ACCOUNTS.ALLOC_RECEIPT: (AccReceipt, None),
        ACCOUNTS.ALLOC_VENDOR_PAYMENT: (AccVendorPayment, None),
        ACCOUNTS.ALLOC_CREDIT_NOTE: (AccCreditNote, COL.ALLOCATED),
        ACCOUNTS.ALLOC_PURCHASE_RETURN: (AccPurchaseReturn, COL.ALLOCATED),
    }
    source_model, source_column = sources[payment_type]
    return source_model, source_column, document[0], document[1]


def allocation_narrations(wanted: Sequence[Any]) -> dict[str, str]:
    """Narration per invoice or bill from the allocations a receipt or payment was sent with; blanks are dropped.
    Pure, runs inside the caller's try."""
    return {a.document_id: a.narration.strip() for a in wanted if a.narration and a.narration.strip()}


async def allocate(
    tx: query.Runner,
    books: Books,
    *,
    payment_type: str,
    payment_id: str,
    document_type: str,
    document_id: str,
    amount: Decimal,
    narration: str | None = None,
    fx_amount: Decimal | None = None,
    date: dt.date | None = None,
) -> None:
    """Matches `amount` (KWD) of a receipt / payment / credit note / purchase return to an invoice or bill: records
    the allocation, raises the document's `paid` and (credit notes, purchase returns) the source's `allocated`.

    A foreign-currency document also counts `fx_amount` (its currency; worked out at its rate when not given)
    towards `fx_paid`. When that settles it in full, the KWD still open on it (the effect of different rates) is
    booked to realised exchange gain / loss on `date` and kept on the allocation, so releasing it reverses that too."""
    m = Meter(ACCOUNTS.METER_ALLOCATE)
    try:
        _, source_column, document_model, paid_column = _allocation_models(payment_type, document_type)
        document = await query.fetch_one(document_model, [query.eq(COL.ID, document_id)], tx=tx)
        allocation_id = new_id(IDS.ACC_ALLOCATION_PREFIX)
        paid = getattr(document, paid_column) + amount
        values: dict[str, Any] = {paid_column: paid}
        adjustment = ZERO
        if _foreign(document):
            fx_amount = fx_amount if fx_amount is not None else round3(amount / document.exchange_rate)
            fx_paid = document.fx_paid + fx_amount
            values[COL.FX_PAID] = fx_paid
            if fx_paid >= (document.fx_total or ZERO) and paid != document.total:
                adjustment = document.total - paid
                values[paid_column] = document.total
                await _settle_difference(
                    tx, books, document, document_type, allocation_id, adjustment, date or dt.date.today()
                )
        await query.insert(
            AccAllocation,
            dict(
                id=allocation_id, company_id=books.company_id, payment_type=payment_type,
                payment_id=payment_id, document_type=document_type, document_id=document_id, amount=amount,
                narration=narration, fx_amount=fx_amount if _foreign(document) else None, fx_adjustment=adjustment,
            ),
            actor=books.actor,
            tx=tx,
        )  # fmt: skip
        await query.update(document_model, values, [query.eq(COL.ID, document_id)], actor=books.actor, tx=tx)
        if source_column:
            source_model = _allocation_models(payment_type, document_type)[0]
            source = await query.fetch_one(source_model, [query.eq(COL.ID, payment_id)], tx=tx)
            await query.update(
                source_model, {source_column: getattr(source, source_column) + amount}, [query.eq(COL.ID, payment_id)],
                actor=books.actor, tx=tx,
            )  # fmt: skip
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def _foreign(document: Any) -> bool:
    """A foreign-currency invoice or bill. Pure, no I/O."""
    code = getattr(document, COL.CURRENCY_CODE, None)
    return bool(code) and code != ACC_FX.BASE and document.fx_total is not None


async def _settle_difference(
    tx: query.Runner, books: Books, document: Any, document_type: str, allocation_id: str, open_kwd: Decimal,
    day: dt.date,
) -> None:  # fmt: skip
    """Closes the KWD left on a foreign document its own currency has fully settled. An invoice with KWD still open
    was settled at lower rates (loss); a bill with KWD still owed was paid at lower rates (gain)."""
    m = Meter(ACCOUNTS.METER_FX_SETTLE)
    try:
        accounts = await system_accounts(books, tx=tx)
        gain_loss = await fx_account(tx, books, ACCOUNTS.SYS_FX_REALISED)
        invoice = document_type == ACCOUNTS.DOC_INVOICE
        party = dict(customer_id=document.customer_id) if invoice else dict(vendor_id=document.vendor_id)
        control = accounts[ACCOUNTS.SYS_RECEIVABLES if invoice else ACCOUNTS.SYS_PAYABLES].id
        amount = abs(open_kwd)
        # Invoice: open > 0 -> Dr loss, Cr receivables. Bill: open > 0 -> Dr payables, Cr gain. Negatives mirror.
        clear_debit = (open_kwd < 0) if invoice else (open_kwd > 0)
        lines = [
            EntryLine(account_id=control, debit=amount if clear_debit else ZERO,
                      credit=ZERO if clear_debit else amount, **party),
            EntryLine(account_id=gain_loss, debit=ZERO if clear_debit else amount,
                      credit=amount if clear_debit else ZERO),
        ]  # fmt: skip
        await post(
            tx, books, date=day, doc_type=ACCOUNTS.FX_SETTLEMENT, source_id=allocation_id,
            number=document.number or TEXT.EMPTY,
            narration=ACCOUNTS.NARRATION_FX_SETTLED.format(number=document.number, code=document.currency_code),
            lines=lines,
        )  # fmt: skip
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def fx_account(tx: query.Runner, books: Books, key: str) -> str:
    """The id of an exchange gain / loss system account; 400 naming it when it is missing."""
    m = Meter(ACCOUNTS.METER_FX_ACCOUNT)
    try:
        row = await query.fetch_one(
            AccAccount, [query.eq(COL.COMPANY_ID, books.company_id), query.eq(COL.SYSTEM_KEY, key)], tx=tx
        )
        if row is None:
            raise BadRequestError(ACCOUNTS.MSG_NO_SYSTEM_ACCOUNT.format(key=key))
        return row.id
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def release_allocations(
    tx: query.Runner, books: Books, *, payment_type: str | None = None, payment_id: str | None = None,
    document_type: str | None = None, document_id: str | None = None,
) -> None:  # fmt: skip
    """Undoes matched allocations (cancelling a receipt, credit note, payment, return, invoice or bill). Select by
    the payment, by the document, or both. Lowers each document's `paid` and each credit source's `allocated`."""
    m = Meter(ACCOUNTS.METER_RELEASE)
    try:
        rows = await query.fetch_all(
            AccAllocation,
            [
                query.eq(COL.COMPANY_ID, books.company_id), query.eq_if(COL.PAYMENT_TYPE, payment_type),
                query.eq_if(COL.PAYMENT_ID, payment_id), query.eq_if(COL.DOCUMENT_TYPE, document_type),
                query.eq_if(COL.DOCUMENT_ID, document_id),
            ],
            tx=tx,
        )  # fmt: skip
        for row in rows:
            source_model, source_column, document_model, paid_column = _allocation_models(
                row.payment_type, row.document_type
            )
            document = await query.fetch_one(document_model, [query.eq(COL.ID, row.document_id)], tx=tx)
            if document is not None:
                values: dict[str, Any] = {paid_column: getattr(document, paid_column) - row.amount - row.fx_adjustment}
                if _foreign(document):
                    values[COL.FX_PAID] = document.fx_paid - (row.fx_amount or ZERO)
                await query.update(
                    document_model, values, [query.eq(COL.ID, row.document_id)], actor=books.actor, tx=tx
                )
                if row.fx_adjustment:
                    await reverse_entries(tx, books, row.id, document.number or TEXT.EMPTY)
            if source_column:
                source = await query.fetch_one(source_model, [query.eq(COL.ID, row.payment_id)], tx=tx)
                if source is not None:
                    await query.update(
                        source_model, {source_column: getattr(source, source_column) - row.amount},
                        [query.eq(COL.ID, row.payment_id)], actor=books.actor, tx=tx,
                    )  # fmt: skip
            await query.soft_delete(AccAllocation, [query.eq(COL.ID, row.id)], actor=books.actor, tx=tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
