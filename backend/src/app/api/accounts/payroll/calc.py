"""Payroll arithmetic: pure functions, no I/O (ACC_PAYROLL). KWD, three places, half up.

    month = summarise(days)                      # attendance -> unpaid days and overtime minutes
    pay = compute(fixed, month, rules, extras)   # -> gross, PIFSS, net
    owed = indemnity_owed(remuneration, start, on_date)

Kuwait Labour Law 6/2010 is the default: overtime at 125% (art. 66), weekly-off work at 150% and holiday work at 200%
(art. 67-68), indemnity of 15 days a year for the first five years and a month a year after, a day being a month / 26,
capped at 18 months (art. 51). Every rate is a company setting; the indemnity scale is in ACC_PAYROLL.
"""

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

from src.core.artifacts.constants.default import ACC_PAYROLL, ATT, LEAVES
from src.core.lib.money import ZERO, round3

HOUR = Decimal(ACC_PAYROLL.MINUTES_PER_HOUR)
HUNDRED = Decimal(ACC_PAYROLL.PERCENT)


@dataclass(frozen=True)
class Day:
    """One attendance day, as payroll needs it."""

    status: str
    leave_type: str | None = None
    working_minutes: int = 0
    overtime_minutes: int = 0
    late_minutes: int = 0
    early_out_minutes: int = 0
    weekly_off: bool = False
    holiday: bool = False


@dataclass(frozen=True)
class Month:
    """A month of attendance, summed for pay."""

    unpaid_days: int = 0
    ot_minutes: int = 0
    rest_day_minutes: int = 0
    holiday_minutes: int = 0
    late_minutes: int = 0


@dataclass(frozen=True)
class Rules:
    """The company's payroll settings."""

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


@dataclass(frozen=True)
class Fixed:
    """The monthly pay set-up of one employee."""

    basic: Decimal
    allowances: Decimal
    pifss_covered: bool = False
    pifss_salary: Decimal | None = None


@dataclass(frozen=True)
class Extras:
    """Amounts typed on the run."""

    bonus: Decimal = ZERO
    advance_recovery: Decimal = ZERO
    other_deduction: Decimal = ZERO


@dataclass(frozen=True)
class Pay:
    absence_deduction: Decimal
    late_deduction: Decimal
    overtime_pay: Decimal
    gross_pay: Decimal
    pifss_employee: Decimal
    pifss_employer: Decimal
    net_pay: Decimal


def summarise(days: list[Day], days_before_start: int = 0) -> Month:
    """Unpaid days are absences, unpaid leave and days of the month before the start of service. Work on a weekly
    off or holiday is paid in full at that day's rate, so its overtime is not counted again."""
    unpaid = days_before_start
    ot = rest = holiday = late = 0
    for day in days:
        if day.status == ATT.ABSENT or (day.status == ATT.ON_LEAVE and day.leave_type == LEAVES.UNPAID):
            unpaid += 1
            continue
        if day.status not in ATT.ATTENDED and day.status != ATT.INCOMPLETE:
            continue
        if day.holiday:
            holiday += day.working_minutes
        elif day.weekly_off:
            rest += day.working_minutes
        else:
            ot += day.overtime_minutes
            late += day.late_minutes + day.early_out_minutes
    return Month(unpaid_days=unpaid, ot_minutes=ot, rest_day_minutes=rest, holiday_minutes=holiday, late_minutes=late)


def compute(fixed: Fixed, month: Month, rules: Rules, extras: Extras) -> Pay:
    """Gross = basic + allowances + overtime + bonus - absence and late deductions; net = gross - employee PIFSS -
    advance recovery - other deductions. Overtime is on basic only; absence on basic + allowances."""
    monthly = fixed.basic + fixed.allowances
    day_rate = monthly / rules.absence_divisor
    absence = min(monthly, round3(day_rate * month.unpaid_days))
    late = ZERO
    if rules.deduct_late:
        late = min(monthly - absence, round3(day_rate / rules.hours_per_day * month.late_minutes / HOUR))
    hourly = fixed.basic / rules.ot_day_divisor / rules.hours_per_day
    overtime = round3(
        hourly
        * (
            month.ot_minutes * rules.ot_rate
            + month.rest_day_minutes * rules.rest_day_rate
            + month.holiday_minutes * rules.holiday_rate
        )
        / HOUR
    )
    gross = round3(monthly + overtime + extras.bonus - absence - late)
    pifss_employee = pifss_employer = ZERO
    if fixed.pifss_covered:
        base = min(fixed.pifss_salary if fixed.pifss_salary is not None else monthly, rules.pifss_ceiling)
        pifss_employee = round3(base * rules.pifss_employee_pct / HUNDRED)
        pifss_employer = round3(base * rules.pifss_employer_pct / HUNDRED)
    net = round3(gross - pifss_employee - extras.advance_recovery - extras.other_deduction)
    return Pay(
        absence_deduction=round3(absence), late_deduction=round3(late), overtime_pay=overtime, gross_pay=gross,
        pifss_employee=pifss_employee, pifss_employer=pifss_employer, net_pay=net,
    )  # fmt: skip


def indemnity_owed(remuneration: Decimal, start: dt.date, on_date: dt.date) -> Decimal:
    """End-of-service indemnity owed if service ended on `on_date` (art. 51, monthly paid, full rate): 15 days' pay a
    year for the first five years, 30 after, pro rata, at most 18 months' pay. Resignation reductions (art. 53) are
    applied at settlement, not in the provision."""
    if on_date < start or remuneration <= 0:
        return ZERO
    years = Decimal((on_date - start).days + 1) / ACC_PAYROLL.DAYS_PER_YEAR
    first = min(years, Decimal(ACC_PAYROLL.INDEMNITY_FIRST_YEARS))
    later = max(years - first, ZERO)
    days = first * ACC_PAYROLL.INDEMNITY_DAYS_FIRST + later * ACC_PAYROLL.INDEMNITY_DAYS_AFTER
    owed = remuneration / ACC_PAYROLL.INDEMNITY_DAY_DIVISOR * days
    return round3(min(owed, remuneration * ACC_PAYROLL.INDEMNITY_CAP_MONTHS))
