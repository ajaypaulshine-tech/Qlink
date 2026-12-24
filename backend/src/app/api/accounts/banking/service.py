"""Bank and cash accounts, and the three non-document entries: journal, contra, money in / out vouchers
(ACCOUNTS_API 8.1, 8.2). Mirrors the frontend mock's `banking.service.ts`."""

import datetime as dt
from decimal import Decimal

from src.app.api.accounts import engine
from src.app.api.accounts.access import Books
from src.app.api.accounts.banking import reconciliation
from src.app.api.accounts.banking import schemas as s
from src.app.api.accounts.setup.schemas import AccountOut
from src.app.api.common import activity, modules
from src.core.artifacts.constants.default import (
    ACC_BANKING,
    ACCOUNTS,
    ACTION,
    COL,
    IDS,
    MODULE_NAME,
    MODULES,
    STATE,
    TEXT,
)
from src.core.exceptions import BadRequestError, ConflictError, NotFoundError
from src.core.lib import db, query
from src.core.lib.money import ZERO
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models.accounts import AccAccount, AccJob, AccJournalEntry, AccJournalLine, AccVoucher


async def _log(books: Books, action: str, target: str, tx: query.Runner, details: str | None = None) -> None:
    await activity.record(
        books.caller,
        action=action,
        module=MODULE_NAME.ACCOUNTS,
        target=target,
        details=details,
        company_id=books.company_id,
        tx=tx,
    )


def _company(books: Books, *conds: query.Cond | None) -> list[query.Cond | None]:
    return [query.eq(COL.COMPANY_ID, books.company_id), *conds]


def _is_money(account: AccAccount) -> bool:
    """A cash or bank account. Pure, no I/O."""
    return account.is_bank or account.is_cash


# ── Bank and cash accounts (8.1) ─────────────────────────────────────────────


async def list_money_accounts(books: Books) -> list[s.MoneyAccountView]:
    """Every cash and bank ledger account with its balance, uncleared count and last reconciliation date."""
    m = Meter(ACC_BANKING.METER_ACCOUNTS)
    try:
        rows = await query.fetch_all(
            AccAccount, _company(books, query.eq(COL.IS_GROUP, False)), order_by=[(COL.CODE, False)]
        )
        lines = await reconciliation.bank_lines(books, None)
        out: list[s.MoneyAccountView] = []
        for account in (r for r in rows if _is_money(r)):
            mine = [x for x in lines if x.account_id == account.id]
            balance = sum((x.debit - x.credit for x in mine), ZERO)
            uncleared = sum(1 for x in mine if x.cleared_on is None)
            cleared = [x.cleared_on for x in mine if x.cleared_on is not None]
            out.append(
                s.MoneyAccountView(
                    account=AccountOut.of(account),
                    balance=balance,
                    uncleared=uncleared if account.is_bank else 0,
                    last_reconciled_on=max(cleared) if cleared else None,
                )
            )
        return out
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _assert_unique_code(books: Books, code: str, tx: query.Runner) -> None:
    m = Meter(ACC_BANKING.METER_UNIQUE)
    try:
        clash = await query.fetch_one(AccAccount, _company(books, query.eq_ci(COL.CODE, code)), tx=tx)
        if not code or clash is not None:
            raise ConflictError(ACC_BANKING.MSG_CODE_USED.format(code=code), code=ACCOUNTS.CODE_DUPLICATE_CODE)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _post_opening(tx: query.Runner, books: Books, account: AccAccount, amount: Decimal) -> None:
    """The opening balance, posted against Opening Balance Equity at the cut-over date."""
    m = Meter(ACC_BANKING.METER_OPENING)
    try:
        equity = (await engine.system_accounts(books, tx=tx))[ACCOUNTS.SYS_OPENING_EQUITY]
        positive = amount > 0
        size = abs(amount)
        await engine.post(
            tx,
            books,
            date=await engine.cutover_date(books, tx=tx),
            doc_type=ACCOUNTS.OPENING,
            source_id=ACCOUNTS.SOURCE_OPENING + str(account.id),
            number=await engine.next_number(tx, books, ACCOUNTS.OPENING),
            narration=ACC_BANKING.NARRATION_OPENING.format(name=account.name),
            lines=[
                engine.EntryLine(
                    account_id=account.id, debit=size if positive else ZERO, credit=ZERO if positive else size
                ),
                engine.EntryLine(
                    account_id=equity.id, debit=ZERO if positive else size, credit=size if positive else ZERO
                ),
            ],
        )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def create_bank_account(books: Books, body: s.BankAccountIn) -> AccountOut:
    """A new `is_bank` ledger account under the bank group; a non-zero balance posts against opening equity."""
    m = Meter(ACC_BANKING.METER_CREATE_ACCOUNT)
    try:
        async with db.transaction() as tx:
            code = body.code.strip()
            name = body.name.strip()
            await _assert_unique_code(books, code, tx)
            if len(name) < ACC_BANKING.ACCOUNT_MIN:
                raise BadRequestError(ACC_BANKING.MSG_NAME_REQUIRED)
            if not body.bank_name.strip() or not body.account_number.strip():
                raise BadRequestError(ACC_BANKING.MSG_BANK_DETAILS)
            group = await query.fetch_one(
                AccAccount, _company(books, query.eq(COL.CODE, ACCOUNTS.BANK_GROUP_CODE)), tx=tx
            )
            account_id = new_id(IDS.ACC_ACCOUNT_PREFIX)
            await query.insert(
                AccAccount,
                dict(
                    id=account_id,
                    company_id=books.company_id,
                    code=code,
                    name=name,
                    type=ACCOUNTS.ASSET,
                    parent_id=group.id if group else None,
                    is_group=False,
                    is_bank=True,
                    bank_name=body.bank_name.strip(),
                    bank_account_number=body.account_number.strip(),
                    iban=(body.iban or TEXT.EMPTY).strip() or None,
                    status=STATE.ACTIVE,
                ),
                actor=books.actor,
                tx=tx,
            )
            account = await query.fetch_one(AccAccount, _company(books, query.eq(COL.ID, account_id)), tx=tx)
            if body.opening_balance != 0:
                await _post_opening(tx, books, account, body.opening_balance)
            await _log(books, ACTION.CREATED, ACC_BANKING.TARGET_BANK_ACCOUNT.format(code=code, name=name), tx)
            return AccountOut.of(account)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Vouchers (8.2) ───────────────────────────────────────────────────────────


async def _postable(tx: query.Runner, books: Books, account_id: str, label: str) -> AccAccount:
    """An existing, active, non-group account of this company."""
    m = Meter(ACC_BANKING.METER_POSTABLE)
    try:
        account = await query.fetch_one(AccAccount, _company(books, query.eq(COL.ID, account_id)), tx=tx)
        if account is None:
            raise NotFoundError(ACC_BANKING.MSG_ACCOUNT_NOT_FOUND)
        if account.is_group:
            raise BadRequestError(ACC_BANKING.MSG_GROUP.format(label=label, name=account.name))
        if account.status != STATE.ACTIVE:
            raise BadRequestError(ACC_BANKING.MSG_INACTIVE.format(label=label, name=account.name))
        return account
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def _assert_not_document_only(account: AccAccount, label: str) -> None:
    """Control accounts move only through their documents (D12). Pure check, no I/O."""
    if account.system_key in ACCOUNTS.CONTROL_ACCOUNTS:
        raise BadRequestError(ACC_BANKING.MSG_DOCUMENT_ONLY.format(label=label, name=account.name))


def _doc_type(kind: str, money: AccAccount | None) -> str:
    """The number series of a voucher kind. Pure lookup."""
    if kind == ACC_BANKING.KIND_JOURNAL:
        return ACCOUNTS.JOURNAL
    if kind == ACC_BANKING.KIND_CONTRA:
        return ACCOUNTS.CONTRA
    cash = bool(money and money.is_cash)
    if kind == ACC_BANKING.KIND_MONEY_IN:
        return ACCOUNTS.CASH_RECEIPT if cash else ACCOUNTS.BANK_RECEIPT
    return ACCOUNTS.CASH_PAYMENT if cash else ACCOUNTS.BANK_PAYMENT


async def _views(tx: query.Runner, books: Books, rows: list[AccVoucher]) -> list[s.VoucherOut]:
    """Vouchers with the lines of their original journal entry."""
    m = Meter(ACC_BANKING.METER_VIEWS)
    try:
        if not rows:
            return []
        entries = await query.fetch_all(
            AccJournalEntry,
            _company(books, query.in_(COL.SOURCE_ID, [r.id for r in rows]), query.is_null(COL.REVERSAL_OF)),
            tx=tx,
        )
        entry_of = {e.source_id: e.id for e in entries}
        lines = (
            await query.fetch_all(
                AccJournalLine,
                _company(books, query.in_(COL.ENTRY_ID, [e.id for e in entries])),
                order_by=[(COL.LINE_NO, False)],
                tx=tx,
            )
            if entries
            else []
        )
        out: list[s.VoucherOut] = []
        for r in rows:
            mine = [
                s.JournalLineOut(
                    account_id=x.account_id,
                    debit=x.debit,
                    credit=x.credit,
                    customer_id=x.customer_id,
                    vendor_id=x.vendor_id,
                    job_id=x.job_id,
                    employee_id=x.employee_id,
                    vehicle_id=x.vehicle_id,
                    memo=x.memo,
                )
                for x in lines
                if x.entry_id == entry_of.get(r.id)
            ]
            out.append(
                s.VoucherOut(
                    id=r.id,
                    number=r.number,
                    kind=r.kind,
                    date=r.doc_date,
                    narration=r.narration,
                    reference=r.reference,
                    lines=mine,
                    total=r.total,
                    account_id=r.account_id,
                    counter_account_id=r.counter_account_id,
                    job_id=r.job_id,
                    status=r.status,
                    created_at=r.creation_date,
                    created_by=r.created_by,
                    cancelled_at=r.cancelled_at,
                    cancel_reason=r.cancel_reason,
                )
            )
        return out
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def list_vouchers(
    books: Books,
    kind: str | None,
    account_id: str | None,
    from_date: dt.date | None,
    to_date: dt.date | None,
    search: str | None,
) -> list[s.VoucherOut]:
    m = Meter(ACC_BANKING.METER_LIST)
    try:
        rows = await query.fetch_all(
            AccVoucher,
            _company(
                books,
                query.eq_if(COL.KIND, kind),
                query.gte_if(COL.DOC_DATE, from_date),
                query.lte_if(COL.DOC_DATE, to_date),
                query.search([COL.NUMBER, COL.NARRATION, COL.REFERENCE], search),
            ),
            order_by=[(COL.DOC_DATE, True), (COL.NUMBER, True)],
        )
        if account_id:
            rows = [r for r in rows if account_id in (r.account_id, r.counter_account_id)]
        return await _views(None, books, rows)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _get_row(tx: query.Runner, books: Books, voucher_id: str) -> AccVoucher:
    row = await query.fetch_one(AccVoucher, _company(books, query.eq(COL.ID, voucher_id)), tx=tx)
    if row is None:
        raise NotFoundError(ACC_BANKING.MSG_VOUCHER_NOT_FOUND)
    return row


async def get_voucher(books: Books, voucher_id: str) -> s.VoucherOut:
    m = Meter(ACC_BANKING.METER_GET)
    try:
        return (await _views(None, books, [await _get_row(None, books, voucher_id)]))[0]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _save_voucher(
    tx: query.Runner,
    books: Books,
    *,
    kind: str,
    date: dt.date,
    narration: str,
    reference: str | None,
    lines: list[engine.EntryLine],
    doc_type: str,
    account_id: str | None = None,
    counter_id: str | None = None,
    job_id: str | None = None,
) -> s.VoucherOut:
    """Numbers, posts and stores a voucher, and logs it, in the caller's transaction."""
    m = Meter(ACC_BANKING.METER_SAVE)
    try:
        await engine.assert_open_period(tx, books, date)
        voucher_id = new_id(IDS.ACC_VOUCHER_PREFIX)
        number = await engine.next_number(tx, books, doc_type)
        total = sum((x.debit for x in lines), ZERO)
        await engine.post(
            tx,
            books,
            date=date,
            doc_type=doc_type,
            source_id=voucher_id,
            number=number,
            narration=narration,
            lines=lines,
        )
        await query.insert(
            AccVoucher,
            dict(
                id=voucher_id,
                company_id=books.company_id,
                number=number,
                kind=kind,
                doc_date=date,
                narration=narration,
                reference=reference,
                total=total,
                account_id=account_id,
                counter_account_id=counter_id,
                job_id=job_id,
                status=ACCOUNTS.POSTED,
            ),
            actor=books.actor,
            tx=tx,
        )
        await _log(
            books,
            ACTION.CREATED,
            ACC_BANKING.TARGET_VOUCHER.format(number=number),
            tx,
            ACC_BANKING.DETAILS_VOUCHER.format(narration=narration, total=total),
        )
        return (await _views(tx, books, [await _get_row(tx, books, voucher_id)]))[0]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def money_in_out(books: Books, body: s.MoneyInOutIn) -> s.VoucherOut:
    """Money in: Dr cash/bank, Cr counter. Money out: Dr counter (with the job), Cr cash/bank."""
    m = Meter(ACC_BANKING.METER_MONEY)
    try:
        async with db.transaction() as tx:
            money = await _postable(tx, books, body.account_id, ACC_BANKING.LABEL_ACCOUNT)
            if not _is_money(money):
                raise BadRequestError(ACC_BANKING.MSG_NOT_MONEY)
            counter = await _postable(tx, books, body.counter_account_id, ACC_BANKING.LABEL_OTHER)
            if _is_money(counter):
                raise BadRequestError(ACC_BANKING.MSG_COUNTER_MONEY)
            _assert_not_document_only(counter, ACC_BANKING.LABEL_OTHER)
            if body.amount <= 0:
                raise BadRequestError(ACC_BANKING.MSG_AMOUNT)
            narration = body.narration.strip()
            if len(narration) < ACC_BANKING.NARRATION_MIN:
                raise BadRequestError(ACC_BANKING.MSG_MONEY_NARRATION)
            job = await engine.open_job(tx, books, body.job_id or None)
            tags = await engine.expense_tags(
                tx, books, counter, body.employee_id, body.vehicle_id, ACC_BANKING.LABEL_OTHER
            )
            incoming = body.kind == ACC_BANKING.KIND_MONEY_IN
            money_line = engine.EntryLine(
                account_id=money.id, debit=body.amount if incoming else ZERO, credit=ZERO if incoming else body.amount
            )
            counter_line = engine.EntryLine(
                account_id=counter.id,
                debit=ZERO if incoming else body.amount,
                credit=body.amount if incoming else ZERO,
                job_id=job.id if job else None,
                employee_id=tags.employee_id,
                vehicle_id=tags.vehicle_id,
            )
            return await _save_voucher(
                tx,
                books,
                kind=body.kind,
                date=body.date,
                narration=narration,
                reference=(body.reference or TEXT.EMPTY).strip() or None,
                lines=[money_line, counter_line] if incoming else [counter_line, money_line],
                doc_type=_doc_type(body.kind, money),
                account_id=money.id,
                counter_id=counter.id,
                job_id=job.id if job else None,
            )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def contra(books: Books, body: s.ContraIn) -> s.VoucherOut:
    """Dr to / Cr from, both cash or bank."""
    m = Meter(ACC_BANKING.METER_CONTRA)
    try:
        async with db.transaction() as tx:
            source = await _postable(tx, books, body.from_account_id, ACC_BANKING.LABEL_FROM)
            target = await _postable(tx, books, body.to_account_id, ACC_BANKING.LABEL_TO)
            if not _is_money(source) or not _is_money(target):
                raise BadRequestError(ACC_BANKING.MSG_TRANSFER_KIND)
            if source.id == target.id:
                raise BadRequestError(ACC_BANKING.MSG_SAME_ACCOUNT)
            if body.amount <= 0:
                raise BadRequestError(ACC_BANKING.MSG_AMOUNT)
            narration = (body.narration or TEXT.EMPTY).strip() or ACC_BANKING.NARRATION_TRANSFER.format(
                source=source.name, target=target.name
            )
            return await _save_voucher(
                tx,
                books,
                kind=ACC_BANKING.KIND_CONTRA,
                date=body.date,
                narration=narration,
                reference=(body.reference or TEXT.EMPTY).strip() or None,
                lines=[
                    engine.EntryLine(account_id=target.id, debit=body.amount),
                    engine.EntryLine(account_id=source.id, credit=body.amount),
                ],
                doc_type=ACCOUNTS.CONTRA,
                account_id=source.id,
                counter_id=target.id,
            )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _journal_lines(tx: query.Runner, books: Books, body: s.JournalVoucherIn) -> list[engine.EntryLine]:
    """The non-zero lines of a journal voucher, each account and job checked."""
    m = Meter(ACC_BANKING.METER_POSTABLE)
    try:
        kept = [x for x in body.lines if x.debit or x.credit]
        if len(kept) < ACCOUNTS.MIN_ENTRY_LINES:
            raise BadRequestError(ACC_BANKING.MSG_JOURNAL_LINES)
        out: list[engine.EntryLine] = []
        for position, line in enumerate(kept, start=1):
            label = ACC_BANKING.LABEL_LINE.format(n=position)
            if line.debit < 0 or line.credit < 0:
                raise BadRequestError(ACC_BANKING.MSG_LINE_NEGATIVE.format(label=label))
            account = await _postable(tx, books, line.account_id, label)
            _assert_not_document_only(account, label)
            if line.job_id and not await query.exists(AccJob, _company(books, query.eq(COL.ID, line.job_id)), tx=tx):
                raise BadRequestError(ACC_BANKING.MSG_LINE_JOB.format(label=label))
            tags = await engine.expense_tags(tx, books, account, line.employee_id, line.vehicle_id, label)
            out.append(
                engine.EntryLine(
                    account_id=account.id,
                    debit=line.debit,
                    credit=line.credit,
                    job_id=line.job_id or None,
                    employee_id=tags.employee_id,
                    vehicle_id=tags.vehicle_id,
                    memo=(line.memo or TEXT.EMPTY).strip() or None,
                )
            )
        return out
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def journal(books: Books, body: s.JournalVoucherIn) -> s.VoucherOut:
    """A balanced set of lines, except on accounts that only documents may move."""
    m = Meter(ACC_BANKING.METER_JOURNAL)
    try:
        async with db.transaction() as tx:
            narration = body.narration.strip()
            if len(narration) < ACC_BANKING.NARRATION_MIN:
                raise BadRequestError(ACC_BANKING.MSG_JOURNAL_NARRATION)
            lines = await _journal_lines(tx, books, body)
            debit = sum((x.debit for x in lines), ZERO)
            credit = sum((x.credit for x in lines), ZERO)
            if debit != credit:
                raise BadRequestError(
                    ACC_BANKING.MSG_JOURNAL_UNBALANCED.format(debit=debit, credit=credit), code=ACCOUNTS.CODE_UNBALANCED
                )
            return await _save_voucher(
                tx,
                books,
                kind=ACC_BANKING.KIND_JOURNAL,
                date=body.date,
                narration=narration,
                reference=(body.reference or TEXT.EMPTY).strip() or None,
                lines=lines,
                doc_type=ACCOUNTS.JOURNAL,
            )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def cancel_voucher(books: Books, voucher_id: str, body: s.CancelIn) -> s.VoucherOut:
    """Reverses the voucher's entry. Refused while any of its lines is reconciled."""
    m = Meter(ACC_BANKING.METER_CANCEL)
    try:
        async with db.transaction() as tx:
            row = await _get_row(tx, books, voucher_id)
            feature = MODULES.ACCOUNTS_ACCOUNTING if row.kind == ACC_BANKING.KIND_JOURNAL else MODULES.ACCOUNTS_BANKING
            await modules.assert_feature(books.caller, feature)
            if row.status != ACCOUNTS.POSTED:
                raise ConflictError(ACC_BANKING.MSG_ONLY_POSTED)
            reason = body.reason.strip()
            if len(reason) < ACCOUNTS.CANCEL_REASON_MIN:
                raise BadRequestError(ACC_BANKING.MSG_REASON)
            await reconciliation.assert_not_reconciled(tx, books, row.id)
            await engine.reverse_entries(tx, books, row.id, row.number)
            await query.update(
                AccVoucher,
                dict(status=ACCOUNTS.CANCELLED, cancelled_at=dt.datetime.now(dt.UTC), cancel_reason=reason),
                [query.eq(COL.ID, row.id)],
                actor=books.actor,
                tx=tx,
            )
            await _log(books, ACTION.CANCELLED, ACC_BANKING.TARGET_VOUCHER.format(number=row.number), tx, reason)
            return (await _views(tx, books, [await _get_row(tx, books, row.id)]))[0]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
