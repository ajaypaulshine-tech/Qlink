"""Bank reconciliation (ACCOUNTS_API 8.3): one line per journal entry touching a bank account, ticked with a
`cleared_on` date stored on the entry's lines of that account. Mirrors the mock's `reconciliationService`."""

import datetime as dt
from decimal import Decimal

from src.app.api.accounts.access import Books
from src.app.api.accounts.banking import schemas as s
from src.app.api.accounts.setup.schemas import AccountOut
from src.app.api.common import activity
from src.core.artifacts.constants.default import ACC_BANKING, ACCOUNTS, ACTION, COL, MODULE_NAME
from src.core.exceptions import BadRequestError, ConflictError, NotFoundError
from src.core.lib import db, query
from src.core.lib.money import ZERO, to_decimal
from src.core.utils.metering import Meter
from src.db.models.accounts import AccAccount, AccJournalLine


class MoneyLine(s.BankLine):
    """A bank line plus the account it is on and the entry it reverses (internal)."""

    account_id: str
    reversal_of: str | None = None


def _net(lines: list[MoneyLine]) -> Decimal:
    """Money in minus money out. Pure sum, no I/O."""
    return sum((x.debit - x.credit for x in lines), ZERO)


def _plain(line: MoneyLine) -> s.BankLine:
    """The line as the API shows it, without the internal fields. Pure mapping, no I/O."""
    return s.BankLine(
        entry_id=line.entry_id,
        date=line.date,
        number=line.number,
        doc_type=line.doc_type,
        source_id=line.source_id,
        narration=line.narration,
        debit=line.debit,
        credit=line.credit,
        cleared_on=line.cleared_on,
    )


async def bank_lines(books: Books, account_id: str | None, *, tx: query.Runner = None) -> list[MoneyLine]:
    """Every posting on cash and bank accounts (or one), one line per entry. Opening balances count as cleared."""
    m = Meter(ACC_BANKING.METER_BANK_LINES)
    try:
        rows = await (tx or db).fetch_all(
            ACC_BANKING.SQL_MONEY_LINES,
            dict(company_id=books.company_id, account_id=account_id),
            name=ACC_BANKING.METER_BANK_LINES,
        )
        return [
            MoneyLine(
                account_id=r[COL.ACCOUNT_ID],
                entry_id=r[COL.ENTRY_ID],
                date=r[COL.ENTRY_DATE],
                number=r[COL.NUMBER],
                doc_type=r[COL.DOC_TYPE],
                source_id=r[COL.SOURCE_ID],
                narration=r[COL.NARRATION],
                debit=to_decimal(r[COL.DEBIT]),
                credit=to_decimal(r[COL.CREDIT]),
                reversal_of=r[COL.REVERSAL_OF],
                cleared_on=r[COL.CLEARED_ON] or (r[COL.ENTRY_DATE] if r[COL.DOC_TYPE] == ACCOUNTS.OPENING else None),
            )
            for r in rows
        ]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def assert_not_reconciled(tx: query.Runner, books: Books, source_id: str) -> None:
    """409 RECONCILED when any line of the document's entries is ticked on a bank statement."""
    m = Meter(ACC_BANKING.METER_RECONCILED)
    try:
        ticked = await tx.fetch_value(
            ACC_BANKING.SQL_RECONCILED,
            dict(company_id=books.company_id, source_id=source_id),
            name=ACC_BANKING.METER_RECONCILED,
        )
        if ticked:
            raise ConflictError(ACC_BANKING.MSG_RECONCILED, code=ACCOUNTS.CODE_RECONCILED)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _bank_account(books: Books, account_id: str, tx: query.Runner = None) -> AccAccount:
    m = Meter(ACC_BANKING.METER_BANK_ACCOUNT_GET)
    try:
        account = await query.fetch_one(
            AccAccount, [query.eq(COL.COMPANY_ID, books.company_id), query.eq(COL.ID, account_id)], tx=tx
        )
        if account is None:
            raise NotFoundError(ACC_BANKING.MSG_ACCOUNT_NOT_FOUND)
        if not account.is_bank:
            raise BadRequestError(ACC_BANKING.MSG_BANK_ONLY)
        return account
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def get_reconciliation(books: Books, account_id: str, statement_date: dt.date) -> s.ReconciliationView:
    m = Meter(ACC_BANKING.METER_RECON_GET)
    try:
        account = await _bank_account(books, account_id)
        every = [x for x in await bank_lines(books, account_id) if x.date <= statement_date]
        # A cancelled document and its reversal cancel out; hide the pair unless one side is already ticked.
        reversed_ids = {x.entry_id for x in every if x.reversal_of} | {x.reversal_of for x in every if x.reversal_of}
        lines = [
            x for x in every if (x.cleared_on == statement_date if x.cleared_on else x.entry_id not in reversed_ids)
        ]
        cleared = _net([x for x in every if x.cleared_on and x.cleared_on <= statement_date])
        return s.ReconciliationView(
            account=AccountOut.of(account),
            statement_date=statement_date,
            book_balance=_net(every),
            cleared_balance=cleared,
            lines=[_plain(x) for x in lines],
        )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def set_cleared(books: Books, account_id: str, body: s.ClearLinesIn) -> None:
    """Ticks (a date) or unticks (null) lines against a statement."""
    m = Meter(ACC_BANKING.METER_RECON_SET)
    try:
        async with db.transaction() as tx:
            account = await _bank_account(books, account_id, tx)
            on_account = {x.entry_id: x for x in await bank_lines(books, account_id, tx=tx)}
            changed = 0
            for entry_id in body.entry_ids:
                line = on_account.get(entry_id)
                if line is None:
                    raise BadRequestError(ACC_BANKING.MSG_NOT_ON_ACCOUNT)
                if line.doc_type == ACCOUNTS.OPENING:
                    continue
                if body.cleared_on and body.cleared_on < line.date:
                    raise BadRequestError(ACC_BANKING.MSG_AFTER_STATEMENT.format(number=line.number))
                await query.update(
                    AccJournalLine,
                    {COL.CLEARED_ON: body.cleared_on},
                    [
                        query.eq(COL.COMPANY_ID, books.company_id),
                        query.eq(COL.ENTRY_ID, entry_id),
                        query.eq(COL.ACCOUNT_ID, account_id),
                    ],
                    actor=books.actor,
                    tx=tx,
                )
                changed += 1
            details = (
                ACC_BANKING.DETAILS_TICKED.format(count=changed, date=body.cleared_on)
                if body.cleared_on
                else ACC_BANKING.DETAILS_UNTICKED.format(count=changed)
            )
            await activity.record(
                books.caller,
                action=ACTION.UPDATED,
                module=MODULE_NAME.ACCOUNTS,
                target=ACC_BANKING.TARGET_RECONCILIATION.format(code=account.code, name=account.name),
                details=details,
                company_id=books.company_id,
                tx=tx,
            )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
