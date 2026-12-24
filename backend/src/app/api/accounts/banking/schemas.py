"""Bodies and responses of banking: bank accounts, vouchers, reconciliation (ACCOUNTS_API 8.1 - 8.3).
Money is `Decimal`: JSON strings with three places."""

import datetime as dt
from decimal import Decimal

from pydantic import Field

from src.app.api.accounts.setup.schemas import AccountOut
from src.core.artifacts.constants.default import ACC_BANKING, LIMITS, MoneyKindName, VoucherKindName
from src.db.models._base import ApiModel

ZERO_AMOUNT = Decimal(0)


class BankAccountIn(ApiModel):
    code: str = Field(min_length=1, max_length=LIMITS.CODE_MAX)
    name: str = Field(min_length=1, max_length=LIMITS.NAME_MAX)
    bank_name: str = Field(max_length=ACC_BANKING.BANK_NAME_MAX)
    account_number: str = Field(max_length=ACC_BANKING.REF_MAX)
    iban: str | None = Field(default=None, max_length=ACC_BANKING.REF_MAX)
    opening_balance: Decimal = Field(
        default=ZERO_AMOUNT, max_digits=ACC_BANKING.MAX_DIGITS, decimal_places=ACC_BANKING.PLACES
    )


class MoneyAccountView(ApiModel):
    account: AccountOut
    balance: Decimal
    uncleared: int
    last_reconciled_on: dt.date | None = None


class JournalLineIn(ApiModel):
    account_id: str
    debit: Decimal = Field(default=ZERO_AMOUNT, max_digits=ACC_BANKING.MAX_DIGITS, decimal_places=ACC_BANKING.PLACES)
    credit: Decimal = Field(default=ZERO_AMOUNT, max_digits=ACC_BANKING.MAX_DIGITS, decimal_places=ACC_BANKING.PLACES)
    job_id: str | None = None
    employee_id: str | None = None
    vehicle_id: str | None = None
    memo: str | None = Field(default=None, max_length=ACC_BANKING.NARRATION_MAX)


class JournalLineOut(ApiModel):
    account_id: str
    debit: Decimal
    credit: Decimal
    customer_id: str | None = None
    vendor_id: str | None = None
    job_id: str | None = None
    employee_id: str | None = None
    vehicle_id: str | None = None
    memo: str | None = None


class JournalVoucherIn(ApiModel):
    date: dt.date
    narration: str = Field(max_length=ACC_BANKING.NARRATION_MAX)
    reference: str | None = Field(default=None, max_length=ACC_BANKING.REF_MAX)
    lines: list[JournalLineIn]


class ContraIn(ApiModel):
    date: dt.date
    from_account_id: str
    to_account_id: str
    amount: Decimal = Field(max_digits=ACC_BANKING.MAX_DIGITS, decimal_places=ACC_BANKING.PLACES)
    reference: str | None = Field(default=None, max_length=ACC_BANKING.REF_MAX)
    narration: str | None = Field(default=None, max_length=ACC_BANKING.NARRATION_MAX)


class MoneyInOutIn(ApiModel):
    kind: MoneyKindName
    date: dt.date
    account_id: str
    counter_account_id: str
    amount: Decimal = Field(max_digits=ACC_BANKING.MAX_DIGITS, decimal_places=ACC_BANKING.PLACES)
    narration: str = Field(max_length=ACC_BANKING.NARRATION_MAX)
    reference: str | None = Field(default=None, max_length=ACC_BANKING.REF_MAX)
    job_id: str | None = None
    #: Who and which vehicle the money was for (travel, fuel, maintenance). Tags the non-cash line.
    employee_id: str | None = None
    vehicle_id: str | None = None


class CancelIn(ApiModel):
    reason: str = Field(max_length=ACC_BANKING.NARRATION_MAX)


class VoucherOut(ApiModel):
    id: str
    number: str
    kind: VoucherKindName
    date: dt.date
    narration: str
    reference: str | None = None
    lines: list[JournalLineOut]
    total: Decimal
    account_id: str | None = None
    counter_account_id: str | None = None
    job_id: str | None = None
    status: str
    created_at: dt.datetime | None = None
    created_by: str | None = None
    cancelled_at: dt.datetime | None = None
    cancel_reason: str | None = None


class BankLine(ApiModel):
    entry_id: str
    date: dt.date
    number: str
    doc_type: str
    source_id: str
    narration: str
    debit: Decimal
    credit: Decimal
    cleared_on: dt.date | None = None


class ReconciliationView(ApiModel):
    account: AccountOut
    statement_date: dt.date
    book_balance: Decimal
    cleared_balance: Decimal
    lines: list[BankLine]


class ClearLinesIn(ApiModel):
    entry_ids: list[str]
    cleared_on: dt.date | None = None
