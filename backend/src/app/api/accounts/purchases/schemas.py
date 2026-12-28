"""Bodies and responses of Purchases (ACCOUNTS_API 7). Money and quantities are `Decimal`: JSON strings, 3 places."""

import datetime as dt
from decimal import Decimal

from pydantic import Field

from src.app.api.accounts.fx.schemas import FxIn, FxLineOut, FxOut
from src.core.artifacts.constants.default import ACC_PURCHASES as P
from src.core.artifacts.constants.default import ACCOUNTS, LIMITS, PurchaseOrderSetStatusName, PurchasePayMethodName
from src.db.models._base import ApiModel


class LineIn(ApiModel):
    item_id: str
    qty: Decimal = Field(max_digits=P.MAX_DIGITS)
    rate: Decimal = Field(max_digits=P.MAX_DIGITS)


class ExpenseIn(ApiModel):
    account_id: str
    description: str = Field(max_length=P.DESCRIPTION_MAX)
    amount: Decimal = Field(max_digits=P.MAX_DIGITS)


class BillIn(FxIn):
    vendor_id: str
    vendor_ref: str | None = Field(default=None, max_length=P.VENDOR_REF_MAX)
    date: dt.date
    due_date: dt.date
    job_id: str | None = None
    reference: str | None = Field(default=None, max_length=P.REF_MAX)
    notes: str | None = Field(default=None, max_length=P.NOTES_MAX)
    lines: list[LineIn] = Field(default_factory=list)
    expense_lines: list[ExpenseIn] = Field(default_factory=list)


class ReturnIn(ApiModel):
    vendor_id: str
    date: dt.date
    bill_id: str | None = None
    job_id: str | None = None
    reference: str | None = Field(default=None, max_length=P.REF_MAX)
    notes: str | None = Field(default=None, max_length=P.NOTES_MAX)
    lines: list[LineIn] = Field(default_factory=list)


class AllocationIn(ApiModel):
    document_id: str
    amount: Decimal = Field(max_digits=P.MAX_DIGITS)
    narration: str | None = Field(default=None, max_length=ACCOUNTS.ALLOC_NARRATION_MAX)


class PaymentIn(FxIn):
    vendor_id: str
    date: dt.date
    method: PurchasePayMethodName
    account_id: str
    amount: Decimal = Field(max_digits=P.MAX_DIGITS)
    reference: str | None = Field(default=None, max_length=LIMITS.NAME_MAX)
    notes: str | None = Field(default=None, max_length=P.NOTES_MAX)
    allocations: list[AllocationIn] = Field(default_factory=list)


class OrderIn(FxIn):
    vendor_id: str
    date: dt.date
    expected_date: dt.date
    job_id: str | None = None
    reference: str | None = Field(default=None, max_length=P.REF_MAX)
    delivery_address: str | None = Field(default=None, max_length=P.ADDRESS_MAX)
    notes: str | None = Field(default=None, max_length=P.NOTES_MAX)
    lines: list[LineIn] = Field(default_factory=list)


class OrderStatusIn(ApiModel):
    status: PurchaseOrderSetStatusName


class CancelIn(ApiModel):
    reason: str = Field(max_length=P.REASON_MAX)


class LineOut(FxLineOut):
    id: str
    item_id: str
    item_code: str
    name_en: str
    name_ar: str
    uom: str
    qty: Decimal
    rate: Decimal
    amount: Decimal
    unit_cost: Decimal | None = None


class ExpenseOut(FxLineOut):
    id: str
    account_id: str
    account_code: str
    account_name: str
    description: str
    amount: Decimal


class BillOut(FxOut):
    id: str
    number: str | None = None
    vendor_id: str
    vendor_ref: str | None = None
    date: dt.date
    due_date: dt.date
    job_id: str | None = None
    reference: str | None = None
    notes: str | None = None
    lines: list[LineOut]
    expense_lines: list[ExpenseOut]
    total: Decimal
    paid: Decimal
    status: str
    opening: bool = False
    payment_status: str
    balance: Decimal
    created_at: dt.datetime | None = None
    created_by: str | None = None
    posted_at: dt.datetime | None = None
    cancelled_at: dt.datetime | None = None
    cancel_reason: str | None = None


class AllocationOut(ApiModel):
    document_id: str
    document_number: str
    amount: Decimal
    narration: str | None = None
    #: In the document's currency (foreign-currency documents only).
    fx_amount: Decimal | None = None


class ReturnOut(FxOut):
    id: str
    number: str
    vendor_id: str
    bill_id: str | None = None
    date: dt.date
    job_id: str | None = None
    reference: str | None = None
    notes: str | None = None
    lines: list[LineOut]
    total: Decimal
    allocated: Decimal
    applications: list[AllocationOut]
    status: str
    created_at: dt.datetime | None = None
    created_by: str | None = None
    posted_at: dt.datetime | None = None
    cancelled_at: dt.datetime | None = None
    cancel_reason: str | None = None


class PaymentOut(FxOut):
    id: str
    number: str
    date: dt.date
    vendor_id: str
    method: str
    account_id: str
    amount: Decimal
    reference: str | None = None
    notes: str | None = None
    allocations: list[AllocationOut]
    status: str
    created_at: dt.datetime | None = None
    created_by: str | None = None
    cancelled_at: dt.datetime | None = None
    cancel_reason: str | None = None


class OpenDocumentOut(FxOut):
    id: str
    number: str
    date: dt.date
    due_date: dt.date
    total: Decimal
    paid: Decimal
    balance: Decimal
    days_overdue: int


class OrderOut(FxOut):
    id: str
    number: str
    vendor_id: str
    date: dt.date
    expected_date: dt.date
    job_id: str | None = None
    reference: str | None = None
    delivery_address: str | None = None
    notes: str | None = None
    lines: list[LineOut]
    total: Decimal
    status: str
    bill_id: str | None = None
    created_at: dt.datetime | None = None
    created_by: str | None = None
