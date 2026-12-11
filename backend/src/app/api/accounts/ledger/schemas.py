"""Responses of the ledger reads (ACCOUNTS_API 9.2, 9.3) and the SQL row shapes behind them.
Money and quantities are `Decimal`: JSON strings with three places."""

import datetime as dt
from decimal import Decimal

from src.app.api.accounts.setup.schemas import AccountOut
from src.db.models._base import ApiModel

# ── Responses ────────────────────────────────────────────────────────────────


class EntryLineOut(ApiModel):
    account_id: str
    debit: Decimal
    credit: Decimal
    customer_id: str | None = None
    vendor_id: str | None = None
    job_id: str | None = None
    memo: str | None = None


class EntryOut(ApiModel):
    id: str
    date: dt.date
    doc_type: str
    source_id: str
    number: str
    narration: str
    lines: list[EntryLineOut]
    reversal_of: str | None = None
    cleared_on: dict[str, dt.date] | None = None
    created_at: dt.datetime | None = None
    created_by: str | None = None


class TrialBalanceRowOut(ApiModel):
    account: AccountOut
    debit: Decimal
    credit: Decimal


class TrialBalanceOut(ApiModel):
    rows: list[TrialBalanceRowOut]
    total_debit: Decimal
    total_credit: Decimal


class LedgerRowOut(ApiModel):
    date: dt.date
    number: str
    doc_type: str
    source_id: str
    narration: str
    debit: Decimal
    credit: Decimal
    balance: Decimal


class AccountLedgerOut(ApiModel):
    opening: Decimal
    rows: list[LedgerRowOut]
    closing: Decimal


class MovementOut(ApiModel):
    id: str
    item_id: str
    date: dt.date
    doc_type: str
    source_id: str
    number: str
    qty: Decimal
    unit_cost: Decimal | None = None
    balance_qty: Decimal
    party_name: str | None = None
    created_at: dt.datetime | None = None


# ── SQL rows ─────────────────────────────────────────────────────────────────


class EntryLineRow(ApiModel):
    """One journal line with its entry's header (ACC_LEDGER.SQL_ENTRIES)."""

    id: str
    entry_date: dt.date
    doc_type: str
    source_id: str
    number: str
    narration: str
    reversal_of: str | None = None
    created_by: str | None = None
    created_at: dt.datetime | None = None
    account_id: str
    debit: Decimal
    credit: Decimal
    customer_id: str | None = None
    vendor_id: str | None = None
    job_id: str | None = None
    memo: str | None = None
    cleared_on: dt.date | None = None


class NetRow(ApiModel):
    """Debit minus credit of one account (ACC_LEDGER.SQL_NET_BY_ACCOUNT)."""

    account_id: str
    balance: Decimal


class LedgerLineRow(ApiModel):
    entry_date: dt.date
    number: str
    doc_type: str
    source_id: str
    narration: str
    memo: str | None = None
    debit: Decimal
    credit: Decimal


class MovementRow(ApiModel):
    id: str
    item_id: str
    move_date: dt.date
    doc_type: str
    source_id: str
    number: str
    qty: Decimal
    unit_cost: Decimal
    balance_qty: Decimal
    party_name: str | None = None
    created_at: dt.datetime | None = None
