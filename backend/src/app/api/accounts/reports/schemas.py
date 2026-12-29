"""Responses of the Accounts reports and dashboard (ACCOUNTS_API 10) and the SQL row shapes behind them.
Money and quantities are `Decimal`: JSON strings with three places. Mirrors `reports.service.ts`."""

import datetime as dt
from decimal import Decimal

from pydantic import Field

from src.app.api.accounts.setup.schemas import AccountOut
from src.core.artifacts.constants.default import ACC_REPORTS
from src.db.models._base import ApiModel

# ── Responses ────────────────────────────────────────────────────────────────


class ReportRowOut(ApiModel):
    account: AccountOut
    group: str | None = None
    amount: Decimal


class ReportSectionOut(ApiModel):
    key: str
    label: str
    rows: list[ReportRowOut]
    total: Decimal


class ProfitAndLossOut(ApiModel):
    date_from: dt.date = Field(alias=ACC_REPORTS.KEY_FROM)
    date_to: dt.date = Field(alias=ACC_REPORTS.KEY_TO)
    revenue: ReportSectionOut
    cost_of_sales: ReportSectionOut
    gross_profit: Decimal
    other_income: ReportSectionOut
    expenses: ReportSectionOut
    net_profit: Decimal


class BalanceSheetOut(ApiModel):
    as_of: dt.date
    assets: ReportSectionOut
    liabilities: ReportSectionOut
    equity: ReportSectionOut
    profit_to_date: Decimal
    total_liabilities_and_equity: Decimal


class AgeingRowOut(ApiModel):
    party_id: str
    code: str
    name: str
    phone: str | None = None
    current: Decimal
    buckets: list[Decimal]
    unapplied: Decimal
    total: Decimal
    last_payment_date: dt.date | None = None


class AgeingTotalsOut(ApiModel):
    current: Decimal
    buckets: list[Decimal]
    unapplied: Decimal
    total: Decimal


class AgeingOut(ApiModel):
    side: str
    as_of: dt.date
    bucket_labels: list[str]
    rows: list[AgeingRowOut]
    totals: AgeingTotalsOut


class AnalysisRowOut(ApiModel):
    key: str
    label: str
    sub: str | None = None
    qty: Decimal | None = None
    amount: Decimal
    cost: Decimal | None = None
    margin: Decimal | None = None
    count: int


class StockRowOut(ApiModel):
    item_id: str
    code: str
    name_en: str
    name_ar: str
    uom: str
    opening: Decimal
    received: Decimal
    issued: Decimal
    closing: Decimal
    avg_cost: Decimal
    value: Decimal


class JobCostingRowOut(ApiModel):
    job_id: str
    code: str
    name: str
    customer_name: str
    status: str
    quoted: Decimal
    revenue: Decimal
    materials: Decimal
    issued: Decimal
    other_costs: Decimal
    profit: Decimal


class ExpenseTagLineOut(ApiModel):
    """One expense line tagged to an employee and / or a vehicle. `amount` is debit minus credit, so a refund
    credited back to the expense is negative."""

    date: dt.date
    number: str
    doc_type: str
    source_id: str
    account_id: str
    account_code: str
    account_name: str
    employee_id: str | None = None
    employee_code: str | None = None
    employee_name: str | None = None
    vehicle_id: str | None = None
    vehicle_code: str | None = None
    vehicle_name: str | None = None
    detail: str | None = None
    amount: Decimal


class JobLineOut(ApiModel):
    """One revenue or cost line of a job. `category`: REVENUE | MATERIALS (cost of goods invoiced) |
    ISSUED (accessories issued from the store) | OTHER (bills, expenses, journals)."""

    date: dt.date
    number: str
    doc_type: str
    source_id: str
    account_code: str
    account_name: str
    memo: str | None = None
    category: str
    amount: Decimal
    #: Materials sold, item by item (category MATERIALS from an invoice or credit note).
    item_code: str | None = None
    item_name: str | None = None
    uom: str | None = None
    qty: Decimal | None = None
    unit_cost: Decimal | None = None
    #: Where the goods came from: BILL (the latest purchase bill for the item on or before the sale) or OPENING
    #: (no bill: opening / imported stock, at the average unit cost).
    stock_source: str | None = None
    bill_id: str | None = None
    bill_number: str | None = None
    bill_date: dt.date | None = None
    bill_rate: Decimal | None = None
    vendor_name: str | None = None


class JobMaterialRow(ApiModel):
    """A row of SQL_JOB_MATERIALS."""

    date: dt.date
    number: str
    doc_type: str
    source_id: str
    line_no: int
    item_id: str
    item_code: str
    item_name: str
    uom: str
    qty: Decimal
    unit_cost: Decimal
    amount: Decimal


class JobDetailOut(ApiModel):
    job: JobCostingRowOut
    lines: list[JobLineOut]


class OpenDocumentOut(ApiModel):
    id: str
    number: str
    date: dt.date
    due_date: dt.date
    total: Decimal
    paid: Decimal
    balance: Decimal
    days_overdue: int
    party: str


class DebtorOut(ApiModel):
    id: str
    name: str
    balance: Decimal


class TrendOut(ApiModel):
    month: str
    sales: float
    purchases: float
    profit: float


class DashboardOut(ApiModel):
    cash_and_bank: Decimal
    receivables: Decimal
    receivables_overdue: Decimal
    payables: Decimal
    payables_due_soon: Decimal
    stock_value: Decimal
    month_sales: Decimal
    month_purchases: Decimal
    month_gross_profit: Decimal
    month_net_profit: Decimal
    trend: list[TrendOut]
    overdue_invoices: list[OpenDocumentOut]
    bills_due_soon: list[OpenDocumentOut]
    top_debtors: list[DebtorOut]


# ── SQL rows ─────────────────────────────────────────────────────────────────


class OpenDocRow(ApiModel):
    id: str
    party_id: str
    party_name: str
    number: str
    doc_date: dt.date
    due_date: dt.date
    total: Decimal
    paid: Decimal


class PartyBalanceRow(ApiModel):
    party_id: str
    balance: Decimal


class LastPaymentRow(ApiModel):
    party_id: str
    last_date: dt.date


class AnalysisSqlRow(ApiModel):
    ref_key: str
    label: str
    sub: str | None = None
    doc_count: int
    qty: Decimal | None = None
    amount: Decimal
    cost: Decimal | None = None


class StockSqlRow(ApiModel):
    id: str
    code: str
    name_en: str
    name_ar: str
    uom: str
    avg_cost: Decimal
    opening: Decimal
    received: Decimal
    issued: Decimal


class JobSqlRow(ApiModel):
    id: str
    code: str
    name: str
    status: str
    customer_name: str | None = None
    quoted: Decimal
    revenue: Decimal
    materials: Decimal
    issued: Decimal
    other_costs: Decimal


class DebtorRow(ApiModel):
    id: str
    name: str
    balance: Decimal


class ItemActivityRowOut(ApiModel):
    """One bill, purchase return, invoice or credit note line of the item. Returns have negative qty and amount."""

    date: dt.date
    doc_type: str
    document_id: str
    number: str
    party_id: str
    party_code: str
    party_name: str
    qty: Decimal
    rate: Decimal
    amount: Decimal
    #: Sales only, and only for users who may see margins.
    cost: Decimal | None = None


class ItemActivityOut(ApiModel):
    """Who supplied an item and who bought it in a period, side by side (report drill-down)."""

    item_id: str
    code: str
    name_en: str
    name_ar: str
    uom: str
    date_from: dt.date = Field(alias=ACC_REPORTS.KEY_FROM)
    date_to: dt.date = Field(alias=ACC_REPORTS.KEY_TO)
    purchases: list[ItemActivityRowOut]
    sales: list[ItemActivityRowOut]
    purchased_qty: Decimal
    purchased_amount: Decimal
    #: Purchased amount / purchased qty; None when nothing was bought.
    avg_cost: Decimal | None = None
    sold_qty: Decimal
    sold_amount: Decimal
    avg_price: Decimal | None = None
    #: Cost of what was sold and the margin on it; None without the margin permission.
    cost: Decimal | None = None
    margin: Decimal | None = None
