"""Purchases: bills, purchase returns, vendor payments (ACCOUNTS_API 7). Mirrors the frontend mock's
`purchases.service.ts`: the posting rules, wording of errors and cancel behaviour are the same."""

import datetime as dt
from decimal import Decimal

from src.app.api.accounts import engine
from src.app.api.accounts.access import Books
from src.app.api.accounts.credits import service as credits
from src.app.api.accounts.fx import documents as fxdocs
from src.app.api.accounts.fx.schemas import fx_fields, fx_line_fields
from src.app.api.accounts.purchases import schemas as s
from src.app.api.accounts.setup import service as setup
from src.app.api.common import activity
from src.core.artifacts.constants.default import (
    ACC_CREDITS,
    ACC_SETUP,
    ACCOUNTS,
    ACTION,
    COL,
    IDS,
    MODULE_NAME,
    STATE,
    TEXT,
)
from src.core.artifacts.constants.default import (
    ACC_PURCHASES as P,
)
from src.core.exceptions import BadRequestError, ConflictError, NotFoundError
from src.core.lib import db, query
from src.core.lib.money import ZERO, line_amount, round3
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models.accounts import (
    AccAccount,
    AccAllocation,
    AccJournalEntry,
    AccJournalLine,
    AccPurchaseBill,
    AccPurchaseBillExpense,
    AccPurchaseBillLine,
    AccPurchaseOrder,
    AccPurchaseReturn,
    AccPurchaseReturnLine,
    AccVendor,
    AccVendorPayment,
)


def _company(books: Books, *conds: query.Cond | None) -> list[query.Cond | None]:
    """The company filter plus extra conditions. Pure helper."""
    return [query.eq(COL.COMPANY_ID, books.company_id), *conds]


def _now() -> dt.datetime:
    """The current UTC time. Pure helper."""
    return dt.datetime.now(dt.UTC)


async def _log(books: Books, action: str, target: str, tx: query.Runner, details: str | None = None) -> None:
    m = Meter(P.METER_LOG)
    try:
        await activity.record(
            books.caller, action=action, module=MODULE_NAME.ACCOUNTS, target=target, details=details,
            company_id=books.company_id, tx=tx,
        )  # fmt: skip
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _lock(tx: query.Runner, books: Books, sql: str, doc_id: str, label: str) -> None:
    """Locks the document row `FOR UPDATE`, so two requests cannot post or cancel it twice. 404 when missing."""
    m = Meter(P.METER_LOCK)
    try:
        found = await tx.fetch_value(sql, dict(id=doc_id, company_id=books.company_id), name=P.METER_LOCK)
        if found is None:
            raise NotFoundError(ACC_SETUP.MSG_NOT_FOUND.format(label=label))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _vendor(books: Books, vendor_id: str, tx: query.Runner, *, active: bool = False) -> AccVendor:
    """The vendor row (404 when not the company's); `active=True` also refuses an inactive vendor."""
    m = Meter(P.METER_VENDOR)
    try:
        vendor = await setup.get_party_row(books, ACC_SETUP.KIND_VENDOR, vendor_id, tx)
        if active and vendor.status != STATE.ACTIVE:
            raise BadRequestError(P.MSG_VENDOR_INACTIVE.format(name=vendor.name))
        return vendor
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def _reason(reason: str) -> str:
    """The trimmed cancel reason; 400 when too short. Pure helper."""
    clean = reason.strip()
    if len(clean) < ACCOUNTS.CANCEL_REASON_MIN:
        raise BadRequestError(P.MSG_REASON)
    return clean


def _is_expense_target(a: AccAccount) -> bool:
    """Accounts a bill's expense line may post to (mock `isExpenseTarget`). Pure helper."""
    return (
        not a.is_group
        and a.status == STATE.ACTIVE
        and a.type in (ACCOUNTS.EXPENSE, ACCOUNTS.ASSET)
        and (a.system_key or TEXT.EMPTY) not in ACCOUNTS.BILL_FORBIDDEN_ACCOUNTS
        and not a.is_bank
        and not a.is_cash
    )


# ── Lines ────────────────────────────────────────────────────────────────────


async def _item_lines(tx: query.Runner, books: Books, inputs: list[s.LineIn]) -> list[dict]:
    """Checks item lines and snapshots the item names (mock `buildLines`)."""
    m = Meter(P.METER_ITEM_LINES)
    try:
        if not inputs:
            raise BadRequestError(ACCOUNTS.MSG_NO_LINES)
        built: list[dict] = []
        for n, line in enumerate(inputs, start=1):
            item = await setup.get_item(books, line.item_id, tx)
            if item.status != STATE.ACTIVE:
                raise BadRequestError(ACCOUNTS.MSG_ITEM_INACTIVE.format(code=item.code))
            if not line.qty > 0:
                raise BadRequestError(ACCOUNTS.MSG_LINE_QTY.format(n=n))
            if line.rate < 0:
                raise BadRequestError(ACCOUNTS.MSG_LINE_RATE.format(n=n))
            built.append(
                {
                    COL.ID: new_id(IDS.ACC_LINE_PREFIX), COL.LINE_NO: n, COL.ITEM_ID: item.id,
                    COL.ITEM_CODE: item.code, COL.NAME_EN: item.name_en, COL.NAME_AR: item.name_ar,
                    COL.UOM: item.uom, COL.QTY: line.qty, COL.RATE: line.rate,
                    COL.AMOUNT: line_amount(line.qty, line.rate),
                }
            )  # fmt: skip
        return built
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _expense_lines(tx: query.Runner, books: Books, inputs: list[s.ExpenseIn]) -> list[dict]:
    """Checks expense lines: the account must take a bill expense (spec 7)."""
    m = Meter(P.METER_BILL_EXPENSES)
    try:
        built: list[dict] = []
        for n, line in enumerate(inputs, start=1):
            account = await query.fetch_one(AccAccount, _company(books, query.eq(COL.ID, line.account_id)), tx=tx)
            if account is None:
                raise BadRequestError(ACCOUNTS.MSG_ACCOUNT_NOT_FOUND)
            if not _is_expense_target(account):
                raise BadRequestError(P.MSG_EXPENSE_TARGET.format(n=n, name=account.name))
            if not line.amount > 0:
                raise BadRequestError(P.MSG_EXPENSE_AMOUNT.format(n=n))
            description = line.description.strip()
            if not description:
                raise BadRequestError(P.MSG_EXPENSE_DESCRIPTION.format(n=n))
            built.append(
                {
                    COL.ID: new_id(IDS.ACC_LINE_PREFIX), COL.LINE_NO: n, COL.ACCOUNT_ID: account.id,
                    COL.ACCOUNT_CODE: account.code, COL.ACCOUNT_NAME: account.name,
                    COL.DESCRIPTION: description, COL.AMOUNT: round3(line.amount),
                }
            )  # fmt: skip
        return built
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def _line_out(books: Books, row: AccPurchaseBillLine | AccPurchaseReturnLine) -> s.LineOut:
    """Pure mapping; cost is hidden from users without `accounts:viewMargin`."""
    return s.LineOut(
        **fx_line_fields(row),
        id=row.id, item_id=row.item_id, item_code=row.item_code, name_en=row.name_en, name_ar=row.name_ar,
        uom=row.uom, qty=row.qty, rate=row.rate, amount=row.amount,
        unit_cost=row.unit_cost if books.can(ACCOUNTS.PERM_VIEW_MARGIN) else None,
    )  # fmt: skip


# ── Bills ────────────────────────────────────────────────────────────────────


def _bill_out(
    books: Books, bill: AccPurchaseBill, lines: list[AccPurchaseBillLine], expenses: list[AccPurchaseBillExpense]
) -> s.BillOut:
    """Pure mapping with the computed payment status and balance (spec 5)."""
    posted = bill.status == ACCOUNTS.POSTED
    return s.BillOut(
        **fx_fields(bill),
        id=bill.id, number=bill.number, vendor_id=bill.vendor_id, vendor_ref=bill.vendor_ref, date=bill.doc_date,
        due_date=bill.due_date, job_id=bill.job_id, reference=bill.reference, notes=bill.notes,
        lines=[_line_out(books, x) for x in lines],
        expense_lines=[
            s.ExpenseOut(
                fx_amount=x.fx_amount,
                id=x.id, account_id=x.account_id, account_code=x.account_code, account_name=x.account_name,
                description=x.description, amount=x.amount,
            )
            for x in expenses
        ],
        total=bill.total, paid=bill.paid, status=bill.status, opening=bill.is_opening,
        payment_status=engine.payment_status(bill.total, bill.paid, bill.due_date) if posted else bill.status,
        balance=bill.total - bill.paid if posted else ZERO, created_at=bill.creation_date,
        created_by=bill.created_by, posted_at=bill.posted_at, cancelled_at=bill.cancelled_at,
        cancel_reason=bill.cancel_reason,
    )  # fmt: skip


async def _bill_lines(
    books: Books, bill_ids: list[str], tx: query.Runner = None
) -> tuple[dict[str, list[AccPurchaseBillLine]], dict[str, list[AccPurchaseBillExpense]]]:
    """Item and expense lines of the bills, grouped by bill id."""
    m = Meter(P.METER_BILL_LOAD)
    try:
        lines: dict[str, list[AccPurchaseBillLine]] = {i: [] for i in bill_ids}
        expenses: dict[str, list[AccPurchaseBillExpense]] = {i: [] for i in bill_ids}
        if bill_ids:
            conds = _company(books, query.in_(COL.PURCHASE_BILL_ID, bill_ids))
            order = [(COL.LINE_NO, False)]
            for row in await query.fetch_all(AccPurchaseBillLine, conds, order_by=order, tx=tx):
                lines[row.purchase_bill_id].append(row)
            for ex in await query.fetch_all(AccPurchaseBillExpense, conds, order_by=order, tx=tx):
                expenses[ex.purchase_bill_id].append(ex)
        return lines, expenses
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _get_bill_row(books: Books, bill_id: str, tx: query.Runner = None) -> AccPurchaseBill:
    m = Meter(P.METER_BILL_LOAD)
    try:
        bill = await query.fetch_one(AccPurchaseBill, _company(books, query.eq(COL.ID, bill_id)), tx=tx)
        if bill is None:
            raise NotFoundError(P.MSG_BILL_NOT_FOUND)
        return bill
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _bill_view(books: Books, bill_id: str, tx: query.Runner = None) -> s.BillOut:
    m = Meter(P.METER_BILL_OUT)
    try:
        bill = await _get_bill_row(books, bill_id, tx)
        lines, expenses = await _bill_lines(books, [bill_id], tx)
        return _bill_out(books, bill, lines[bill_id], expenses[bill_id])
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def list_bills(
    books: Books, vendor_id: str | None, status: str | None, job_id: str | None, search: str | None,
    date_from: dt.date | None, date_to: dt.date | None,
) -> list[s.BillOut]:  # fmt: skip
    m = Meter(P.METER_LIST_BILLS)
    try:
        rows = await query.fetch_all(
            AccPurchaseBill,
            _company(
                books, query.eq_if(COL.VENDOR_ID, vendor_id), query.eq_if(COL.JOB_ID, job_id),
                query.gte_if(COL.DOC_DATE, date_from), query.lte_if(COL.DOC_DATE, date_to),
                query.search([COL.NUMBER, COL.VENDOR_REF, COL.REFERENCE], search),
            ),
            order_by=[(COL.DOC_DATE, True), (COL.NUMBER, True)],
        )  # fmt: skip
        lines, expenses = await _bill_lines(books, [r.id for r in rows])
        views = [_bill_out(books, r, lines[r.id], expenses[r.id]) for r in rows]
        return [v for v in views if not status or status in (v.payment_status, v.status)]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def get_bill(books: Books, bill_id: str) -> s.BillOut:
    m = Meter(P.METER_GET_BILL)
    try:
        return await _bill_view(books, bill_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _bill_content(
    tx: query.Runner, books: Books, body: s.BillIn
) -> tuple[dict, list[dict], list[dict], fxdocs.DocFx]:
    """Checks the form and returns the header values and the built item and expense lines."""
    m = Meter(P.METER_BILL_CONTENT)
    try:
        vendor = await _vendor(books, body.vendor_id, tx, active=True)
        await engine.open_job(tx, books, body.job_id)
        if body.due_date < body.date:
            raise BadRequestError(P.MSG_DUE_BEFORE)
        if not body.lines and not body.expense_lines:
            raise BadRequestError(P.MSG_NEED_LINES)
        doc = await fxdocs.resolve(
            books, body.currency_code, body.exchange_rate, body.date, tx, default=vendor.currency_code
        )
        # A foreign bill's prices become KWD here: the KWD rate is also the stock cost.
        lines = await _item_lines(tx, books, fxdocs.lines_in_kwd(body.lines, doc)) if body.lines else []
        expenses = await _expense_lines(tx, books, fxdocs.amounts_in_kwd(body.expense_lines, doc))
        total = round3(sum((x[COL.AMOUNT] for x in [*lines, *expenses]), ZERO))
        header = {
            COL.VENDOR_ID: vendor.id, COL.VENDOR_REF: (body.vendor_ref or TEXT.EMPTY).strip() or None,
            COL.DOC_DATE: body.date, COL.DUE_DATE: body.due_date, COL.JOB_ID: body.job_id or None,
            COL.REFERENCE: body.reference, COL.NOTES: body.notes, COL.TOTAL: total,
        }  # fmt: skip
        return header, lines, expenses, doc
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _store_fx(tx: query.Runner, books: Books, bill_id: str, doc: fxdocs.DocFx, body: s.BillIn) -> None:
    """The currency, rate and foreign amounts of a saved bill and its item and expense lines."""
    m = Meter(P.METER_BILL_FX)
    try:
        extra = [round3(x.amount) for x in body.expense_lines]
        await fxdocs.store(
            tx, books, AccPurchaseBill, bill_id, doc, line_model=AccPurchaseBillLine,
            fk_column=COL.PURCHASE_BILL_ID, lines=body.lines, fx_total=fxdocs.foreign_total(body.lines, extra=extra),
        )  # fmt: skip
        if doc.foreign:
            for position, amount in enumerate(extra, start=1):
                await query.update(
                    AccPurchaseBillExpense, {COL.FX_AMOUNT: amount},
                    [query.eq(COL.PURCHASE_BILL_ID, bill_id), query.eq(COL.LINE_NO, position)],
                    actor=books.actor, tx=tx,
                )  # fmt: skip
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _save_lines(tx: query.Runner, books: Books, bill_id: str, lines: list[dict], expenses: list[dict]) -> None:
    """Replaces a draft bill's item and expense lines."""
    m = Meter(P.METER_BILL_SAVE)
    try:
        for model in (AccPurchaseBillLine, AccPurchaseBillExpense):
            await query.soft_delete(
                model, _company(books, query.eq(COL.PURCHASE_BILL_ID, bill_id)), actor=books.actor, tx=tx
            )
        for model, rows in ((AccPurchaseBillLine, lines), (AccPurchaseBillExpense, expenses)):
            for row in rows:
                await query.insert(
                    model, {COL.COMPANY_ID: books.company_id, COL.PURCHASE_BILL_ID: bill_id, **row},
                    actor=books.actor, tx=tx,
                )  # fmt: skip
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _post_bill(tx: query.Runner, books: Books, bill: AccPurchaseBill) -> None:
    """Takes the number, receives the stock and posts Dr Inventory / expenses, Cr Payables (spec 7)."""
    m = Meter(P.METER_BILL_POSTING)
    try:
        await engine.assert_open_period(tx, books, bill.doc_date)
        if bill.total <= 0:
            raise BadRequestError(P.MSG_BILL_TOTAL)
        vendor = await _vendor(books, bill.vendor_id, tx)
        if bill.vendor_ref:
            clashes = await query.fetch_all(
                AccPurchaseBill,
                _company(
                    books, query.eq(COL.VENDOR_ID, vendor.id), query.eq(COL.STATUS, ACCOUNTS.POSTED),
                    query.eq_ci(COL.VENDOR_REF, bill.vendor_ref),
                ),
                tx=tx,
            )  # fmt: skip
            clash = next((c for c in clashes if c.id != bill.id), None)
            if clash:
                raise ConflictError(
                    P.MSG_BILL_DUPLICATE.format(ref=bill.vendor_ref, vendor=vendor.name, number=clash.number)
                )
        number = await engine.next_number(tx, books, ACCOUNTS.PURCHASE_BILL)
        meta = engine.MovementMeta(
            date=bill.doc_date, doc_type=ACCOUNTS.PURCHASE_BILL, source_id=bill.id, number=number,
            party_name=vendor.name,
        )  # fmt: skip
        accounts = await engine.system_accounts(books, tx=tx)
        lines = await _bill_lines(books, [bill.id], tx)
        item_lines, expenses = lines[0][bill.id], lines[1][bill.id]
        entry: list[engine.EntryLine] = []
        stock_value = ZERO
        for line in item_lines:
            item = await engine.lock_item(tx, books, line.item_id)
            if item.kind == ACCOUNTS.KIND_STOCK:
                await engine.stock_in(tx, books, item, line.qty, line.rate, meta)
                await query.update(
                    AccPurchaseBillLine, {COL.UNIT_COST: line.rate}, [query.eq(COL.ID, line.id)],
                    actor=books.actor, tx=tx,
                )  # fmt: skip
                stock_value += line.amount
            else:
                entry.append(
                    engine.EntryLine(
                        account_id=accounts[ACCOUNTS.SYS_PURCHASES_EXPENSE].id, debit=line.amount,
                        job_id=bill.job_id, memo=line.item_code,
                    )
                )  # fmt: skip
        if stock_value:
            entry.insert(
                0,
                engine.EntryLine(
                    account_id=accounts[ACCOUNTS.SYS_INVENTORY].id, debit=stock_value, memo=P.MEMO_GOODS_RECEIVED
                ),
            )  # fmt: skip
        for ex in expenses:
            entry.append(
                engine.EntryLine(account_id=ex.account_id, debit=ex.amount, job_id=bill.job_id, memo=ex.description)
            )  # fmt: skip
        entry.append(
            engine.EntryLine(
                account_id=accounts[ACCOUNTS.SYS_PAYABLES].id, credit=bill.total, vendor_id=vendor.id,
                job_id=bill.job_id,
            )
        )  # fmt: skip
        narration = (
            P.NARRATION_BILL_REF.format(vendor=vendor.name, ref=bill.vendor_ref)
            if bill.vendor_ref
            else P.NARRATION_BILL.format(vendor=vendor.name)
        )
        await engine.post(
            tx, books, date=bill.doc_date, doc_type=ACCOUNTS.PURCHASE_BILL, source_id=bill.id, number=number,
            narration=narration, lines=entry,
        )  # fmt: skip
        await query.update(
            AccPurchaseBill,
            {COL.NUMBER: number, COL.STATUS: ACCOUNTS.POSTED, COL.POSTED_AT: _now()},
            [query.eq(COL.ID, bill.id)],
            actor=books.actor,
            tx=tx,
        )
        # A return or advance the vendor still holds settles the new bill straight away.
        details = P.DETAIL_AMOUNT.format(vendor=vendor.name, amount=bill.total)
        applied = await credits.auto_apply(
            tx, books, ACC_SETUP.KIND_VENDOR, vendor.id, bill.id, bill.total - bill.paid, bill
        )
        if applied:
            details = ACC_CREDITS.DETAILS_WITH_CREDITS.format(details=details, credits=applied)
        await _log(books, ACTION.CREATED, P.TARGET_BILL.format(number=number), tx, details)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def insert_draft_bill(tx: query.Runner, books: Books, body: s.BillIn) -> tuple[str, Decimal]:
    """Checks the form and saves it as a draft bill (no number, no posting). Returns its id and total."""
    m = Meter(P.METER_DRAFT_BILL)
    try:
        header, lines, expenses, doc = await _bill_content(tx, books, body)
        bill_id = new_id(IDS.ACC_BILL_PREFIX)
        await query.insert(
            AccPurchaseBill,
            {
                COL.ID: bill_id, COL.COMPANY_ID: books.company_id, COL.STATUS: ACCOUNTS.DRAFT, COL.PAID: ZERO,
                **header,
            },
            actor=books.actor,
            tx=tx,
        )  # fmt: skip
        await _save_lines(tx, books, bill_id, lines, expenses)
        await _store_fx(tx, books, bill_id, doc, body)
        return bill_id, header[COL.TOTAL]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def create_bill(books: Books, body: s.BillIn, post: bool) -> s.BillOut:
    m = Meter(P.METER_CREATE_BILL)
    try:
        async with db.transaction() as tx:
            bill_id, total = await insert_draft_bill(tx, books, body)
            if post:
                await _post_bill(tx, books, await _get_bill_row(books, bill_id, tx))
            else:
                await _log(books, ACTION.CREATED, P.TARGET_BILL_DRAFT, tx, P.DETAIL_TOTAL.format(amount=total))
            return await _bill_view(books, bill_id, tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def update_bill(books: Books, bill_id: str, body: s.BillIn, post: bool) -> s.BillOut:
    m = Meter(P.METER_UPDATE_BILL)
    try:
        async with db.transaction() as tx:
            await _lock(tx, books, P.SQL_LOCK_BILL, bill_id, P.LABEL_BILL)
            bill = await _get_bill_row(books, bill_id, tx)
            if bill.status != ACCOUNTS.DRAFT:
                raise ConflictError(P.MSG_BILL_EDIT)
            header, lines, expenses, doc = await _bill_content(tx, books, body)
            await query.update(AccPurchaseBill, header, [query.eq(COL.ID, bill_id)], actor=books.actor, tx=tx)
            await _save_lines(tx, books, bill_id, lines, expenses)
            await _store_fx(tx, books, bill_id, doc, body)
            if post:
                await _post_bill(tx, books, await _get_bill_row(books, bill_id, tx))
            else:
                await _log(
                    books, ACTION.UPDATED, P.TARGET_BILL_DRAFT, tx, P.DETAIL_TOTAL.format(amount=header[COL.TOTAL])
                )
            return await _bill_view(books, bill_id, tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def post_bill(books: Books, bill_id: str) -> s.BillOut:
    m = Meter(P.METER_POST_BILL)
    try:
        async with db.transaction() as tx:
            await _lock(tx, books, P.SQL_LOCK_BILL, bill_id, P.LABEL_BILL)
            bill = await _get_bill_row(books, bill_id, tx)
            if bill.status != ACCOUNTS.DRAFT:
                raise ConflictError(P.MSG_BILL_POST)
            await _post_bill(tx, books, bill)
            return await _bill_view(books, bill_id, tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def delete_bill(books: Books, bill_id: str) -> None:
    m = Meter(P.METER_DELETE_BILL)
    try:
        async with db.transaction() as tx:
            await _lock(tx, books, P.SQL_LOCK_BILL, bill_id, P.LABEL_BILL)
            bill = await _get_bill_row(books, bill_id, tx)
            if bill.status != ACCOUNTS.DRAFT:
                raise ConflictError(P.MSG_BILL_DELETE)
            for model in (AccPurchaseBillLine, AccPurchaseBillExpense):
                await query.soft_delete(
                    model, _company(books, query.eq(COL.PURCHASE_BILL_ID, bill_id)), actor=books.actor, tx=tx
                )
            await query.soft_delete(AccPurchaseBill, [query.eq(COL.ID, bill_id)], actor=books.actor, tx=tx)
            # A purchase order converted into this draft is open again, so it can be converted later.
            await query.update(
                AccPurchaseOrder, {COL.STATUS: P.PO_SENT, COL.PURCHASE_BILL_ID: None},
                _company(books, query.eq(COL.PURCHASE_BILL_ID, bill_id)), actor=books.actor, tx=tx,
            )  # fmt: skip
            await _log(books, ACTION.DELETED, P.TARGET_BILL_DRAFT, tx, P.DETAIL_TOTAL.format(amount=bill.total))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def cancel_bill(books: Books, bill_id: str, reason: str) -> s.BillOut:
    """Reverses the postings and takes the received goods back out at the cost they came in at."""
    m = Meter(P.METER_CANCEL_BILL)
    try:
        async with db.transaction() as tx:
            await _lock(tx, books, P.SQL_LOCK_BILL, bill_id, P.LABEL_BILL)
            bill = await _get_bill_row(books, bill_id, tx)
            if bill.status != ACCOUNTS.POSTED:
                raise ConflictError(P.MSG_BILL_CANCEL)
            if bill.paid > 0:
                raise ConflictError(P.MSG_BILL_PAID, code=ACCOUNTS.CODE_HAS_PAYMENTS)
            linked = await query.exists(
                AccPurchaseReturn,
                _company(books, query.eq(COL.BILL_ID, bill_id), query.eq(COL.STATUS, ACCOUNTS.POSTED)),
                tx=tx,
            )
            if linked:
                raise ConflictError(P.MSG_BILL_RETURNS)
            clean = _reason(reason)
            today = dt.date.today()
            await engine.assert_open_period(tx, books, today)
            vendor = await _vendor(books, bill.vendor_id, tx)
            number = bill.number or P.NO_NUMBER
            lines, _ = await _bill_lines(books, [bill_id], tx)
            meta = engine.MovementMeta(
                date=today, doc_type=ACCOUNTS.PURCHASE_BILL, source_id=bill.id,
                number=P.NUMBER_CANCELLED.format(number=number), party_name=vendor.name,
            )  # fmt: skip
            # An imported bill's goods came in under the old system, so cancelling it takes none out.
            for line in lines[bill_id] if not bill.is_opening else []:
                item = await engine.lock_item(tx, books, line.item_id)
                await engine.stock_out_at_cost(tx, books, item, line.qty, line.unit_cost or line.rate, meta)
            await engine.reverse_entries(tx, books, bill.id, number)
            await query.update(
                AccPurchaseBill,
                {COL.STATUS: ACCOUNTS.CANCELLED, COL.CANCELLED_AT: _now(), COL.CANCEL_REASON: clean},
                [query.eq(COL.ID, bill_id)],
                actor=books.actor,
                tx=tx,
            )
            await _log(books, ACTION.CANCELLED, P.TARGET_BILL.format(number=number), tx, clean)
            return await _bill_view(books, bill_id, tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def open_bills(books: Books, vendor_id: str) -> list[s.OpenDocumentOut]:
    """Unpaid posted bills of a vendor, oldest first (for payments and returns)."""
    m = Meter(P.METER_OPEN_BILLS)
    try:
        await _vendor(books, vendor_id, None)
        today = dt.date.today()
        rows = await query.fetch_all(
            AccPurchaseBill,
            _company(
                books, query.eq(COL.VENDOR_ID, vendor_id), query.eq(COL.STATUS, ACCOUNTS.POSTED),
                query.lte_if(COL.DOC_DATE, today),
            ),
            order_by=[(COL.DOC_DATE, False), (COL.NUMBER, False)],
        )  # fmt: skip
        return [
            s.OpenDocumentOut(
                **fx_fields(b),
                id=b.id, number=b.number or P.NO_NUMBER, date=b.doc_date, due_date=b.due_date, total=b.total,
                paid=b.paid, balance=b.total - b.paid, days_overdue=max(0, (today - b.due_date).days),
            )
            for b in rows
            if b.total > b.paid
        ]  # fmt: skip
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Allocations (for returns and payments) ───────────────────────────────────


async def _allocations(
    books: Books, payment_type: str, payment_ids: list[str], tx: query.Runner = None
) -> dict[str, list[s.AllocationOut]]:
    """Live allocations per payment or return, in the order they were made, with the bill numbers."""
    m = Meter(P.METER_ALLOCATIONS)
    try:
        grouped: dict[str, list[s.AllocationOut]] = {i: [] for i in payment_ids}
        if not payment_ids:
            return grouped
        rows = await query.fetch_all(
            AccAllocation,
            _company(
                books, query.eq(COL.PAYMENT_TYPE, payment_type), query.in_(COL.PAYMENT_ID, payment_ids),
                query.eq(COL.DOCUMENT_TYPE, ACCOUNTS.DOC_BILL),
            ),
            order_by=[(COL.CREATION_DATE, False), (COL.ID, False)],
            tx=tx,
        )  # fmt: skip
        bills = (
            await query.fetch_all(
                AccPurchaseBill, _company(books, query.in_(COL.ID, sorted({r.document_id for r in rows}))), tx=tx
            )
            if rows
            else []
        )
        numbers = {b.id: b.number or P.NO_NUMBER for b in bills}
        for r in rows:
            grouped[r.payment_id].append(
                s.AllocationOut(
                    document_id=r.document_id,
                    document_number=numbers.get(r.document_id, P.NO_NUMBER),
                    amount=r.amount,
                    fx_amount=r.fx_amount,
                    narration=r.narration,
                )
            )
        return grouped
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Purchase returns ─────────────────────────────────────────────────────────


def _return_out(
    books: Books, row: AccPurchaseReturn, lines: list[AccPurchaseReturnLine], allocations: list[s.AllocationOut]
) -> s.ReturnOut:
    """Pure mapping. `applications` are the allocations after the first one made to the linked bill."""
    applications = list(allocations)
    if row.bill_id:
        first = next((i for i, a in enumerate(applications) if a.document_id == row.bill_id), None)
        if first is not None:
            applications.pop(first)
    return s.ReturnOut(
        **fx_fields(row),
        id=row.id, number=row.number, vendor_id=row.vendor_id, bill_id=row.bill_id, date=row.doc_date,
        job_id=row.job_id, reference=row.reference, notes=row.notes, lines=[_line_out(books, x) for x in lines],
        total=row.total, allocated=row.allocated, applications=applications, status=row.status,
        created_at=row.creation_date, created_by=row.created_by, posted_at=row.posted_at,
        cancelled_at=row.cancelled_at, cancel_reason=row.cancel_reason,
    )  # fmt: skip


async def _return_views(books: Books, rows: list[AccPurchaseReturn], tx: query.Runner = None) -> list[s.ReturnOut]:
    m = Meter(P.METER_RETURN_OUT)
    try:
        ids = [r.id for r in rows]
        lines: dict[str, list[AccPurchaseReturnLine]] = {i: [] for i in ids}
        if ids:
            found = await query.fetch_all(
                AccPurchaseReturnLine, _company(books, query.in_(COL.PURCHASE_RETURN_ID, ids)),
                order_by=[(COL.LINE_NO, False)], tx=tx,
            )  # fmt: skip
            for line in found:
                lines[line.purchase_return_id].append(line)
        allocations = await _allocations(books, ACCOUNTS.ALLOC_PURCHASE_RETURN, ids, tx)
        return [_return_out(books, r, lines[r.id], allocations[r.id]) for r in rows]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _get_return_row(books: Books, return_id: str, tx: query.Runner = None) -> AccPurchaseReturn:
    m = Meter(P.METER_GET_RETURN)
    try:
        row = await query.fetch_one(AccPurchaseReturn, _company(books, query.eq(COL.ID, return_id)), tx=tx)
        if row is None:
            raise NotFoundError(P.MSG_RETURN_NOT_FOUND)
        return row
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def list_returns(books: Books, vendor_id: str | None, bill_id: str | None) -> list[s.ReturnOut]:
    m = Meter(P.METER_LIST_RETURNS)
    try:
        rows = await query.fetch_all(
            AccPurchaseReturn,
            _company(books, query.eq_if(COL.VENDOR_ID, vendor_id), query.eq_if(COL.BILL_ID, bill_id)),
            order_by=[(COL.DOC_DATE, True), (COL.NUMBER, True)],
        )
        return await _return_views(books, rows)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def get_return(books: Books, return_id: str) -> s.ReturnOut:
    m = Meter(P.METER_GET_RETURN)
    try:
        return (await _return_views(books, [await _get_return_row(books, return_id)]))[0]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _check_return_quantities(
    tx: query.Runner, books: Books, bill: AccPurchaseBill, lines: list[dict]
) -> dict[str, Decimal]:
    """A return cannot exceed what was billed minus earlier returns. Returns the bill cost per item."""
    m = Meter(P.METER_RETURN_OUT)
    try:
        bill_lines = (await _bill_lines(books, [bill.id], tx))[0][bill.id]
        earlier = await query.fetch_all(
            AccPurchaseReturn,
            _company(books, query.eq(COL.BILL_ID, bill.id), query.eq(COL.STATUS, ACCOUNTS.POSTED)),
            tx=tx,
        )
        earlier_lines = (
            await query.fetch_all(
                AccPurchaseReturnLine,
                _company(books, query.in_(COL.PURCHASE_RETURN_ID, [r.id for r in earlier])),
                tx=tx,
            )
            if earlier
            else []
        )
        asked: dict[str, Decimal] = {}
        for line in lines:
            item_id = line[COL.ITEM_ID]
            billed = sum((x.qty for x in bill_lines if x.item_id == item_id), ZERO)
            if not billed:
                raise ConflictError(
                    P.MSG_RETURN_NOT_ON_BILL.format(code=line[COL.ITEM_CODE], number=bill.number),
                    code=ACCOUNTS.CODE_OVER_RETURN,
                )
            returned = sum((x.qty for x in earlier_lines if x.item_id == item_id), ZERO)
            asked[item_id] = asked.get(item_id, ZERO) + line[COL.QTY]
            if asked[item_id] + returned > billed:
                raise ConflictError(
                    P.MSG_RETURN_TOO_MUCH.format(
                        code=line[COL.ITEM_CODE], left=(billed - returned).normalize(), uom=line[COL.UOM],
                        number=bill.number,
                    ),
                    code=ACCOUNTS.CODE_OVER_RETURN,
                )  # fmt: skip
        costs: dict[str, Decimal] = {}
        for x in bill_lines:
            if x.unit_cost is not None and x.item_id not in costs:
                costs[x.item_id] = x.unit_cost
        return costs
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def create_return(books: Books, body: s.ReturnIn) -> s.ReturnOut:
    """Dr Payables / Cr Inventory (at the cost they came in at), Cr Direct job expenses, +- Stock adjustments."""
    m = Meter(P.METER_CREATE_RETURN)
    try:
        async with db.transaction() as tx:
            vendor = await _vendor(books, body.vendor_id, tx)
            job = await engine.open_job(tx, books, body.job_id)
            await engine.assert_open_period(tx, books, body.date)
            bill: AccPurchaseBill | None = None
            costs: dict[str, Decimal] = {}
            if body.bill_id:
                await _lock(tx, books, P.SQL_LOCK_BILL, body.bill_id, P.LABEL_BILL)
                bill = await _get_bill_row(books, body.bill_id, tx)
                if bill.vendor_id != vendor.id:
                    raise BadRequestError(P.MSG_RETURN_OTHER_VENDOR)
                if bill.status != ACCOUNTS.POSTED:
                    raise ConflictError(P.MSG_RETURN_NOT_POSTED)
            # A return is in the currency, and at the rate, of its bill; rates are entered in that currency.
            doc = (
                fxdocs.of(bill) if bill
                else await fxdocs.resolve(books, None, None, body.date, tx, default=vendor.currency_code)
            )  # fmt: skip
            lines = await _item_lines(tx, books, fxdocs.lines_in_kwd(body.lines, doc))
            if bill:
                costs = await _check_return_quantities(tx, books, bill, lines)
            total = round3(sum((x[COL.AMOUNT] for x in lines), ZERO))
            if total <= 0:
                raise BadRequestError(P.MSG_RETURN_TOTAL)
            return_id = new_id(IDS.ACC_PURCHASE_RETURN_PREFIX)
            number = await engine.next_number(tx, books, ACCOUNTS.PURCHASE_RETURN)
            job_id = (job.id if job else None) or (bill.job_id if bill else None)
            await query.insert(
                AccPurchaseReturn,
                {
                    COL.ID: return_id, COL.COMPANY_ID: books.company_id, COL.NUMBER: number,
                    COL.VENDOR_ID: vendor.id, COL.BILL_ID: bill.id if bill else None, COL.DOC_DATE: body.date,
                    COL.JOB_ID: job_id, COL.REFERENCE: body.reference, COL.NOTES: body.notes, COL.TOTAL: total,
                    COL.ALLOCATED: ZERO, COL.STATUS: ACCOUNTS.POSTED, COL.POSTED_AT: _now(),
                },
                actor=books.actor,
                tx=tx,
            )  # fmt: skip
            accounts = await engine.system_accounts(books, tx=tx)
            meta = engine.MovementMeta(
                date=body.date, doc_type=ACCOUNTS.PURCHASE_RETURN, source_id=return_id, number=number,
                party_name=vendor.name,
            )  # fmt: skip
            entry = [
                engine.EntryLine(
                    account_id=accounts[ACCOUNTS.SYS_PAYABLES].id, debit=total, vendor_id=vendor.id, job_id=job_id
                )
            ]
            stock_value = ZERO
            stock_amount = ZERO
            for line in lines:
                item = await engine.lock_item(tx, books, line[COL.ITEM_ID])
                if item.kind == ACCOUNTS.KIND_STOCK:
                    # Goods leave at the cost they arrived at on the linked bill; otherwise at the current average.
                    if line[COL.ITEM_ID] in costs:
                        unit_cost = costs[line[COL.ITEM_ID]]
                        await engine.stock_out_at_cost(tx, books, item, line[COL.QTY], unit_cost, meta)
                    else:
                        _, unit_cost = await engine.stock_out(tx, books, item, line[COL.QTY], meta)
                    line[COL.UNIT_COST] = unit_cost
                    stock_value += line_amount(line[COL.QTY], unit_cost)
                    stock_amount += line[COL.AMOUNT]
                else:
                    entry.append(
                        engine.EntryLine(
                            account_id=accounts[ACCOUNTS.SYS_PURCHASES_EXPENSE].id, credit=line[COL.AMOUNT],
                            job_id=job_id, memo=line[COL.ITEM_CODE],
                        )
                    )  # fmt: skip
            if stock_value:
                entry.append(
                    engine.EntryLine(
                        account_id=accounts[ACCOUNTS.SYS_INVENTORY].id, credit=stock_value, memo=P.MEMO_RETURNED
                    )
                )
            difference = stock_amount - stock_value
            if difference:
                entry.append(
                    engine.EntryLine(
                        account_id=accounts[ACCOUNTS.SYS_STOCK_ADJUSTMENT].id,
                        debit=-difference if difference < 0 else ZERO,
                        credit=difference if difference > 0 else ZERO,
                        memo=P.MEMO_PRICE_DIFF,
                    )
                )  # fmt: skip
            for line in lines:
                await query.insert(
                    AccPurchaseReturnLine,
                    {COL.COMPANY_ID: books.company_id, COL.PURCHASE_RETURN_ID: return_id, **line},
                    actor=books.actor, tx=tx,
                )  # fmt: skip
            await engine.post(
                tx, books, date=body.date, doc_type=ACCOUNTS.PURCHASE_RETURN, source_id=return_id, number=number,
                narration=P.NARRATION_RETURN.format(vendor=vendor.name), lines=entry,
            )  # fmt: skip
            await fxdocs.store(
                tx, books, AccPurchaseReturn, return_id, doc, line_model=AccPurchaseReturnLine,
                fk_column=COL.PURCHASE_RETURN_ID, lines=body.lines,
            )  # fmt: skip
            if bill:
                bill = await _get_bill_row(books, bill.id, tx)
                fx_amount = None
                amount = min(total, bill.total - bill.paid)
                if doc.foreign:
                    fx_amount = min(fxdocs.foreign_total(body.lines), fxdocs.open_fx(bill))
                    amount = min(total, fxdocs.kwd_share(bill, fx_amount))
                if amount > 0:
                    await engine.allocate(
                        tx, books, payment_type=ACCOUNTS.ALLOC_PURCHASE_RETURN, payment_id=return_id,
                        document_type=ACCOUNTS.DOC_BILL, document_id=bill.id, amount=amount, fx_amount=fx_amount,
                        date=body.date,
                    )  # fmt: skip
            await _log(
                books, ACTION.CREATED, P.TARGET_RETURN.format(number=number), tx,
                P.DETAIL_AMOUNT.format(vendor=vendor.name, amount=total),
            )  # fmt: skip
            return (await _return_views(books, [await _get_return_row(books, return_id, tx)], tx))[0]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def cancel_return(books: Books, return_id: str, reason: str) -> s.ReturnOut:
    """Reverses the postings, puts the stock back at the cost it left at and gives back the allocations."""
    m = Meter(P.METER_CANCEL_RETURN)
    try:
        async with db.transaction() as tx:
            await _lock(tx, books, P.SQL_LOCK_RETURN, return_id, P.LABEL_RETURN)
            doc = await _get_return_row(books, return_id, tx)
            if doc.status != ACCOUNTS.POSTED:
                raise ConflictError(P.MSG_RETURN_CANCEL)
            clean = _reason(reason)
            vendor = await _vendor(books, doc.vendor_id, tx)
            await engine.reverse_entries(tx, books, doc.id, doc.number)
            lines = await query.fetch_all(
                AccPurchaseReturnLine, _company(books, query.eq(COL.PURCHASE_RETURN_ID, return_id)),
                order_by=[(COL.LINE_NO, False)], tx=tx,
            )  # fmt: skip
            meta = engine.MovementMeta(
                date=dt.date.today(), doc_type=ACCOUNTS.PURCHASE_RETURN, source_id=doc.id,
                number=P.NUMBER_CANCELLED.format(number=doc.number), party_name=vendor.name,
            )  # fmt: skip
            for line in lines:
                item = await engine.lock_item(tx, books, line.item_id)
                await engine.stock_in(tx, books, item, line.qty, line.unit_cost or line.rate, meta)
            await engine.release_allocations(
                tx, books, payment_type=ACCOUNTS.ALLOC_PURCHASE_RETURN, payment_id=return_id
            )
            await query.update(
                AccPurchaseReturn,
                {COL.STATUS: ACCOUNTS.CANCELLED, COL.CANCELLED_AT: _now(), COL.CANCEL_REASON: clean},
                [query.eq(COL.ID, return_id)],
                actor=books.actor,
                tx=tx,
            )
            await _log(books, ACTION.CANCELLED, P.TARGET_RETURN.format(number=doc.number), tx, clean)
            return (await _return_views(books, [await _get_return_row(books, return_id, tx)], tx))[0]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Vendor payments ──────────────────────────────────────────────────────────


async def _payment_views(books: Books, rows: list[AccVendorPayment], tx: query.Runner = None) -> list[s.PaymentOut]:
    m = Meter(P.METER_PAYMENT_OUT)
    try:
        allocations = await _allocations(books, ACCOUNTS.ALLOC_VENDOR_PAYMENT, [r.id for r in rows], tx)
        return [
            s.PaymentOut(
                **fx_fields(r),
                id=r.id, number=r.number, date=r.doc_date, vendor_id=r.vendor_id, method=r.method,
                account_id=r.account_id, amount=r.amount, reference=r.reference, notes=r.notes,
                allocations=allocations[r.id], status=r.status, created_at=r.creation_date, created_by=r.created_by,
                cancelled_at=r.cancelled_at, cancel_reason=r.cancel_reason,
            )
            for r in rows
        ]  # fmt: skip
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _get_payment_row(books: Books, payment_id: str, tx: query.Runner = None) -> AccVendorPayment:
    m = Meter(P.METER_GET_PAYMENT)
    try:
        row = await query.fetch_one(AccVendorPayment, _company(books, query.eq(COL.ID, payment_id)), tx=tx)
        if row is None:
            raise NotFoundError(P.MSG_PAYMENT_NOT_FOUND)
        return row
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def list_payments(
    books: Books, vendor_id: str | None, date_from: dt.date | None, date_to: dt.date | None
) -> list[s.PaymentOut]:
    m = Meter(P.METER_LIST_PAYMENTS)
    try:
        rows = await query.fetch_all(
            AccVendorPayment,
            _company(
                books, query.eq_if(COL.VENDOR_ID, vendor_id), query.gte_if(COL.DOC_DATE, date_from),
                query.lte_if(COL.DOC_DATE, date_to),
            ),
            order_by=[(COL.DOC_DATE, True), (COL.NUMBER, True)],
        )  # fmt: skip
        return await _payment_views(books, rows)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def get_payment(books: Books, payment_id: str) -> s.PaymentOut:
    m = Meter(P.METER_GET_PAYMENT)
    try:
        return (await _payment_views(books, [await _get_payment_row(books, payment_id)]))[0]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _resolve_allocations(
    tx: query.Runner, books: Books, vendor_id: str, body: s.PaymentIn, doc: fxdocs.DocFx = fxdocs.KWD
) -> list[tuple[AccPurchaseBill, Decimal]]:
    """Checks each allocation against its bill (the vendor's, posted, within the balance) and the amount paid.
    Amounts are in the payment's currency; a foreign payment pays bills in its currency, against their foreign
    balance."""
    m = Meter(P.METER_ALLOCATIONS)
    try:
        merged: dict[str, Decimal] = {}
        for a in body.allocations:
            if a.amount > 0:
                merged[a.document_id] = merged.get(a.document_id, ZERO) + a.amount
        allocated = round3(sum(merged.values(), ZERO))
        if allocated > body.amount:
            raise BadRequestError(P.MSG_PAYMENT_OVER.format(allocated=allocated))
        resolved: list[tuple[AccPurchaseBill, Decimal]] = []
        for bill_id, amount in merged.items():
            await _lock(tx, books, P.SQL_LOCK_BILL, bill_id, P.LABEL_BILL)
            bill = await _get_bill_row(books, bill_id, tx)
            number = bill.number or P.NO_NUMBER
            if bill.vendor_id != vendor_id:
                raise BadRequestError(P.MSG_PAYMENT_OTHER_VENDOR.format(number=number))
            if bill.status != ACCOUNTS.POSTED:
                raise ConflictError(P.MSG_PAYMENT_NOT_POSTED.format(number=number))
            fxdocs.check_same_currency(doc, bill, number)
            balance = fxdocs.open_fx(bill) if doc.foreign else bill.total - bill.paid
            if amount > balance:
                raise ConflictError(P.MSG_PAYMENT_OUTSTANDING.format(number=number, balance=balance))
            resolved.append((bill, amount))
        return resolved
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _gain_lines(tx: query.Runner, books: Books, gain: Decimal) -> list[engine.EntryLine]:
    """Realised exchange gain (credit) or loss (debit) of a foreign payment. Thin: runs inside the caller's try."""
    if not gain:
        return []
    account = await engine.fx_account(tx, books, ACCOUNTS.SYS_FX_REALISED)
    return [engine.EntryLine(account, credit=gain) if gain > 0 else engine.EntryLine(account, debit=-gain)]


async def create_payment(books: Books, body: s.PaymentIn) -> s.PaymentOut:
    """Dr Payables (vendor) / Cr Cash or Bank. Allocations mark bills paid; the rest is an advance."""
    m = Meter(P.METER_CREATE_PAYMENT)
    try:
        async with db.transaction() as tx:
            vendor = await _vendor(books, body.vendor_id, tx)
            await engine.assert_open_period(tx, books, body.date)
            if not body.amount > 0:
                raise BadRequestError(P.MSG_PAYMENT_AMOUNT)
            account = await query.fetch_one(AccAccount, _company(books, query.eq(COL.ID, body.account_id)), tx=tx)
            if account is None:
                raise BadRequestError(ACCOUNTS.MSG_ACCOUNT_NOT_FOUND)
            if body.method == ACCOUNTS.METHOD_CASH and not account.is_cash:
                raise BadRequestError(P.MSG_PAYMENT_CASH)
            if body.method == ACCOUNTS.METHOD_BANK and not account.is_bank:
                raise BadRequestError(P.MSG_PAYMENT_BANK)
            doc = await fxdocs.resolve(
                books, body.currency_code, body.exchange_rate, body.date, tx, default=vendor.currency_code
            )
            resolved = await _resolve_allocations(tx, books, vendor.id, body, doc)
            # Foreign payment: bills are cleared at the rates they were booked at, the bank at today's rate; paying
            # fewer KWD than booked is a gain.
            shares = [fxdocs.kwd_share(bill, fx) if doc.foreign else fx for bill, fx in resolved]
            money = fxdocs.split(doc, body.amount, shares, sum((fx for _, fx in resolved), ZERO))
            gain = money.party - money.bank
            doc_type = ACCOUNTS.CASH_PAYMENT if body.method == ACCOUNTS.METHOD_CASH else ACCOUNTS.BANK_PAYMENT
            number = await engine.next_number(tx, books, doc_type)
            payment_id = new_id(IDS.ACC_PAYMENT_PREFIX)
            await query.insert(
                AccVendorPayment,
                {
                    COL.ID: payment_id, COL.COMPANY_ID: books.company_id, COL.NUMBER: number,
                    COL.VENDOR_ID: vendor.id, COL.DOC_DATE: body.date, COL.METHOD: body.method,
                    COL.ACCOUNT_ID: account.id, COL.AMOUNT: money.party, COL.REFERENCE: body.reference,
                    COL.NOTES: body.notes, COL.STATUS: ACCOUNTS.POSTED,
                },
                actor=books.actor,
                tx=tx,
            )  # fmt: skip
            accounts = await engine.system_accounts(books, tx=tx)
            narration = (
                P.NARRATION_PAYMENT_REF.format(vendor=vendor.name, ref=body.reference)
                if body.reference
                else P.NARRATION_PAYMENT.format(vendor=vendor.name)
            )
            await engine.post(
                tx, books, date=body.date, doc_type=doc_type, source_id=payment_id, number=number,
                narration=narration,
                lines=[
                    engine.EntryLine(
                        account_id=accounts[ACCOUNTS.SYS_PAYABLES].id, debit=money.party, vendor_id=vendor.id
                    ),
                    engine.EntryLine(account_id=account.id, credit=money.bank),
                    *await _gain_lines(tx, books, gain),
                ],
            )  # fmt: skip
            await fxdocs.store(tx, books, AccVendorPayment, payment_id, doc, fx_total=round3(body.amount))
            if gain:
                await query.update(
                    AccVendorPayment, {COL.FX_GAIN: gain}, [query.eq(COL.ID, payment_id)], actor=books.actor, tx=tx
                )
            narrations = engine.allocation_narrations(body.allocations)
            for (bill, fx_amount), share in zip(resolved, shares, strict=True):
                await engine.allocate(
                    tx, books, payment_type=ACCOUNTS.ALLOC_VENDOR_PAYMENT, payment_id=payment_id,
                    document_type=ACCOUNTS.DOC_BILL, document_id=bill.id, amount=share,
                    narration=narrations.get(bill.id), fx_amount=fx_amount if doc.foreign else None, date=body.date,
                )  # fmt: skip
            await _log(
                books, ACTION.CREATED, P.TARGET_PAYMENT.format(number=number), tx,
                P.DETAIL_AMOUNT.format(vendor=vendor.name, amount=money.bank),
            )  # fmt: skip
            return (await _payment_views(books, [await _get_payment_row(books, payment_id, tx)], tx))[0]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _assert_not_reconciled(tx: query.Runner, books: Books, payment: AccVendorPayment) -> None:
    """409 RECONCILED when the payment's bank line was ticked on a bank statement."""
    m = Meter(P.METER_ASSERT_CANCEL)
    try:
        entries = await query.fetch_all(
            AccJournalEntry,
            _company(books, query.eq(COL.SOURCE_ID, payment.id), query.is_null(COL.REVERSAL_OF)),
            tx=tx,
        )
        if entries and await query.exists(
            AccJournalLine,
            _company(
                books,
                query.in_(COL.ENTRY_ID, [e.id for e in entries]),
                query.eq(COL.ACCOUNT_ID, payment.account_id),
                query.not_null(COL.CLEARED_ON),
            ),
            tx=tx,
        ):
            raise ConflictError(P.MSG_RECONCILED, code=ACCOUNTS.CODE_RECONCILED)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def cancel_payment(books: Books, payment_id: str, reason: str) -> s.PaymentOut:
    m = Meter(P.METER_CANCEL_PAYMENT)
    try:
        async with db.transaction() as tx:
            await _lock(tx, books, P.SQL_LOCK_PAYMENT, payment_id, P.LABEL_PAYMENT)
            payment = await _get_payment_row(books, payment_id, tx)
            if payment.status != ACCOUNTS.POSTED:
                raise ConflictError(P.MSG_PAYMENT_CANCEL)
            clean = _reason(reason)
            await _assert_not_reconciled(tx, books, payment)
            await engine.reverse_entries(tx, books, payment.id, payment.number)
            await engine.release_allocations(
                tx, books, payment_type=ACCOUNTS.ALLOC_VENDOR_PAYMENT, payment_id=payment_id
            )
            await query.update(
                AccVendorPayment,
                {COL.STATUS: ACCOUNTS.CANCELLED, COL.CANCELLED_AT: _now(), COL.CANCEL_REASON: clean},
                [query.eq(COL.ID, payment_id)],
                actor=books.actor,
                tx=tx,
            )
            await _log(books, ACTION.CANCELLED, P.TARGET_PAYMENT.format(number=payment.number), tx, clean)
            return (await _payment_views(books, [await _get_payment_row(books, payment_id, tx)], tx))[0]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
