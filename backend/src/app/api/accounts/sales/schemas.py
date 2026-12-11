"""Bodies and responses of Sales (ACCOUNTS_API 6.4-6.8). Money and quantities are `Decimal`: JSON strings with three
places. Cost fields are filled only for callers with `accounts:viewMargin`; routes drop `None` so they never appear.

The `of(...)` constructors are pure mappers (no I/O), exempt from the Meter rule."""

import datetime as dt
from decimal import Decimal
from typing import Self

from pydantic import Field

from src.core.artifacts.constants.default import ACC_SALES, PayMethodName, QuotationSetStatusName
from src.db.models._base import ApiModel
from src.db.models.accounts import (
    AccCreditNote,
    AccCreditNoteLine,
    AccDeliveryNote,
    AccDeliveryNoteLine,
    AccQuotation,
    AccQuotationLine,
    AccReceipt,
    AccSalesInvoice,
    AccSalesInvoiceLine,
)

_AMOUNT = dict(max_digits=ACC_SALES.MAX_DIGITS, decimal_places=ACC_SALES.PLACES)


# ── Requests ─────────────────────────────────────────────────────────────────


class LineIn(ApiModel):
    item_id: str
    qty: Decimal = Field(**_AMOUNT)
    rate: Decimal = Field(**_AMOUNT)


class SalesDocIn(ApiModel):
    """Quotation or invoice body. `due_date` is the valid-until date on a quotation."""

    customer_id: str
    date: dt.date
    due_date: dt.date
    job_id: str | None = None
    reference: str | None = Field(default=None, max_length=ACC_SALES.REF_MAX)
    notes: str | None = Field(default=None, max_length=ACC_SALES.NOTES_MAX)
    lines: list[LineIn]


class QuotationStatusIn(ApiModel):
    status: QuotationSetStatusName


class CancelIn(ApiModel):
    reason: str = Field(max_length=ACC_SALES.REASON_MAX)


class DeliveryLineIn(ApiModel):
    item_id: str
    qty: Decimal = Field(**_AMOUNT)


class DeliveryNoteIn(ApiModel):
    invoice_id: str
    date: dt.date
    delivery_address: str | None = Field(default=None, max_length=ACC_SALES.ADDRESS_MAX)
    notes: str | None = Field(default=None, max_length=ACC_SALES.NOTES_MAX)
    lines: list[DeliveryLineIn]


class CreditNoteIn(ApiModel):
    customer_id: str
    date: dt.date
    invoice_id: str | None = None
    restock: bool = False
    job_id: str | None = None
    reference: str | None = Field(default=None, max_length=ACC_SALES.REF_MAX)
    notes: str | None = Field(default=None, max_length=ACC_SALES.NOTES_MAX)
    lines: list[LineIn]


class ReceiptAllocationIn(ApiModel):
    document_id: str
    amount: Decimal = Field(**_AMOUNT)


class ReceiptIn(ApiModel):
    customer_id: str
    date: dt.date
    method: PayMethodName
    account_id: str
    amount: Decimal = Field(**_AMOUNT)
    reference: str | None = Field(default=None, max_length=ACC_SALES.REF_MAX)
    notes: str | None = Field(default=None, max_length=ACC_SALES.NOTES_MAX)
    allocations: list[ReceiptAllocationIn] = Field(default_factory=list)


# ── Responses ────────────────────────────────────────────────────────────────


class LineOut(ApiModel):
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
    est_unit_cost: Decimal | None = None

    @classmethod
    def of(cls, row: AccQuotationLine | AccSalesInvoiceLine | AccCreditNoteLine, margin: bool) -> Self:
        return cls(
            id=row.id, item_id=row.item_id, item_code=row.item_code, name_en=row.name_en, name_ar=row.name_ar,
            uom=row.uom, qty=row.qty, rate=row.rate, amount=row.amount,
            unit_cost=row.unit_cost if margin else None, est_unit_cost=row.est_unit_cost if margin else None,
        )  # fmt: skip


class DeliveryLineOut(ApiModel):
    id: str
    item_id: str
    item_code: str
    name_en: str
    name_ar: str
    uom: str
    qty: Decimal

    @classmethod
    def of(cls, row: AccDeliveryNoteLine) -> Self:
        return cls(
            id=row.id, item_id=row.item_id, item_code=row.item_code, name_en=row.name_en, name_ar=row.name_ar,
            uom=row.uom, qty=row.qty,
        )  # fmt: skip


class QuotationOut(ApiModel):
    id: str
    number: str
    customer_id: str
    date: dt.date
    valid_until: dt.date
    job_id: str | None = None
    reference: str | None = None
    notes: str | None = None
    lines: list[LineOut]
    total: Decimal
    status: str
    invoice_id: str | None = None
    created_at: dt.datetime | None = None
    created_by: str | None = None

    @classmethod
    def of(cls, row: AccQuotation, lines: list[AccQuotationLine], margin: bool) -> Self:
        return cls(
            id=row.id, number=row.number, customer_id=row.customer_id, date=row.doc_date, valid_until=row.valid_until,
            job_id=row.job_id, reference=row.reference, notes=row.notes,
            lines=[LineOut.of(x, margin) for x in lines], total=row.total, status=row.status,
            invoice_id=row.invoice_id, created_at=row.creation_date, created_by=row.created_by,
        )  # fmt: skip


class InvoiceOut(ApiModel):
    """The invoice read model (`InvoiceView` in the mock): payment status, balance and, with margin rights, cost."""

    id: str
    number: str | None = None
    customer_id: str
    date: dt.date
    due_date: dt.date
    job_id: str | None = None
    reference: str | None = None
    notes: str | None = None
    lines: list[LineOut]
    total: Decimal
    paid: Decimal
    status: str
    quotation_id: str | None = None
    opening: bool = False
    created_at: dt.datetime | None = None
    created_by: str | None = None
    posted_at: dt.datetime | None = None
    cancelled_at: dt.datetime | None = None
    cancel_reason: str | None = None
    payment_status: str
    balance: Decimal
    cost: Decimal | None = None
    margin: Decimal | None = None

    @classmethod
    def of(
        cls, row: AccSalesInvoice, lines: list[AccSalesInvoiceLine], *, payment_status: str, balance: Decimal,
        cost: Decimal | None, margin: bool,
    ) -> Self:  # fmt: skip
        return cls(
            id=row.id, number=row.number, customer_id=row.customer_id, date=row.doc_date, due_date=row.due_date,
            job_id=row.job_id, reference=row.reference, notes=row.notes,
            lines=[LineOut.of(x, margin) for x in lines], total=row.total, paid=row.paid, status=row.status,
            quotation_id=row.quotation_id, opening=row.is_opening, created_at=row.creation_date,
            created_by=row.created_by, posted_at=row.posted_at, cancelled_at=row.cancelled_at,
            cancel_reason=row.cancel_reason, payment_status=payment_status, balance=balance,
            cost=cost if margin else None, margin=(row.total - cost) if margin and cost is not None else None,
        )  # fmt: skip


class OpenInvoiceOut(ApiModel):
    id: str
    number: str
    date: dt.date
    due_date: dt.date
    total: Decimal
    paid: Decimal
    balance: Decimal
    days_overdue: int


class DeliveryRemainingOut(ApiModel):
    item_id: str
    item_code: str
    name_en: str
    name_ar: str
    uom: str
    invoiced: Decimal
    delivered: Decimal


class DeliveryNoteOut(ApiModel):
    id: str
    number: str
    date: dt.date
    invoice_id: str
    customer_id: str
    delivery_address: str | None = None
    notes: str | None = None
    lines: list[DeliveryLineOut]
    created_at: dt.datetime | None = None
    created_by: str | None = None

    @classmethod
    def of(cls, row: AccDeliveryNote, lines: list[AccDeliveryNoteLine]) -> Self:
        return cls(
            id=row.id, number=row.number, date=row.doc_date, invoice_id=row.invoice_id, customer_id=row.customer_id,
            delivery_address=row.delivery_address, notes=row.notes, lines=[DeliveryLineOut.of(x) for x in lines],
            created_at=row.creation_date, created_by=row.created_by,
        )  # fmt: skip


class AllocationOut(ApiModel):
    document_id: str
    document_number: str
    amount: Decimal


class CreditNoteOut(ApiModel):
    id: str
    number: str
    customer_id: str
    invoice_id: str | None = None
    date: dt.date
    job_id: str | None = None
    reference: str | None = None
    notes: str | None = None
    restock: bool
    lines: list[LineOut]
    total: Decimal
    allocated: Decimal
    applications: list[AllocationOut] = Field(default_factory=list)
    status: str
    created_at: dt.datetime | None = None
    created_by: str | None = None
    posted_at: dt.datetime | None = None
    cancelled_at: dt.datetime | None = None
    cancel_reason: str | None = None

    @classmethod
    def of(
        cls, row: AccCreditNote, lines: list[AccCreditNoteLine], applications: list[AllocationOut], margin: bool
    ) -> Self:  # fmt: skip
        return cls(
            id=row.id, number=row.number, customer_id=row.customer_id, invoice_id=row.invoice_id, date=row.doc_date,
            job_id=row.job_id, reference=row.reference, notes=row.notes, restock=row.restock,
            lines=[LineOut.of(x, margin) for x in lines], total=row.total, allocated=row.allocated,
            applications=applications, status=row.status, created_at=row.creation_date, created_by=row.created_by,
            posted_at=row.posted_at, cancelled_at=row.cancelled_at, cancel_reason=row.cancel_reason,
        )  # fmt: skip


class ReceiptOut(ApiModel):
    id: str
    number: str
    date: dt.date
    customer_id: str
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

    @classmethod
    def of(cls, row: AccReceipt, allocations: list[AllocationOut]) -> Self:
        return cls(
            id=row.id, number=row.number, date=row.doc_date, customer_id=row.customer_id, method=row.method,
            account_id=row.account_id, amount=row.amount, reference=row.reference, notes=row.notes,
            allocations=allocations, status=row.status, created_at=row.creation_date, created_by=row.created_by,
            cancelled_at=row.cancelled_at, cancel_reason=row.cancel_reason,
        )  # fmt: skip
