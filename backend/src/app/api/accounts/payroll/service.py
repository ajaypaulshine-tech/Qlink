"""Payroll: employees' pay set-up, monthly runs worked out from attendance, and their postings.

A run is DRAFT while it is reviewed: it can be recalculated (attendance changed) and each line takes a bonus, an
advance recovery, other deductions and a note. Posting books, in one entry,

    Dr Salaries & Wages (per employee)        Cr Salaries Payable (net)
    Dr Social Security (employer PIFSS)       Cr PIFSS Payable (employee + employer)
                                              Cr Employee Advances (recoveries)
    Dr End of Service Indemnity (per employee) Cr End of Service Indemnity Provision (the month's accrual)

and paying books Dr Salaries Payable / Cr the bank or cash account. Cancelling reverses both.
"""

import datetime as dt
from decimal import Decimal

from src.app.api.accounts import engine
from src.app.api.accounts.access import Books
from src.app.api.accounts.payroll import calc
from src.app.api.accounts.payroll import schemas as s
from src.app.api.attendance import service as attendance
from src.app.api.common import activity
from src.core.artifacts.constants.default import (
    ACC_PAYROLL,
    ACCOUNTS,
    ACTION,
    COL,
    IDS,
    MODULE_NAME,
    STATE,
    TEXT,
    WEEKDAY,
)
from src.core.exceptions import BadRequestError, ConflictError, NotFoundError
from src.core.lib import db, query
from src.core.lib.money import ZERO, round3, total
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models.accounts import AccAccount, AccPayProfile, AccPayrollLine, AccPayrollRun, AccPayrollSettings
from src.db.models.attendance import Employee
from src.db.models.company import SubCompany


async def _log(books: Books, action: str, target: str, tx: query.Runner, details: str | None = None) -> None:
    await activity.record(
        books.caller, action=action, module=MODULE_NAME.ACCOUNTS, target=target, details=details,
        company_id=books.company_id, tx=tx,
    )  # fmt: skip


def _company(books: Books, *conds: query.Cond | None) -> list[query.Cond | None]:
    return [query.eq(COL.COMPANY_ID, books.company_id), *conds]


def _names(names: list[str]) -> str:
    """The first few names, then "+N more". Pure, no I/O."""
    shown = TEXT.COMMA_SPACE.join(names[: ACC_PAYROLL.NAMES_SHOWN])
    more = len(names) - ACC_PAYROLL.NAMES_SHOWN
    return shown + (ACC_PAYROLL.NAMES_MORE.format(more=more) if more > 0 else TEXT.EMPTY)


def _period_end(start: dt.date) -> dt.date:
    return attendance.month_range(start.month, start.year)[1]


# ── Settings ─────────────────────────────────────────────────────────────────


async def _settings(books: Books, tx: query.Runner = None) -> AccPayrollSettings:
    """The company's payroll settings, created with the defaults on first use."""
    m = Meter(ACC_PAYROLL.METER_SETTINGS_GET)
    try:
        row = await query.fetch_one(AccPayrollSettings, _company(books), tx=tx)
        if row is not None:
            return row
        await query.insert(
            AccPayrollSettings,
            dict(
                id=new_id(IDS.ACC_PAYROLL_SETTINGS_PREFIX), company_id=books.company_id,
                absence_divisor=ACC_PAYROLL.DEFAULT_ABSENCE_DIVISOR, ot_day_divisor=ACC_PAYROLL.DEFAULT_OT_DAY_DIVISOR,
                hours_per_day=Decimal(ACC_PAYROLL.DEFAULT_HOURS_PER_DAY), ot_rate=Decimal(ACC_PAYROLL.DEFAULT_OT_RATE),
                rest_day_rate=Decimal(ACC_PAYROLL.DEFAULT_REST_DAY_RATE),
                holiday_rate=Decimal(ACC_PAYROLL.DEFAULT_HOLIDAY_RATE), deduct_late=False,
                pifss_employee_pct=Decimal(ACC_PAYROLL.DEFAULT_PIFSS_EMPLOYEE_PCT),
                pifss_employer_pct=Decimal(ACC_PAYROLL.DEFAULT_PIFSS_EMPLOYER_PCT),
                pifss_ceiling=Decimal(ACC_PAYROLL.DEFAULT_PIFSS_CEILING), indemnity_on_allowances=True,
            ),
            actor=books.actor,
            tx=tx,
        )  # fmt: skip
        return await query.fetch_one(AccPayrollSettings, _company(books), tx=tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def _rules(row: AccPayrollSettings) -> calc.Rules:
    return calc.Rules(
        absence_divisor=row.absence_divisor, ot_day_divisor=row.ot_day_divisor, hours_per_day=row.hours_per_day,
        ot_rate=row.ot_rate, rest_day_rate=row.rest_day_rate, holiday_rate=row.holiday_rate,
        deduct_late=row.deduct_late, pifss_employee_pct=row.pifss_employee_pct,
        pifss_employer_pct=row.pifss_employer_pct, pifss_ceiling=row.pifss_ceiling,
        indemnity_on_allowances=row.indemnity_on_allowances,
    )  # fmt: skip


async def get_settings(books: Books) -> s.SettingsOut:
    m = Meter(ACC_PAYROLL.METER_SETTINGS_GET)
    try:
        return s.SettingsOut.of(await _settings(books))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def save_settings(books: Books, body: s.SettingsIn) -> s.SettingsOut:
    """New settings apply to drafts when they are recalculated; posted runs keep their figures."""
    m = Meter(ACC_PAYROLL.METER_SETTINGS_SAVE)
    try:
        async with db.transaction() as tx:
            row = await _settings(books, tx)
            await query.update(
                AccPayrollSettings, body.model_dump(), [query.eq(COL.ID, row.id)], actor=books.actor, tx=tx
            )
            await _log(books, ACTION.UPDATED, ACC_PAYROLL.TARGET_SETTINGS, tx)
            return s.SettingsOut.of(await _settings(books, tx))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Employees' pay set-up ───────────────────────────────────────────────────


async def _employees(books: Books, sub_company_id: str | None = None, tx: query.Runner = None) -> list[Employee]:
    m = Meter(ACC_PAYROLL.METER_EMPLOYEES)
    try:
        return await query.fetch_all(
            Employee,
            _company(books, query.eq(COL.STATUS, STATE.ACTIVE), query.eq_if(COL.SUB_COMPANY_ID, sub_company_id)),
            order_by=[(COL.EMPLOYEE_CODE, False)],
            tx=tx,
        )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def _profile_out(employee: Employee, row: AccPayProfile | None) -> s.ProfileOut:
    values = row.model_dump() if row else dict(basic_salary=ZERO)
    return s.ProfileOut.model_validate(
        dict(
            values, employee_id=employee.id, employee_code=employee.employee_code, employee_name=employee.full_name,
            department=employee.department, designation=employee.designation,
            sub_company_id=employee.sub_company_id, sub_company_name=employee.sub_company_name,
            joining_date=employee.joining_date, configured=row is not None,
        )
    )  # fmt: skip


async def list_profiles(books: Books) -> list[s.ProfileOut]:
    """Every active employee with their pay set-up (blank when none is saved yet)."""
    m = Meter(ACC_PAYROLL.METER_PROFILES)
    try:
        employees = await _employees(books)
        rows = {r.employee_id: r for r in await query.fetch_all(AccPayProfile, _company(books))}
        return [_profile_out(e, rows.get(e.id)) for e in employees]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def save_profile(books: Books, employee_id: str, body: s.ProfileIn) -> s.ProfileOut:
    m = Meter(ACC_PAYROLL.METER_PROFILE_SAVE)
    try:
        async with db.transaction() as tx:
            employee = await query.fetch_one(Employee, _company(books, query.eq(COL.ID, employee_id)), tx=tx)
            if employee is None:
                raise NotFoundError(ACC_PAYROLL.MSG_EMPLOYEE_NOT_FOUND)
            values = body.model_dump()
            for key in (COL.CIVIL_ID, COL.BANK_NAME, COL.IBAN):
                values[key] = (values[key] or TEXT.EMPTY).strip() or None
            existing = await query.fetch_one(
                AccPayProfile, _company(books, query.eq(COL.EMPLOYEE_ID, employee_id)), tx=tx
            )
            if existing:
                await query.update(AccPayProfile, values, [query.eq(COL.ID, existing.id)], actor=books.actor, tx=tx)
                action = ACTION.UPDATED
            else:
                row = dict(
                    values, id=new_id(IDS.ACC_PAY_PROFILE_PREFIX), company_id=books.company_id, employee_id=employee_id
                )
                await query.insert(AccPayProfile, row, actor=books.actor, tx=tx)
                action = ACTION.CREATED
            await _log(books, action, ACC_PAYROLL.TARGET_PROFILE.format(code=employee.employee_code), tx)
            saved = await query.fetch_one(AccPayProfile, _company(books, query.eq(COL.EMPLOYEE_ID, employee_id)), tx=tx)
            return _profile_out(employee, saved)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Working out a run ───────────────────────────────────────────────────────


async def _attendance(employees: list[Employee], start: dt.date, end: dt.date) -> dict[str, list[calc.Day]]:
    """Each employee's attendance days in the month, up to today, from the same engine as the attendance screens.
    Days before the employee was added to Strata have no record and are paid."""
    m = Meter(ACC_PAYROLL.METER_ATTENDANCE)
    try:
        data = await attendance.load_inputs(employees, start, end)
        result: dict[str, list[calc.Day]] = {}
        for employee in employees:
            today = attendance.today_of(data.sub_companies.get(employee.sub_company_id))
            holidays = data.holidays.get(employee.sub_company_id, set())
            days: list[calc.Day] = []
            day = max(start, attendance.first_day(employee))
            while day <= min(end, today):
                record = attendance.build_record(employee, day, data)
                days.append(
                    calc.Day(
                        status=record.status, leave_type=record.leave_type, working_minutes=record.working_minutes,
                        overtime_minutes=record.overtime_minutes, late_minutes=record.late_minutes,
                        early_out_minutes=record.early_out_minutes,
                        weekly_off=WEEKDAY.ORDERED[day.weekday()] in employee.weekly_off, holiday=day in holidays,
                    )
                )  # fmt: skip
                day += dt.timedelta(days=1)
            result[employee.id] = days
        return result
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _openings(books: Books, employee_ids: list[str], period: dt.date, tx: query.Runner) -> dict[str, Decimal]:
    """Indemnity owed at the start of `period`: the closing balance of each employee's latest booked run before it.
    Employees with no earlier booked run are left out."""
    m = Meter(ACC_PAYROLL.METER_OPENINGS)
    try:
        runs = await query.fetch_all(
            AccPayrollRun,
            _company(books, query.in_(COL.STATUS, ACC_PAYROLL.BOOKED), query.lt(COL.PERIOD_START, period)),
            order_by=[(COL.PERIOD_START, True)],
            tx=tx,
        )
        if not runs or not employee_ids:
            return {}
        rank = {r.id: position for position, r in enumerate(runs)}
        lines = await query.fetch_all(
            AccPayrollLine,
            [query.in_(COL.RUN_ID, list(rank)), query.in_(COL.EMPLOYEE_ID, employee_ids)],
            tx=tx,
        )
        openings: dict[str, Decimal] = {}
        for line in sorted(lines, key=lambda x: rank[x.run_id]):
            openings.setdefault(line.employee_id, line.indemnity_balance)
        return openings
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def _remuneration(line: AccPayrollLine | AccPayProfile, rules: calc.Rules) -> Decimal:
    allowances = line.housing_allowance + line.transport_allowance + line.other_allowance
    return line.basic_salary + (allowances if rules.indemnity_on_allowances else ZERO)


def _pay_values(line: AccPayrollLine, rules: calc.Rules, extras: calc.Extras) -> dict[str, Decimal]:
    """The amounts of a line from its copied set-up and attendance figures. Pure, no I/O."""
    fixed = calc.Fixed(
        basic=line.basic_salary, allowances=line.housing_allowance + line.transport_allowance + line.other_allowance,
        pifss_covered=line.pifss_covered, pifss_salary=line.pifss_salary,
    )  # fmt: skip
    month = calc.Month(
        unpaid_days=line.unpaid_days, ot_minutes=line.ot_minutes, rest_day_minutes=line.rest_day_minutes,
        holiday_minutes=line.holiday_minutes, late_minutes=line.late_minutes,
    )  # fmt: skip
    pay = calc.compute(fixed, month, rules, extras)
    return dict(
        absence_deduction=pay.absence_deduction, late_deduction=pay.late_deduction, overtime_pay=pay.overtime_pay,
        gross_pay=pay.gross_pay, pifss_employee=pay.pifss_employee, pifss_employer=pay.pifss_employer,
        net_pay=pay.net_pay, bonus=extras.bonus, advance_recovery=extras.advance_recovery,
        other_deduction=extras.other_deduction,
    )  # fmt: skip


def _new_line(
    run: AccPayrollRun,
    employee: Employee,
    profile: AccPayProfile,
    days: list[calc.Day],
    rules: calc.Rules,
    opening: Decimal | None,
    kept: AccPayrollLine | None,
) -> AccPayrollLine:
    """A line for one employee: set-up copied, attendance summed, amounts worked out. `opening` is None when no
    earlier run was booked: the provision then starts at what was owed at the start of this month. Pure, no I/O."""
    end = _period_end(run.period_start)
    service_start = profile.service_start_date or employee.joining_date
    before = max((service_start - run.period_start).days, 0)
    month = calc.summarise(days, before)
    remuneration = _remuneration(profile, rules)
    if profile.indemnity_eligible:
        if opening is None:
            opening = calc.indemnity_owed(remuneration, service_start, run.period_start - dt.timedelta(days=1))
        balance = calc.indemnity_owed(remuneration, service_start, end)
    else:
        opening = balance = opening or ZERO
    line = AccPayrollLine(
        id=new_id(IDS.ACC_PAYROLL_LINE_PREFIX), company_id=run.company_id, run_id=run.id, employee_id=employee.id,
        basic_salary=profile.basic_salary, housing_allowance=profile.housing_allowance,
        transport_allowance=profile.transport_allowance, other_allowance=profile.other_allowance,
        pifss_covered=profile.pifss_covered, pifss_salary=profile.pifss_salary,
        indemnity_eligible=profile.indemnity_eligible, service_start_date=service_start, civil_id=profile.civil_id,
        payment_method=profile.payment_method, bank_name=profile.bank_name, iban=profile.iban, days_in_month=end.day,
        unpaid_days=month.unpaid_days, ot_minutes=month.ot_minutes, rest_day_minutes=month.rest_day_minutes,
        holiday_minutes=month.holiday_minutes, late_minutes=month.late_minutes, indemnity_opening=opening,
        indemnity_balance=balance, indemnity_accrual=round3(balance - opening), note=kept.note if kept else None,
    )  # fmt: skip
    extras = calc.Extras(
        bonus=kept.bonus, advance_recovery=kept.advance_recovery, other_deduction=kept.other_deduction
    ) if kept else calc.Extras()  # fmt: skip
    return line.model_copy(update=_pay_values(line, rules, extras))


async def _save_totals(books: Books, run_id: str, tx: query.Runner) -> None:
    m = Meter(ACC_PAYROLL.METER_TOTALS)
    try:
        lines = await query.fetch_all(AccPayrollLine, [query.eq(COL.RUN_ID, run_id)], tx=tx)
        await query.update(
            AccPayrollRun,
            dict(
                employee_count=len(lines), total_gross=total([x.gross_pay for x in lines]),
                total_deductions=total([x.pifss_employee + x.advance_recovery + x.other_deduction for x in lines]),
                total_net=total([x.net_pay for x in lines]),
                total_pifss_employer=total([x.pifss_employer for x in lines]),
                total_indemnity=total([x.indemnity_accrual for x in lines]),
            ),
            [query.eq(COL.ID, run_id)],
            actor=books.actor,
            tx=tx,
        )  # fmt: skip
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _build_lines(books: Books, run: AccPayrollRun, tx: query.Runner) -> None:
    """(Re)creates the lines of a draft from today's set-up and attendance, keeping what was typed on each line."""
    m = Meter(ACC_PAYROLL.METER_BUILD_LINES)
    try:
        rules = _rules(await _settings(books, tx))
        employees = await _employees(books, run.sub_company_id, tx)
        profiles = {r.employee_id: r for r in await query.fetch_all(AccPayProfile, _company(books), tx=tx)}
        end = _period_end(run.period_start)
        paid = [
            e for e in employees
            if e.id in profiles and profiles[e.id].basic_salary > 0
            and (profiles[e.id].service_start_date or e.joining_date) <= end
        ]  # fmt: skip
        if not paid:
            raise BadRequestError(ACC_PAYROLL.MSG_NO_EMPLOYEES)
        old = await query.fetch_all(AccPayrollLine, [query.eq(COL.RUN_ID, run.id)], tx=tx)
        kept = {x.employee_id: x for x in old}
        days = await _attendance(paid, run.period_start, end)
        openings = await _openings(books, [e.id for e in paid], run.period_start, tx)
        await query.soft_delete(AccPayrollLine, [query.eq(COL.RUN_ID, run.id)], actor=books.actor, tx=tx)
        for employee in paid:
            line = _new_line(
                run, employee, profiles[employee.id], days[employee.id], rules, openings.get(employee.id),
                kept.get(employee.id),
            )  # fmt: skip
            await query.insert(AccPayrollLine, line.model_dump(), actor=books.actor, tx=tx)
        await _save_totals(books, run.id, tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Runs ─────────────────────────────────────────────────────────────────────


async def _run(books: Books, run_id: str, tx: query.Runner = None, *, draft: bool = False) -> AccPayrollRun:
    """The company's run, 404 otherwise; with `draft`, 409 unless it is still a draft."""
    m = Meter(ACC_PAYROLL.METER_RUN_LOAD)
    try:
        run = await query.fetch_one(AccPayrollRun, _company(books, query.eq(COL.ID, run_id)), tx=tx)
        if run is None:
            raise NotFoundError(ACC_PAYROLL.MSG_RUN_NOT_FOUND)
        if draft and run.status != ACC_PAYROLL.DRAFT:
            raise ConflictError(ACC_PAYROLL.MSG_NOT_DRAFT)
        return run
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _warnings(books: Books, run: AccPayrollRun, lines: list[AccPayrollLine]) -> list[str]:
    """What the reviewer of a draft should know: staff left off, a month not over, unbooked past indemnity."""
    m = Meter(ACC_PAYROLL.METER_WARNINGS)
    try:
        warnings: list[str] = []
        end = _period_end(run.period_start)
        profiles = {r.employee_id: r for r in await query.fetch_all(AccPayProfile, _company(books))}
        on_run = {x.employee_id for x in lines}
        missing: list[str] = []
        later: list[str] = []
        for employee in await _employees(books, run.sub_company_id):
            profile = profiles.get(employee.id)
            if employee.id in on_run:
                continue
            if profile is None or profile.basic_salary <= 0:
                missing.append(employee.full_name)
            elif (profile.service_start_date or employee.joining_date) > end:
                later.append(employee.full_name)
        if missing:
            warnings.append(ACC_PAYROLL.WARN_NO_PROFILE.format(count=len(missing), names=_names(missing)))
        if later:
            warnings.append(ACC_PAYROLL.WARN_STARTS_LATER.format(count=len(later), names=_names(later)))
        if end >= dt.datetime.now(dt.UTC).date():
            warnings.append(ACC_PAYROLL.WARN_MONTH_OPEN.format(period=run.period_start))
        booked = await _openings(books, sorted(on_run), run.period_start, None)
        past = total([x.indemnity_opening for x in lines if x.employee_id not in booked])
        if past > 0:
            warnings.append(ACC_PAYROLL.WARN_PAST_INDEMNITY.format(amount=past))
        return warnings
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _detail(books: Books, run_id: str) -> s.RunDetail:
    m = Meter(ACC_PAYROLL.METER_DETAIL)
    try:
        run = await _run(books, run_id)
        lines = await query.fetch_all(AccPayrollLine, [query.eq(COL.RUN_ID, run.id)])
        ids = [x.employee_id for x in lines]
        employees = (
            {e.id: e for e in await query.fetch_all(Employee, _company(books, query.in_(COL.ID, ids)))} if ids else {}
        )
        sub = None
        if run.sub_company_id:
            sub = await query.fetch_one(SubCompany, [query.eq(COL.ID, run.sub_company_id)])
        out = []
        for line in lines:
            e = employees.get(line.employee_id)
            out.append(
                s.RunDetail.line(
                    line,
                    dict(
                        employee_code=e.employee_code if e else TEXT.EMPTY,
                        employee_name=e.full_name if e else TEXT.EMPTY,
                        department=e.department if e else TEXT.EMPTY,
                        designation=e.designation if e else None,
                    ),
                )
            )  # fmt: skip
        out.sort(key=lambda x: x.employee_code)
        warnings = await _warnings(books, run, lines) if run.status == ACC_PAYROLL.DRAFT else []
        return s.RunDetail(run=s.RunOut.of(run, sub.name if sub else None), lines=out, warnings=warnings)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def list_runs(books: Books) -> list[s.RunOut]:
    m = Meter(ACC_PAYROLL.METER_RUNS)
    try:
        runs = await query.fetch_all(
            AccPayrollRun, _company(books), order_by=[(COL.PERIOD_START, True), (COL.CREATION_DATE, True)]
        )
        subs = {x.id: x.name for x in await query.fetch_all(SubCompany, _company(books))}
        return [s.RunOut.of(r, subs.get(r.sub_company_id) if r.sub_company_id else None) for r in runs]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def get_run(books: Books, run_id: str) -> s.RunDetail:
    m = Meter(ACC_PAYROLL.METER_RUN_GET)
    try:
        return await _detail(books, run_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def create_run(books: Books, body: s.RunIn) -> s.RunDetail:
    """A draft for a month, for the whole company or one sub company. A month is paid once: a company-wide run and a
    sub company's run for the same month cannot both exist."""
    m = Meter(ACC_PAYROLL.METER_RUN_CREATE)
    try:
        start, end = attendance.month_range(body.month, body.year)
        if start > dt.datetime.now(dt.UTC).date():
            raise BadRequestError(ACC_PAYROLL.MSG_FUTURE_PERIOD)
        async with db.transaction() as tx:
            sub_id = body.sub_company_id or None
            if sub_id and not await query.exists(SubCompany, _company(books, query.eq(COL.ID, sub_id)), tx=tx):
                raise NotFoundError(ACC_PAYROLL.MSG_SUB_COMPANY_NOT_FOUND)
            others = await query.fetch_all(
                AccPayrollRun,
                _company(books, query.eq(COL.PERIOD_START, start), query.ne(COL.STATUS, ACC_PAYROLL.CANCELLED)),
                tx=tx,
            )
            for other in others:
                if other.sub_company_id is None or sub_id is None or other.sub_company_id == sub_id:
                    raise ConflictError(
                        ACC_PAYROLL.MSG_OVERLAP.format(period=start, number=other.number or ACC_PAYROLL.DRAFT)
                    )
            run_id = new_id(IDS.ACC_PAYROLL_RUN_PREFIX)
            await query.insert(
                AccPayrollRun,
                dict(
                    id=run_id, company_id=books.company_id, sub_company_id=sub_id, period_start=start,
                    status=ACC_PAYROLL.DRAFT, posting_date=end, note=body.note,
                ),
                actor=books.actor,
                tx=tx,
            )  # fmt: skip
            await _build_lines(books, await _run(books, run_id, tx), tx)
            await _log(books, ACTION.CREATED, ACC_PAYROLL.TARGET_RUN.format(period=start), tx)
        return await _detail(books, run_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def recalculate(books: Books, run_id: str) -> s.RunDetail:
    m = Meter(ACC_PAYROLL.METER_RUN_RECALCULATE)
    try:
        async with db.transaction() as tx:
            run = await _run(books, run_id, tx, draft=True)
            await _build_lines(books, run, tx)
            await _log(books, ACTION.UPDATED, ACC_PAYROLL.TARGET_RUN.format(period=run.period_start), tx)
        return await _detail(books, run_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def update_line(books: Books, run_id: str, line_id: str, body: s.LineIn) -> s.RunDetail:
    """A bonus, an advance recovery, other deductions or a note on one employee of a draft."""
    m = Meter(ACC_PAYROLL.METER_RUN_LINE)
    try:
        async with db.transaction() as tx:
            run = await _run(books, run_id, tx, draft=True)
            line = await query.fetch_one(
                AccPayrollLine, [query.eq(COL.ID, line_id), query.eq(COL.RUN_ID, run.id)], tx=tx
            )
            if line is None:
                raise NotFoundError(ACC_PAYROLL.MSG_LINE_NOT_FOUND)
            rules = _rules(await _settings(books, tx))
            extras = calc.Extras(
                bonus=body.bonus, advance_recovery=body.advance_recovery, other_deduction=body.other_deduction
            )
            values = dict(_pay_values(line, rules, extras), note=(body.note or TEXT.EMPTY).strip() or None)
            await query.update(AccPayrollLine, values, [query.eq(COL.ID, line.id)], actor=books.actor, tx=tx)
            await _save_totals(books, run.id, tx)
            await _log(books, ACTION.UPDATED, ACC_PAYROLL.TARGET_RUN.format(period=run.period_start), tx)
        return await _detail(books, run_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _accounts(books: Books, tx: query.Runner) -> dict[str, str]:
    """Payroll's system accounts by key; a missing one is named in the error."""
    m = Meter(ACC_PAYROLL.METER_ACCOUNTS)
    try:
        rows = await query.fetch_all(
            AccAccount, _company(books, query.in_(COL.SYSTEM_KEY, ACC_PAYROLL.SYSTEM_KEYS)), tx=tx
        )
        found = {r.system_key: r.id for r in rows if r.system_key}
        for key in ACC_PAYROLL.SYSTEM_KEYS:
            if key not in found:
                raise BadRequestError(ACCOUNTS.MSG_NO_SYSTEM_ACCOUNT.format(key=key))
        return found
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def _side(
    account_id: str, amount: Decimal, *, employee_id: str | None = None, memo: str | None = None
) -> engine.EntryLine:
    """A debit when `amount` is positive, a credit when negative. Pure, no I/O."""
    if amount >= 0:
        return engine.EntryLine(account_id=account_id, debit=amount, employee_id=employee_id, memo=memo)
    return engine.EntryLine(account_id=account_id, credit=-amount, employee_id=employee_id, memo=memo)


def entry_lines(run: AccPayrollRun, lines: list[AccPayrollLine], accounts: dict[str, str]) -> list[engine.EntryLine]:
    """The posting of a run (see the module docstring). Balances by construction: per line, gross - other deduction =
    net + employee PIFSS + advance recovery. Pure, no I/O."""
    salary = ACC_PAYROLL.MEMO_SALARY.format(period=run.period_start)
    indemnity = ACC_PAYROLL.MEMO_INDEMNITY.format(period=run.period_start)
    result = [
        _side(
            accounts[ACCOUNTS.SYS_SALARIES_EXPENSE], x.gross_pay - x.other_deduction, employee_id=x.employee_id,
            memo=salary,
        )
        for x in lines
    ]  # fmt: skip
    result += [
        _side(accounts[ACCOUNTS.SYS_SALARIES_PAYABLE], -total([x.net_pay for x in lines])),
        _side(accounts[ACCOUNTS.SYS_PIFSS_EXPENSE], total([x.pifss_employer for x in lines])),
        _side(accounts[ACCOUNTS.SYS_PIFSS_PAYABLE], -total([x.pifss_employee + x.pifss_employer for x in lines])),
        _side(accounts[ACCOUNTS.SYS_EMPLOYEE_ADVANCES], -total([x.advance_recovery for x in lines])),
    ]
    result += [
        _side(accounts[ACCOUNTS.SYS_INDEMNITY_EXPENSE], x.indemnity_accrual, employee_id=x.employee_id, memo=indemnity)
        for x in lines
    ]  # fmt: skip
    result.append(_side(accounts[ACCOUNTS.SYS_INDEMNITY_PROVISION], -total([x.indemnity_accrual for x in lines])))
    return result


async def post_run(books: Books, run_id: str, body: s.PostIn) -> s.RunDetail:
    """Books the draft. Indemnity openings are refreshed first, so a month posted after the one before it was
    booked starts from that month's closing balance."""
    m = Meter(ACC_PAYROLL.METER_RUN_POST)
    try:
        async with db.transaction() as tx:
            run = await _run(books, run_id, tx, draft=True)
            lines = await query.fetch_all(AccPayrollLine, [query.eq(COL.RUN_ID, run.id)], tx=tx)
            openings = await _openings(books, [x.employee_id for x in lines], run.period_start, tx)
            for line in lines:
                opening = openings.get(line.employee_id)
                if opening is not None and opening != line.indemnity_opening:
                    balance = line.indemnity_balance if line.indemnity_eligible else opening
                    await query.update(
                        AccPayrollLine,
                        dict(
                            indemnity_opening=opening, indemnity_balance=balance,
                            indemnity_accrual=round3(balance - opening),
                        ),
                        [query.eq(COL.ID, line.id)],
                        actor=books.actor,
                        tx=tx,
                    )  # fmt: skip
            await _save_totals(books, run.id, tx)
            lines = await query.fetch_all(AccPayrollLine, [query.eq(COL.RUN_ID, run.id)], tx=tx)
            negative = next((x for x in lines if x.net_pay < 0), None)
            if negative is not None:
                employee = await query.fetch_one(Employee, [query.eq(COL.ID, negative.employee_id)], tx=tx)
                name = employee.full_name if employee else negative.employee_id
                raise BadRequestError(ACC_PAYROLL.MSG_NEGATIVE_NET.format(name=name, net=negative.net_pay))
            date = body.posting_date or run.posting_date
            number = await engine.next_number(tx, books, ACCOUNTS.PAYROLL)
            await engine.post(
                tx, books, date=date, doc_type=ACCOUNTS.PAYROLL, source_id=run.id, number=number,
                narration=ACC_PAYROLL.NARRATION.format(period=run.period_start),
                lines=entry_lines(run, lines, await _accounts(books, tx)),
            )  # fmt: skip
            await query.update(
                AccPayrollRun,
                dict(status=ACC_PAYROLL.POSTED, number=number, posting_date=date),
                [query.eq(COL.ID, run.id)],
                actor=books.actor,
                tx=tx,
            )
            net = total([x.net_pay for x in lines])
            details = ACC_PAYROLL.DETAILS_POSTED.format(number=number, net=net, count=len(lines))
            await _log(books, ACTION.UPDATED, ACC_PAYROLL.TARGET_RUN.format(period=run.period_start), tx, details)
        return await _detail(books, run_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def pay_run(books: Books, run_id: str, body: s.PayIn) -> s.RunDetail:
    """Books the payment of the net salaries from one bank or cash account."""
    m = Meter(ACC_PAYROLL.METER_RUN_PAY)
    try:
        async with db.transaction() as tx:
            run = await _run(books, run_id, tx)
            if run.status != ACC_PAYROLL.POSTED:
                raise ConflictError(ACC_PAYROLL.MSG_NOT_POSTED)
            account = await query.fetch_one(AccAccount, _company(books, query.eq(COL.ID, body.account_id)), tx=tx)
            if account is None or account.is_group or not (account.is_bank or account.is_cash):
                raise BadRequestError(ACC_PAYROLL.MSG_PAY_ACCOUNT)
            if body.date < run.posting_date:
                raise BadRequestError(ACC_PAYROLL.MSG_PAY_DATE)
            payable = (await _accounts(books, tx))[ACCOUNTS.SYS_SALARIES_PAYABLE]
            await engine.post(
                tx, books, date=body.date, doc_type=ACCOUNTS.PAYROLL, source_id=run.id, number=run.number or TEXT.EMPTY,
                narration=ACC_PAYROLL.NARRATION_PAID.format(period=run.period_start),
                lines=[
                    engine.EntryLine(account_id=payable, debit=run.total_net),
                    engine.EntryLine(account_id=account.id, credit=run.total_net),
                ],
            )  # fmt: skip
            await query.update(
                AccPayrollRun,
                dict(status=ACC_PAYROLL.PAID, paid_date=body.date, pay_account_id=account.id),
                [query.eq(COL.ID, run.id)],
                actor=books.actor,
                tx=tx,
            )
            details = ACC_PAYROLL.DETAILS_PAID.format(net=run.total_net, date=body.date)
            await _log(books, ACTION.UPDATED, ACC_PAYROLL.TARGET_RUN.format(period=run.period_start), tx, details)
        return await _detail(books, run_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def cancel_run(books: Books, run_id: str, body: s.CancelIn) -> s.RunDetail:
    """Reverses the salary entry (and the payment, if any). The month can then be run again."""
    m = Meter(ACC_PAYROLL.METER_RUN_CANCEL)
    try:
        async with db.transaction() as tx:
            run = await _run(books, run_id, tx)
            if run.status == ACC_PAYROLL.CANCELLED:
                raise ConflictError(ACC_PAYROLL.MSG_ALREADY_CANCELLED)
            if run.status in ACC_PAYROLL.BOOKED:
                await engine.reverse_entries(tx, books, run.id, run.number or TEXT.EMPTY)
            await query.update(
                AccPayrollRun, dict(status=ACC_PAYROLL.CANCELLED), [query.eq(COL.ID, run.id)], actor=books.actor, tx=tx
            )
            details = ACC_PAYROLL.DETAILS_CANCELLED.format(reason=body.reason.strip())
            await _log(books, ACTION.CANCELLED, ACC_PAYROLL.TARGET_RUN.format(period=run.period_start), tx, details)
        return await _detail(books, run_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def delete_run(books: Books, run_id: str) -> None:
    """Removes a draft (nothing was booked)."""
    m = Meter(ACC_PAYROLL.METER_RUN_DELETE)
    try:
        async with db.transaction() as tx:
            run = await _run(books, run_id, tx, draft=True)
            await query.soft_delete(AccPayrollLine, [query.eq(COL.RUN_ID, run.id)], actor=books.actor, tx=tx)
            await query.soft_delete(AccPayrollRun, [query.eq(COL.ID, run.id)], actor=books.actor, tx=tx)
            await _log(books, ACTION.DELETED, ACC_PAYROLL.TARGET_RUN.format(period=run.period_start), tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
