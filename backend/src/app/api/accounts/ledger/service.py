"""Read side of the ledger (ACCOUNTS_API 9.2, 9.3): journal register, trial balance, account and party
ledgers, item ledger. Mirrors the frontend mock's `ledger.service.ts`. Nothing here writes."""

import datetime as dt
from decimal import Decimal

from src.app.api.accounts import engine
from src.app.api.accounts.access import Books
from src.app.api.accounts.ledger import schemas as s
from src.app.api.accounts.setup.schemas import AccountOut
from src.core.artifacts.constants.default import ACC_LEDGER, ACCOUNTS, COL
from src.core.exceptions import BadRequestError, NotFoundError
from src.core.lib import db, query
from src.core.lib.money import ZERO, round3
from src.core.utils.metering import Meter
from src.db.models.accounts import AccAccount, AccItem

_PROFIT_AND_LOSS = (ACCOUNTS.INCOME, ACCOUNTS.EXPENSE)


def like_pattern(text: str | None) -> str | None:
    """`%text%` for LIKE, with the wildcard characters in `text` escaped; None when blank. Pure helper."""
    clean = (text or ACC_LEDGER.BLANK).strip()
    if not clean:
        return None
    for raw, escaped in ACC_LEDGER.LIKE_ESCAPES:
        clean = clean.replace(raw, escaped)
    return ACC_LEDGER.LIKE_WRAP.format(text=clean)


def check_period(date_from: dt.date | None, date_to: dt.date | None) -> None:
    """400 for a range that ends before it starts, which would otherwise come back as an empty report.
    Trivial helper, no Meter needed."""
    if date_from and date_to and date_from > date_to:
        raise BadRequestError(ACC_LEDGER.MSG_PERIOD_ORDER)


async def entries(
    books: Books, date_from: dt.date | None, date_to: dt.date | None, doc_type: str | None, search: str | None
) -> list[s.EntryOut]:
    """Journal entries with their lines, newest first."""
    m = Meter(ACC_LEDGER.METER_ENTRIES)
    try:
        check_period(date_from, date_to)
        rows = await db.fetch_all_as(
            s.EntryLineRow,
            ACC_LEDGER.SQL_ENTRIES,
            dict(
                company_id=books.company_id, date_from=date_from, date_to=date_to, doc_type=doc_type or None,
                search=like_pattern(search),
            ),
            name=ACC_LEDGER.METER_ENTRIES_SQL,
        )  # fmt: skip
        found: dict[str, s.EntryOut] = {}
        for r in rows:
            entry = found.get(r.id)
            if entry is None:
                entry = found[r.id] = s.EntryOut(
                    id=r.id, date=r.entry_date, doc_type=r.doc_type, source_id=r.source_id, number=r.number,
                    narration=r.narration, lines=[], reversal_of=r.reversal_of, created_at=r.created_at,
                    created_by=r.created_by,
                )  # fmt: skip
            entry.lines.append(
                s.EntryLineOut(
                    account_id=r.account_id,
                    debit=r.debit,
                    credit=r.credit,
                    customer_id=r.customer_id,
                    vendor_id=r.vendor_id,
                    job_id=r.job_id,
                    memo=r.memo,
                )  # fmt: skip
            )
            if r.cleared_on is not None:
                entry.cleared_on = {**(entry.cleared_on or {}), r.account_id: r.cleared_on}
        return list(found.values())
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def net_by_account(
    books: Books, date_from: dt.date | None, date_to: dt.date | None, *, carry_balance_sheet: bool = False
) -> dict[str, Decimal]:
    """Debit minus credit per account. With `carry_balance_sheet`, balance sheet accounts count from the
    beginning up to `date_to`, and only income and expense start at `date_from`; otherwise every account
    counts only between the two dates (either may be open)."""
    m = Meter(ACC_LEDGER.METER_NET)
    try:
        rows = await db.fetch_all_as(
            s.NetRow,
            ACC_LEDGER.SQL_NET_BY_ACCOUNT,
            dict(company_id=books.company_id, date_from=date_from, date_to=date_to, carry=carry_balance_sheet),
            name=ACC_LEDGER.METER_NET_SQL,
        )
        return {r.account_id: r.balance for r in rows}
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def chart(books: Books) -> list[AccAccount]:
    """Every account of the company by code."""
    return await query.fetch_all(AccAccount, [query.eq(COL.COMPANY_ID, books.company_id)], order_by=[(COL.CODE, False)])


async def trial_balance(books: Books, date_from: dt.date | None, date_to: dt.date | None) -> s.TrialBalanceOut:
    """Closing debit and credit per account. Earlier profit and loss rolls into Retained Earnings."""
    m = Meter(ACC_LEDGER.METER_TRIAL_BALANCE)
    try:
        check_period(date_from, date_to)
        accounts = await chart(books)
        net = await net_by_account(books, date_from, date_to, carry_balance_sheet=True)
        if date_from is not None:
            earlier = await db.fetch_value(
                ACC_LEDGER.SQL_EARLIER_PROFIT,
                dict(company_id=books.company_id, date_from=date_from),
                name=ACC_LEDGER.METER_EARLIER_SQL,
            )
            retained = next((a for a in accounts if a.system_key == ACCOUNTS.SYS_RETAINED_EARNINGS), None)
            if earlier and retained is not None:
                net[retained.id] = net.get(retained.id, ZERO) + earlier
        rows = [
            s.TrialBalanceRowOut(account=AccountOut.of(a), debit=max(net[a.id], ZERO), credit=max(-net[a.id], ZERO))
            for a in accounts
            if not a.is_group and net.get(a.id, ZERO) != 0
        ]
        return s.TrialBalanceOut(
            rows=rows,
            total_debit=sum((r.debit for r in rows), ZERO),
            total_credit=sum((r.credit for r in rows), ZERO),
        )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def account_ledger(
    books: Books,
    account_id: str | None,
    customer_id: str | None,
    vendor_id: str | None,
    date_from: dt.date | None,
    date_to: dt.date | None,
) -> s.AccountLedgerOut:
    """Running ledger of one account; with a customer or vendor, that party's statement."""
    m = Meter(ACC_LEDGER.METER_ACCOUNT)
    try:
        check_period(date_from, date_to)
        if not (account_id or customer_id or vendor_id):
            raise BadRequestError(ACC_LEDGER.MSG_CHOOSE_ACCOUNT)
        if account_id is None:
            accounts = await engine.system_accounts(books)
            control = ACCOUNTS.SYS_RECEIVABLES if customer_id else ACCOUNTS.SYS_PAYABLES
            account_id = accounts[control].id
        binds = dict(
            company_id=books.company_id, account_id=account_id, customer_id=customer_id or None,
            vendor_id=vendor_id or None, date_from=date_from, date_to=date_to,
        )  # fmt: skip
        opening = ZERO
        if date_from is not None:
            opening = await db.fetch_value(ACC_LEDGER.SQL_LEDGER_OPENING, binds, name=ACC_LEDGER.METER_ACCOUNT_SQL)
            opening = round3(opening or ZERO)
        lines = await db.fetch_all_as(
            s.LedgerLineRow, ACC_LEDGER.SQL_LEDGER_LINES, binds, name=ACC_LEDGER.METER_ACCOUNT_SQL
        )
        balance = opening
        rows: list[s.LedgerRowOut] = []
        for line in lines:
            balance += line.debit - line.credit
            narration = (
                ACC_LEDGER.NARRATION_MEMO.format(narration=line.narration, memo=line.memo)
                if line.memo
                else line.narration
            )
            rows.append(
                s.LedgerRowOut(
                    date=line.entry_date,
                    number=line.number,
                    doc_type=line.doc_type,
                    source_id=line.source_id,
                    narration=narration,
                    debit=line.debit,
                    credit=line.credit,
                    balance=balance,
                )  # fmt: skip
            )
        return s.AccountLedgerOut(opening=opening, rows=rows, closing=balance)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def item_ledger(books: Books, item_id: str) -> list[s.MovementOut]:
    """An item's stock movements in date order with the running balance."""
    m = Meter(ACC_LEDGER.METER_ITEM)
    try:
        item = await query.fetch_one(AccItem, [query.eq(COL.COMPANY_ID, books.company_id), query.eq(COL.ID, item_id)])
        if item is None:
            raise NotFoundError(ACC_LEDGER.MSG_ITEM_NOT_FOUND)
        rows = await db.fetch_all_as(
            s.MovementRow,
            ACC_LEDGER.SQL_ITEM_LEDGER,
            dict(company_id=books.company_id, item_id=item_id),
            name=ACC_LEDGER.METER_ITEM_SQL,
        )
        show_cost = books.can(ACCOUNTS.PERM_VIEW_MARGIN)
        return [
            s.MovementOut(
                id=r.id,
                item_id=r.item_id,
                date=r.move_date,
                doc_type=r.doc_type,
                source_id=r.source_id,
                number=r.number,
                qty=r.qty,
                unit_cost=r.unit_cost if show_cost else None,
                balance_qty=r.balance_qty,
                party_name=r.party_name,
                created_at=r.created_at,
            )  # fmt: skip
            for r in rows
        ]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
