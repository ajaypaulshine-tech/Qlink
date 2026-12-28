"""Accounts models: one per ACC_* table. Reads and writes use the table itself (no views).

Money and quantities are `Decimal` (NUMERIC(18,3)); JSON shows them as strings such as "1234.500" (spec 2.4).
Generated field list matches src/db/oracle/ddl/19..47_acc_*.sql; a document response model composes these.
"""

import datetime as dt
from decimal import Decimal
from typing import ClassVar

from pydantic import Field

from src.core.artifacts.constants.default import ACC_FX, ACC_TABLES, ACCOUNTS, STATE
from src.db.models._base import Entity


class AccSettings(Entity):
    """Accounts settings, one row per company."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.SETTINGS

    id: str
    company_id: str
    allow_negative_stock: bool = False
    ageing_buckets: list[int] = Field(default_factory=lambda: list(ACCOUNTS.DEFAULT_AGEING_BUCKETS))
    lock_date: dt.date | None = None
    fiscal_year_start_month: int = 1
    print_logo: str | None = None
    print_header: str | None = None
    print_footer: str | None = None
    print_accent: str | None = None
    print_bank_account_id: str | None = None
    reminder_days_before: int = ACCOUNTS.DEFAULT_REMINDER_DAYS_BEFORE
    reminder_repeat_days: int = ACCOUNTS.DEFAULT_REMINDER_REPEAT_DAYS
    reminder_message: str | None = None
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccNumberSeries(Entity):
    """Document number series."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.NUMBER_SERIES

    id: str
    company_id: str
    doc_type: str
    label: str
    prefix: str
    next_number: int = 1
    padding: int = ACCOUNTS.DEFAULT_PADDING
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccAccount(Entity):
    """Chart of accounts."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.ACCOUNT

    id: str
    company_id: str
    code: str
    name: str
    type: str
    parent_id: str | None = None
    is_group: bool = False
    system_key: str | None = None
    is_bank: bool = False
    is_cash: bool = False
    is_trading: bool = False
    bank_name: str | None = None
    bank_account_number: str | None = None
    iban: str | None = None
    status: str = STATE.ACTIVE
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccCustomer(Entity):
    """Customers."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.CUSTOMER

    id: str
    company_id: str
    code: str
    name: str
    contact_person: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    registration_no: str | None = None
    payment_terms_days: int = 0
    opening_balance: Decimal = Decimal(0)
    status: str = STATE.ACTIVE
    currency_code: str = ACC_FX.BASE
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccVendor(Entity):
    """Vendors."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.VENDOR

    id: str
    company_id: str
    code: str
    name: str
    contact_person: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    registration_no: str | None = None
    payment_terms_days: int = 0
    opening_balance: Decimal = Decimal(0)
    status: str = STATE.ACTIVE
    currency_code: str = ACC_FX.BASE
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccItem(Entity):
    """Items (stock and service)."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.ITEM

    id: str
    company_id: str
    code: str
    name_en: str
    name_ar: str
    kind: str
    uom: str
    purchase_price: Decimal = Decimal(0)
    selling_price: Decimal = Decimal(0)
    opening_qty: Decimal = Decimal(0)
    opening_rate: Decimal = Decimal(0)
    stock_qty: Decimal = Decimal(0)
    avg_cost: Decimal = Decimal(0)
    reorder_level: Decimal | None = None
    reorder_qty: Decimal | None = None
    preferred_vendor_id: str | None = None
    status: str = STATE.ACTIVE
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccJob(Entity):
    """Jobs / projects."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.JOB

    id: str
    company_id: str
    code: str
    name: str
    customer_id: str | None = None
    status: str = ACCOUNTS.OPEN
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccVehicle(Entity):
    """Company vehicles that fuel, travel and maintenance expenses are tagged to."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.VEHICLE

    id: str
    company_id: str
    code: str
    name: str
    employee_id: str | None = None
    status: str = STATE.ACTIVE
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccAttachment(Entity):
    """A file attached to an invoice, bill or voucher, as listed: read from ACC_ATTACHMENT_V, without the content."""

    table: ClassVar[str | None] = ACC_TABLES.ATTACHMENT

    id: str
    company_id: str
    doc_type: str
    doc_id: str
    file_name: str
    mime_type: str
    size_bytes: int
    created_by: str | None = None
    created_at: dt.datetime | None = None


class AccAttachmentFile(Entity):
    """The whole ACC_ATTACHMENT row, content included: written on upload, read only to open one file."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.ATTACHMENT

    id: str
    company_id: str
    doc_type: str
    doc_id: str
    file_name: str
    mime_type: str
    size_bytes: int
    content: str | None = None


class AccJournalEntry(Entity):
    """Journal entries (immutable once posted)."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.JOURNAL_ENTRY

    id: str
    company_id: str
    entry_date: dt.date
    doc_type: str
    source_id: str
    number: str
    narration: str
    reversal_of: str | None = None
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccJournalLine(Entity):
    """Journal entry lines."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.JOURNAL_LINE

    id: str
    company_id: str
    entry_id: str
    line_no: int
    account_id: str
    debit: Decimal = Decimal(0)
    credit: Decimal = Decimal(0)
    customer_id: str | None = None
    vendor_id: str | None = None
    job_id: str | None = None
    employee_id: str | None = None
    vehicle_id: str | None = None
    memo: str | None = None
    cleared_on: dt.date | None = None
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccStockMovement(Entity):
    """Stock movements."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.STOCK_MOVEMENT

    id: str
    company_id: str
    item_id: str
    move_date: dt.date
    doc_type: str
    source_id: str
    number: str
    qty: Decimal
    unit_cost: Decimal
    balance_qty: Decimal
    party_name: str | None = None
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccQuotation(Entity):
    """Quotations (no ledger posting)."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.QUOTATION

    id: str
    company_id: str
    number: str
    customer_id: str
    doc_date: dt.date
    valid_until: dt.date
    job_id: str | None = None
    reference: str | None = None
    notes: str | None = None
    attention: str | None = None
    contact: str | None = None
    doc_title: str | None = None
    rfq_date: dt.date | None = None
    quote_by: str | None = None
    delivery_lead_time: str | None = None
    payment_terms: str | None = None
    general_note: str | None = None
    discount: Decimal = Decimal(0)
    total: Decimal = Decimal(0)
    status: str = ACCOUNTS.DRAFT
    invoice_id: str | None = None
    currency_code: str = ACC_FX.BASE
    exchange_rate: Decimal = Decimal(1)
    fx_total: Decimal | None = None
    fx_discount: Decimal | None = None
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccQuotationLine(Entity):
    """Quotation lines."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.QUOTATION_LINE

    id: str
    company_id: str
    quotation_id: str
    line_no: int
    item_id: str
    item_code: str
    name_en: str
    name_ar: str
    uom: str
    qty: Decimal
    rate: Decimal = Decimal(0)
    amount: Decimal = Decimal(0)
    unit_cost: Decimal | None = None
    est_unit_cost: Decimal | None = None
    fx_rate: Decimal | None = None
    fx_amount: Decimal | None = None
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccSalesInvoice(Entity):
    """Sales invoices."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.SALES_INVOICE

    id: str
    company_id: str
    number: str | None = None
    customer_id: str
    doc_date: dt.date
    due_date: dt.date
    job_id: str | None = None
    reference: str | None = None
    notes: str | None = None
    discount: Decimal = Decimal(0)
    total: Decimal = Decimal(0)
    paid: Decimal = Decimal(0)
    status: str = ACCOUNTS.DRAFT
    quotation_id: str | None = None
    is_opening: bool = False
    attention: str | None = None
    contact: str | None = None
    doc_title: str | None = None
    rfq_reference: str | None = None
    rfq_date: dt.date | None = None
    quote_by: str | None = None
    is_proforma: bool = False
    proforma_number: str | None = None
    posted_at: dt.datetime | None = None
    cancelled_at: dt.datetime | None = None
    cancel_reason: str | None = None
    currency_code: str = ACC_FX.BASE
    exchange_rate: Decimal = Decimal(1)
    fx_total: Decimal | None = None
    fx_discount: Decimal | None = None
    fx_paid: Decimal = Decimal(0)
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccSalesInvoiceLine(Entity):
    """Sales invoice lines."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.SALES_INVOICE_LINE

    id: str
    company_id: str
    sales_invoice_id: str
    line_no: int
    item_id: str
    item_code: str
    name_en: str
    name_ar: str
    uom: str
    qty: Decimal
    rate: Decimal = Decimal(0)
    amount: Decimal = Decimal(0)
    unit_cost: Decimal | None = None
    est_unit_cost: Decimal | None = None
    fx_rate: Decimal | None = None
    fx_amount: Decimal | None = None
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccDeliveryNote(Entity):
    """Delivery notes (no prices, no posting)."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.DELIVERY_NOTE

    id: str
    company_id: str
    number: str
    invoice_id: str
    customer_id: str
    doc_date: dt.date
    delivery_address: str | None = None
    notes: str | None = None
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccDeliveryNoteLine(Entity):
    """Delivery note lines."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.DELIVERY_NOTE_LINE

    id: str
    company_id: str
    delivery_note_id: str
    line_no: int
    item_id: str
    item_code: str
    name_en: str
    name_ar: str
    uom: str
    qty: Decimal
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccCreditNote(Entity):
    """Credit notes / sales returns."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.CREDIT_NOTE

    id: str
    company_id: str
    number: str
    customer_id: str
    invoice_id: str | None = None
    doc_date: dt.date
    restock: bool = False
    job_id: str | None = None
    reference: str | None = None
    notes: str | None = None
    total: Decimal = Decimal(0)
    allocated: Decimal = Decimal(0)
    status: str = ACCOUNTS.POSTED
    posted_at: dt.datetime | None = None
    cancelled_at: dt.datetime | None = None
    cancel_reason: str | None = None
    currency_code: str = ACC_FX.BASE
    exchange_rate: Decimal = Decimal(1)
    fx_total: Decimal | None = None
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccCreditNoteLine(Entity):
    """Credit note lines."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.CREDIT_NOTE_LINE

    id: str
    company_id: str
    credit_note_id: str
    line_no: int
    item_id: str
    item_code: str
    name_en: str
    name_ar: str
    uom: str
    qty: Decimal
    rate: Decimal = Decimal(0)
    amount: Decimal = Decimal(0)
    unit_cost: Decimal | None = None
    est_unit_cost: Decimal | None = None
    fx_rate: Decimal | None = None
    fx_amount: Decimal | None = None
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccReceipt(Entity):
    """Customer receipts."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.RECEIPT

    id: str
    company_id: str
    number: str
    customer_id: str
    doc_date: dt.date
    method: str
    account_id: str
    amount: Decimal
    reference: str | None = None
    notes: str | None = None
    status: str = ACCOUNTS.POSTED
    cancelled_at: dt.datetime | None = None
    cancel_reason: str | None = None
    currency_code: str = ACC_FX.BASE
    exchange_rate: Decimal = Decimal(1)
    fx_total: Decimal | None = None
    fx_gain: Decimal = Decimal(0)
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccVendorPayment(Entity):
    """Vendor payments."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.VENDOR_PAYMENT

    id: str
    company_id: str
    number: str
    vendor_id: str
    doc_date: dt.date
    method: str
    account_id: str
    amount: Decimal
    reference: str | None = None
    notes: str | None = None
    status: str = ACCOUNTS.POSTED
    cancelled_at: dt.datetime | None = None
    cancel_reason: str | None = None
    currency_code: str = ACC_FX.BASE
    exchange_rate: Decimal = Decimal(1)
    fx_total: Decimal | None = None
    fx_gain: Decimal = Decimal(0)
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccAllocation(Entity):
    """Money and credit matched to documents."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.ALLOCATION

    id: str
    company_id: str
    payment_type: str
    payment_id: str
    document_type: str
    document_id: str
    amount: Decimal
    narration: str | None = None
    fx_amount: Decimal | None = None
    fx_adjustment: Decimal = Decimal(0)
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccPurchaseBill(Entity):
    """Purchase bills."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.PURCHASE_BILL

    id: str
    company_id: str
    number: str | None = None
    vendor_id: str
    vendor_ref: str | None = None
    doc_date: dt.date
    due_date: dt.date
    job_id: str | None = None
    reference: str | None = None
    notes: str | None = None
    total: Decimal = Decimal(0)
    paid: Decimal = Decimal(0)
    status: str = ACCOUNTS.DRAFT
    is_opening: bool = False
    posted_at: dt.datetime | None = None
    cancelled_at: dt.datetime | None = None
    cancel_reason: str | None = None
    currency_code: str = ACC_FX.BASE
    exchange_rate: Decimal = Decimal(1)
    fx_total: Decimal | None = None
    fx_paid: Decimal = Decimal(0)
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccPurchaseBillLine(Entity):
    """Purchase bill item lines."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.PURCHASE_BILL_LINE

    id: str
    company_id: str
    purchase_bill_id: str
    line_no: int
    item_id: str
    item_code: str
    name_en: str
    name_ar: str
    uom: str
    qty: Decimal
    rate: Decimal = Decimal(0)
    amount: Decimal = Decimal(0)
    unit_cost: Decimal | None = None
    est_unit_cost: Decimal | None = None
    fx_rate: Decimal | None = None
    fx_amount: Decimal | None = None
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccPurchaseBillExpense(Entity):
    """Purchase bill expense lines (no item)."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.PURCHASE_BILL_EXPENSE

    id: str
    company_id: str
    purchase_bill_id: str
    line_no: int
    account_id: str
    account_code: str
    account_name: str
    description: str
    amount: Decimal
    fx_amount: Decimal | None = None
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccPurchaseReturn(Entity):
    """Purchase returns / vendor credits."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.PURCHASE_RETURN

    id: str
    company_id: str
    number: str
    vendor_id: str
    bill_id: str | None = None
    doc_date: dt.date
    job_id: str | None = None
    reference: str | None = None
    notes: str | None = None
    total: Decimal = Decimal(0)
    allocated: Decimal = Decimal(0)
    status: str = ACCOUNTS.POSTED
    posted_at: dt.datetime | None = None
    cancelled_at: dt.datetime | None = None
    cancel_reason: str | None = None
    currency_code: str = ACC_FX.BASE
    exchange_rate: Decimal = Decimal(1)
    fx_total: Decimal | None = None
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccPurchaseReturnLine(Entity):
    """Purchase return lines."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.PURCHASE_RETURN_LINE

    id: str
    company_id: str
    purchase_return_id: str
    line_no: int
    item_id: str
    item_code: str
    name_en: str
    name_ar: str
    uom: str
    qty: Decimal
    rate: Decimal = Decimal(0)
    amount: Decimal = Decimal(0)
    unit_cost: Decimal | None = None
    est_unit_cost: Decimal | None = None
    fx_rate: Decimal | None = None
    fx_amount: Decimal | None = None
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccPurchaseOrder(Entity):
    """Purchase orders sent to vendors (no ledger posting)."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.PURCHASE_ORDER

    id: str
    company_id: str
    number: str
    vendor_id: str
    doc_date: dt.date
    expected_date: dt.date
    job_id: str | None = None
    reference: str | None = None
    delivery_address: str | None = None
    notes: str | None = None
    total: Decimal = Decimal(0)
    status: str = ACCOUNTS.DRAFT
    purchase_bill_id: str | None = None
    currency_code: str = ACC_FX.BASE
    exchange_rate: Decimal = Decimal(1)
    fx_total: Decimal | None = None
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccPurchaseOrderLine(Entity):
    """Purchase order lines."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.PURCHASE_ORDER_LINE

    id: str
    company_id: str
    purchase_order_id: str
    line_no: int
    item_id: str
    item_code: str
    name_en: str
    name_ar: str
    uom: str
    qty: Decimal
    rate: Decimal = Decimal(0)
    amount: Decimal = Decimal(0)
    fx_rate: Decimal | None = None
    fx_amount: Decimal | None = None
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccVoucher(Entity):
    """Journal, contra and money in/out vouchers (lines are the journal entry lines)."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.VOUCHER

    id: str
    company_id: str
    number: str
    kind: str
    doc_date: dt.date
    narration: str
    reference: str | None = None
    total: Decimal = Decimal(0)
    account_id: str | None = None
    counter_account_id: str | None = None
    job_id: str | None = None
    status: str = ACCOUNTS.POSTED
    cancelled_at: dt.datetime | None = None
    cancel_reason: str | None = None
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccStockAdjustment(Entity):
    """Stock adjustments."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.STOCK_ADJUSTMENT

    id: str
    company_id: str
    number: str
    doc_date: dt.date
    reason: str
    notes: str | None = None
    total: Decimal = Decimal(0)
    status: str = ACCOUNTS.POSTED
    cancelled_at: dt.datetime | None = None
    cancel_reason: str | None = None
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccMaterialIssue(Entity):
    """Material issued from stock to a job."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.MATERIAL_ISSUE

    id: str
    company_id: str
    number: str
    doc_date: dt.date
    job_id: str
    issued_to: str | None = None
    notes: str | None = None
    cost_account_id: str | None = None
    total: Decimal = Decimal(0)
    status: str = ACCOUNTS.POSTED
    cancelled_at: dt.datetime | None = None
    cancel_reason: str | None = None
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccMaterialIssueLine(Entity):
    """Material issue lines."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.MATERIAL_ISSUE_LINE

    id: str
    company_id: str
    material_issue_id: str
    line_no: int
    item_id: str | None = None
    item_code: str | None = None
    name_en: str
    name_ar: str | None = None
    uom: str
    qty: Decimal
    unit_cost: Decimal
    value: Decimal
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccStockAdjustmentLine(Entity):
    """Stock adjustment lines."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.STOCK_ADJUSTMENT_LINE

    id: str
    company_id: str
    stock_adjustment_id: str
    line_no: int
    item_id: str
    item_code: str
    name_en: str
    name_ar: str
    uom: str
    qty: Decimal
    unit_cost: Decimal
    value: Decimal
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccRenumber(Entity):
    """A document number changed by a renumbering run."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.RENUMBER

    id: str
    company_id: str
    run_id: str
    doc_type: str
    source_id: str
    doc_date: dt.date
    old_number: str
    new_number: str
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccPayProfile(Entity):
    """What an employee is paid: basic, fixed allowances, PIFSS / indemnity cover and where the salary goes."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.PAY_PROFILE

    id: str
    company_id: str
    employee_id: str
    basic_salary: Decimal = Decimal(0)
    housing_allowance: Decimal = Decimal(0)
    transport_allowance: Decimal = Decimal(0)
    other_allowance: Decimal = Decimal(0)
    pifss_covered: bool = False
    pifss_salary: Decimal | None = None
    indemnity_eligible: bool = True
    service_start_date: dt.date | None = None
    civil_id: str | None = None
    payment_method: str = ACCOUNTS.METHOD_BANK
    bank_name: str | None = None
    iban: str | None = None


class AccPayrollSettings(Entity):
    """A company's payroll rules, one row per company."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.PAYROLL_SETTINGS

    id: str
    company_id: str
    absence_divisor: int
    ot_day_divisor: int
    hours_per_day: Decimal
    ot_rate: Decimal
    rest_day_rate: Decimal
    holiday_rate: Decimal
    deduct_late: bool
    pifss_employee_pct: Decimal
    pifss_employer_pct: Decimal
    pifss_ceiling: Decimal
    indemnity_on_allowances: bool


class AccPayrollRun(Entity):
    """A month of payroll for the company or one sub company."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.PAYROLL_RUN

    id: str
    company_id: str
    sub_company_id: str | None = None
    period_start: dt.date
    number: str | None = None
    status: str
    posting_date: dt.date
    paid_date: dt.date | None = None
    pay_account_id: str | None = None
    note: str | None = None
    employee_count: int = 0
    total_gross: Decimal = Decimal(0)
    total_deductions: Decimal = Decimal(0)
    total_net: Decimal = Decimal(0)
    total_pifss_employer: Decimal = Decimal(0)
    total_indemnity: Decimal = Decimal(0)
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccPayrollLine(Entity):
    """An employee on a payroll run: copied pay set-up, the month's attendance figures and the amounts."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.PAYROLL_LINE

    id: str
    company_id: str
    run_id: str
    employee_id: str
    basic_salary: Decimal = Decimal(0)
    housing_allowance: Decimal = Decimal(0)
    transport_allowance: Decimal = Decimal(0)
    other_allowance: Decimal = Decimal(0)
    pifss_covered: bool = False
    pifss_salary: Decimal | None = None
    indemnity_eligible: bool = True
    service_start_date: dt.date
    civil_id: str | None = None
    payment_method: str = ACCOUNTS.METHOD_BANK
    bank_name: str | None = None
    iban: str | None = None
    days_in_month: int
    unpaid_days: int = 0
    ot_minutes: int = 0
    rest_day_minutes: int = 0
    holiday_minutes: int = 0
    late_minutes: int = 0
    absence_deduction: Decimal = Decimal(0)
    late_deduction: Decimal = Decimal(0)
    overtime_pay: Decimal = Decimal(0)
    bonus: Decimal = Decimal(0)
    advance_recovery: Decimal = Decimal(0)
    other_deduction: Decimal = Decimal(0)
    gross_pay: Decimal = Decimal(0)
    pifss_employee: Decimal = Decimal(0)
    pifss_employer: Decimal = Decimal(0)
    net_pay: Decimal = Decimal(0)
    indemnity_opening: Decimal = Decimal(0)
    indemnity_balance: Decimal = Decimal(0)
    indemnity_accrual: Decimal = Decimal(0)
    note: str | None = None


class AccReminder(Entity):
    """A payment reminder given to a customer, with what was due at the time."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.REMINDER

    id: str
    company_id: str
    customer_id: str
    sent_on: dt.date
    channel: str
    amount_due: Decimal = Decimal(0)
    invoice_count: int = 0
    note: str | None = None
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccCurrency(Entity):
    """A foreign currency the company deals in (KWD, the book currency, is not listed)."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.CURRENCY

    id: str
    company_id: str
    code: str
    name: str
    decimals: int = ACC_FX.DEFAULT_DECIMALS
    status: str = STATE.ACTIVE


class AccExchangeRate(Entity):
    """KWD for one unit of a currency, from a date on."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.EXCHANGE_RATE

    id: str
    company_id: str
    currency_code: str
    rate_date: dt.date
    rate: Decimal
    created_by: str | None = None


class AccFxRevaluation(Entity):
    """A month-end revaluation of open foreign-currency invoices and bills."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.FX_REVALUATION

    id: str
    company_id: str
    period_end: dt.date
    number: str
    status: str
    total_difference: Decimal = Decimal(0)
    document_count: int = 0
    created_by: str | None = None
    creation_date: dt.datetime | None = None


class AccFxRevaluationLine(Entity):
    """An open foreign-currency document on a revaluation."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = ACC_TABLES.FX_REVALUATION_LINE

    id: str
    company_id: str
    revaluation_id: str
    doc_type: str
    doc_id: str
    doc_number: str
    customer_id: str | None = None
    vendor_id: str | None = None
    currency_code: str
    fx_balance: Decimal
    book_balance: Decimal
    closing_rate: Decimal
    revalued_balance: Decimal
    difference: Decimal
