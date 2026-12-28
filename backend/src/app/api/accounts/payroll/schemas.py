"""Bodies and responses of Payroll. Money is `Decimal`: JSON strings with three places."""

import datetime as dt
from decimal import Decimal
from typing import Self

from pydantic import Field

from src.core.artifacts.constants.default import ACC_PAYROLL, ACC_SALES, ACCOUNTS, PayMethodName
from src.db.models._base import ApiModel
from src.db.models.accounts import AccPayrollLine, AccPayrollRun, AccPayrollSettings

_AMOUNT = dict(max_digits=ACC_SALES.MAX_DIGITS, decimal_places=ACC_SALES.PLACES)
_RATE = dict(gt=0, le=ACC_PAYROLL.RATE_MAX)


class SettingsIn(ApiModel):
    absence_divisor: int = Field(ge=1, le=ACC_PAYROLL.DIVISOR_MAX)
    ot_day_divisor: int = Field(ge=1, le=ACC_PAYROLL.DIVISOR_MAX)
    hours_per_day: Decimal = Field(gt=0, le=ACC_PAYROLL.HOURS_MAX)
    ot_rate: Decimal = Field(**_RATE)
    rest_day_rate: Decimal = Field(**_RATE)
    holiday_rate: Decimal = Field(**_RATE)
    deduct_late: bool = False
    pifss_employee_pct: Decimal = Field(ge=0, le=ACC_PAYROLL.PERCENT)
    pifss_employer_pct: Decimal = Field(ge=0, le=ACC_PAYROLL.PERCENT)
    pifss_ceiling: Decimal = Field(ge=0, **_AMOUNT)
    indemnity_on_allowances: bool = True


class SettingsOut(SettingsIn):
    @classmethod
    def of(cls, row: AccPayrollSettings) -> Self:
        return cls.model_validate(row.model_dump())


class ProfileIn(ApiModel):
    basic_salary: Decimal = Field(ge=0, **_AMOUNT)
    housing_allowance: Decimal = Field(default=Decimal(0), ge=0, **_AMOUNT)
    transport_allowance: Decimal = Field(default=Decimal(0), ge=0, **_AMOUNT)
    other_allowance: Decimal = Field(default=Decimal(0), ge=0, **_AMOUNT)
    pifss_covered: bool = False
    pifss_salary: Decimal | None = Field(default=None, ge=0, **_AMOUNT)
    indemnity_eligible: bool = True
    service_start_date: dt.date | None = None
    civil_id: str | None = Field(default=None, max_length=ACC_PAYROLL.CIVIL_ID_MAX)
    payment_method: PayMethodName = ACCOUNTS.METHOD_BANK
    bank_name: str | None = Field(default=None, max_length=ACC_PAYROLL.BANK_NAME_MAX)
    iban: str | None = Field(default=None, max_length=ACC_PAYROLL.IBAN_MAX)


class ProfileOut(ProfileIn):
    """An active employee with their pay set-up; `configured` is false when none is saved yet."""

    employee_id: str
    employee_code: str
    employee_name: str
    department: str
    designation: str | None = None
    sub_company_id: str
    sub_company_name: str
    joining_date: dt.date
    configured: bool


class RunIn(ApiModel):
    year: int = Field(ge=ACC_PAYROLL.YEAR_MIN, le=ACC_PAYROLL.YEAR_MAX)
    month: int = Field(ge=1, le=ACC_PAYROLL.MONTH_MAX)
    sub_company_id: str | None = None
    note: str | None = Field(default=None, max_length=ACC_PAYROLL.RUN_NOTE_MAX)


class LineIn(ApiModel):
    bonus: Decimal = Field(default=Decimal(0), ge=0, **_AMOUNT)
    advance_recovery: Decimal = Field(default=Decimal(0), ge=0, **_AMOUNT)
    other_deduction: Decimal = Field(default=Decimal(0), ge=0, **_AMOUNT)
    note: str | None = Field(default=None, max_length=ACC_PAYROLL.NOTE_MAX)


class PostIn(ApiModel):
    posting_date: dt.date | None = None


class PayIn(ApiModel):
    account_id: str
    date: dt.date


class CancelIn(ApiModel):
    reason: str = Field(min_length=ACCOUNTS.CANCEL_REASON_MIN, max_length=ACC_PAYROLL.NOTE_MAX)


class RunOut(ApiModel):
    id: str
    sub_company_id: str | None = None
    sub_company_name: str | None = None
    period_start: dt.date
    number: str | None = None
    status: str
    posting_date: dt.date
    paid_date: dt.date | None = None
    pay_account_id: str | None = None
    note: str | None = None
    employee_count: int
    total_gross: Decimal
    total_deductions: Decimal
    total_net: Decimal
    total_pifss_employer: Decimal
    total_indemnity: Decimal
    created_at: dt.datetime | None = None

    @classmethod
    def of(cls, row: AccPayrollRun, sub_company_name: str | None) -> Self:
        return cls.model_validate(
            dict(row.model_dump(), sub_company_name=sub_company_name, created_at=row.creation_date)
        )


class LineOut(ApiModel):
    id: str
    employee_id: str
    employee_code: str
    employee_name: str
    department: str
    designation: str | None = None
    basic_salary: Decimal
    housing_allowance: Decimal
    transport_allowance: Decimal
    other_allowance: Decimal
    pifss_covered: bool
    indemnity_eligible: bool
    service_start_date: dt.date
    civil_id: str | None = None
    payment_method: str
    bank_name: str | None = None
    iban: str | None = None
    days_in_month: int
    unpaid_days: int
    ot_minutes: int
    rest_day_minutes: int
    holiday_minutes: int
    late_minutes: int
    absence_deduction: Decimal
    late_deduction: Decimal
    overtime_pay: Decimal
    bonus: Decimal
    advance_recovery: Decimal
    other_deduction: Decimal
    gross_pay: Decimal
    pifss_employee: Decimal
    pifss_employer: Decimal
    net_pay: Decimal
    indemnity_opening: Decimal
    indemnity_balance: Decimal
    indemnity_accrual: Decimal
    note: str | None = None


class RunDetail(ApiModel):
    run: RunOut
    lines: list[LineOut]
    warnings: list[str] = []

    @staticmethod
    def line(row: AccPayrollLine, employee: dict[str, str | None]) -> LineOut:
        return LineOut.model_validate(dict(row.model_dump(), **employee))
