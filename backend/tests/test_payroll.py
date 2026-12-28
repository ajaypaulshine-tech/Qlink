"""Payroll: pay from attendance (absence, overtime, weekly-off and holiday work), PIFSS with its ceiling, the
art. 51 indemnity scale, a joiner's first month, and a posting that always balances."""

import datetime as dt
from decimal import Decimal
from types import SimpleNamespace

from src.app.api.accounts.payroll import calc, service
from src.core.artifacts.constants.default import ACCOUNTS
from src.db.models.accounts import AccPayrollLine, AccPayrollRun

D = Decimal
RULES = calc.Rules(
    absence_divisor=30, ot_day_divisor=26, hours_per_day=D(8), ot_rate=D("1.25"), rest_day_rate=D("1.5"),
    holiday_rate=D(2), deduct_late=False, pifss_employee_pct=D("10.5"), pifss_employer_pct=D("11.5"),
    pifss_ceiling=D(2750), indemnity_on_allowances=True,
)  # fmt: skip


def test_attendance_month_counts_unpaid_days_and_overtime_by_kind_of_day():
    days = [
        calc.Day(status="ABSENT"),
        calc.Day(status="ON_LEAVE", leave_type="UNPAID"),
        calc.Day(status="ON_LEAVE", leave_type="SICK"),  # paid leave
        calc.Day(status="PRESENT", working_minutes=540, overtime_minutes=30, late_minutes=10, early_out_minutes=5),
        calc.Day(status="PRESENT", working_minutes=480, overtime_minutes=60, weekly_off=True),  # all at rest rate
        calc.Day(status="LATE", working_minutes=300, weekly_off=True, holiday=True),  # holiday rate wins
        calc.Day(status="WEEKLY_OFF", weekly_off=True),
        calc.Day(status="HOLIDAY", holiday=True),
    ]
    month = calc.summarise(days, days_before_start=3)
    assert month == calc.Month(unpaid_days=5, ot_minutes=30, rest_day_minutes=480, holiday_minutes=300, late_minutes=15)


def test_pay_deducts_absence_on_full_pay_and_pays_overtime_on_basic():
    fixed = calc.Fixed(basic=D(520), allowances=D(80))
    month = calc.Month(unpaid_days=2, ot_minutes=120, rest_day_minutes=480)
    pay = calc.compute(fixed, month, RULES, calc.Extras(advance_recovery=D(50), other_deduction=D(10)))
    assert pay.absence_deduction == D("40.000")  # 600 / 30 x 2
    assert pay.overtime_pay == D("36.250")  # 520 / 26 / 8 = 2.5 an hour; 2h x 1.25 + 8h x 1.5 = 14.5 hours
    assert pay.gross_pay == D("596.250")
    assert pay.net_pay == D("536.250")
    assert pay.pifss_employee == pay.pifss_employer == D(0)


def test_absence_never_takes_more_than_the_month_and_late_is_deducted_only_when_set():
    fixed = calc.Fixed(basic=D(300), allowances=D(0))
    assert calc.compute(fixed, calc.Month(unpaid_days=31), RULES, calc.Extras()).gross_pay == D("0.000")
    month = calc.Month(late_minutes=120)
    assert calc.compute(fixed, month, RULES, calc.Extras()).late_deduction == D(0)
    strict = calc.Rules(**{**RULES.__dict__, "deduct_late": True})
    assert calc.compute(fixed, month, strict, calc.Extras()).late_deduction == D("2.500")  # 10 a day / 8 x 2 hours


def test_pifss_is_charged_up_to_the_ceiling_or_on_the_registered_salary():
    fixed = calc.Fixed(basic=D(1500), allowances=D(1500), pifss_covered=True)
    pay = calc.compute(fixed, calc.Month(), RULES, calc.Extras())
    assert (pay.pifss_employee, pay.pifss_employer) == (D("288.750"), D("316.250"))  # on 2750, not 3000
    assert pay.net_pay == D("2711.250")
    registered = calc.Fixed(basic=D(1500), allowances=D(1500), pifss_covered=True, pifss_salary=D(1000))
    pay = calc.compute(registered, calc.Month(), RULES, calc.Extras())
    assert (pay.pifss_employee, pay.pifss_employer) == (D("105.000"), D("115.000"))


def test_indemnity_is_15_days_a_year_then_a_month_capped_at_18_months():
    assert calc.indemnity_owed(D(600), dt.date(2024, 1, 1), dt.date(2024, 12, 30)) == D("346.154")  # 600 / 26 x 15
    assert calc.indemnity_owed(D(520), dt.date(2015, 1, 1), dt.date(2024, 12, 31)) > D(520) * 6  # 75 + 150 days
    assert calc.indemnity_owed(D(600), dt.date(1990, 1, 1), dt.date(2026, 12, 31)) == D("10800.000")
    assert calc.indemnity_owed(D(600), dt.date(2026, 12, 1), dt.date(2026, 11, 30)) == D(0)


def _run() -> AccPayrollRun:
    return AccPayrollRun(
        id="pay-1", company_id="co-1", period_start=dt.date(2026, 11, 1), status="DRAFT",
        posting_date=dt.date(2026, 11, 30),
    )  # fmt: skip


def test_a_joiner_is_unpaid_before_their_start_and_their_indemnity_starts_at_zero():
    employee = SimpleNamespace(id="emp-1", joining_date=dt.date(2026, 11, 11))
    profile = SimpleNamespace(
        basic_salary=D(500), housing_allowance=D(100), transport_allowance=D(0), other_allowance=D(0),
        pifss_covered=False, pifss_salary=None, indemnity_eligible=True, service_start_date=None, civil_id=None,
        payment_method=ACCOUNTS.METHOD_BANK, bank_name=None, iban=None,
    )  # fmt: skip
    line = service._new_line(_run(), employee, profile, [], RULES, None, None)
    assert (line.days_in_month, line.unpaid_days) == (30, 10)
    assert line.absence_deduction == D("200.000")  # 600 / 30 x 10
    assert line.net_pay == D("400.000")
    assert line.indemnity_opening == D(0)
    assert line.indemnity_accrual == calc.indemnity_owed(D(600), dt.date(2026, 11, 11), dt.date(2026, 11, 30))


def test_a_typed_bonus_survives_recalculation_and_a_booked_balance_is_the_opening():
    employee = SimpleNamespace(id="emp-1", joining_date=dt.date(2020, 1, 1))
    profile = SimpleNamespace(
        basic_salary=D(600), housing_allowance=D(0), transport_allowance=D(0), other_allowance=D(0),
        pifss_covered=False, pifss_salary=None, indemnity_eligible=True, service_start_date=None, civil_id=None,
        payment_method=ACCOUNTS.METHOD_BANK, bank_name=None, iban=None,
    )  # fmt: skip
    kept = SimpleNamespace(bonus=D(25), advance_recovery=D(0), other_deduction=D(0), note="Eid bonus")
    line = service._new_line(_run(), employee, profile, [], RULES, D(1500), kept)
    assert (line.bonus, line.gross_pay, line.note) == (D(25), D("625.000"), "Eid bonus")
    assert line.indemnity_opening == D(1500)
    assert line.indemnity_accrual == line.indemnity_balance - D(1500)


def _line(**amounts: Decimal) -> AccPayrollLine:
    base = dict(
        id="pyl", company_id="co-1", run_id="pay-1", employee_id="emp-1", service_start_date=dt.date(2020, 1, 1),
        days_in_month=30,
    )  # fmt: skip
    return AccPayrollLine(**{**base, **amounts})


def test_the_posting_balances_with_deductions_pifss_advances_and_a_negative_indemnity_accrual():
    accounts = {key: key.lower() for key in service.ACC_PAYROLL.SYSTEM_KEYS}
    lines = [
        _line(
            gross_pay=D("596.250"), other_deduction=D(10), advance_recovery=D(50), net_pay=D("536.250"),
            indemnity_accrual=D(50),
        ),
        _line(
            employee_id="emp-2", gross_pay=D(3000), pifss_employee=D("288.750"), pifss_employer=D("316.250"),
            net_pay=D("2711.250"), indemnity_accrual=D(-20),
        ),
    ]  # fmt: skip
    entry = service.entry_lines(_run(), lines, accounts)
    assert sum(x.debit for x in entry) == sum(x.credit for x in entry) == D("3952.500")
    payable = [x for x in entry if x.account_id == "salaries_payable"]
    assert payable[0].credit == D("3247.500")
    provision = [x for x in entry if x.account_id == "indemnity_provision"]
    assert provision[0].credit == D("30.000")
    assert all(x.debit >= 0 and x.credit >= 0 for x in entry)


def test_payroll_is_a_paid_add_on_off_until_switched_on():
    from src.app.api.common import modules

    on = dict(accounts=dict(enabled=True, features={}))
    assert modules.is_on(on, "accounts.sales") is True
    assert modules.is_on(on, "accounts.payroll") is False
    on["accounts"]["features"]["accounts.payroll"] = True
    assert modules.is_on(on, "accounts.payroll") is True
