"""Attendance, derived on read from raw punches + manual entries + leave days (spec 6, 9.3).

Nothing is stored per day, so a changed shift, setting, holiday or weekly off is reflected on past days at once (D6).
"""

import datetime as dt
from dataclasses import dataclass, field
from zoneinfo import ZoneInfo

from src.app.api.attendance import engine
from src.app.api.attendance.engine import DayInputs, Rules, ShiftRules, Tap
from src.app.api.attendance.schemas import (
    AttendanceRecord,
    DailyOut,
    DailyStats,
    PunchRecord,
)
from src.app.api.attendance_settings.schemas import SettingsBody
from src.app.api.common import modules, tenancy
from src.core.artifacts.constants.default import ATT, COL, MODULES, STATE, WEEKDAY
from src.core.exceptions import BadRequestError
from src.core.lib import query
from src.core.utils.metering import Meter
from src.db.models.attendance import (
    AttendanceSettings,
    Employee,
    Holiday,
    LeaveDay,
    ManualEntry,
    Shift,
)
from src.db.models.company import SubCompany
from src.db.models.device import Punch
from src.dependencies.auth import Caller


@dataclass
class Inputs:
    """Everything the engine needs for a set of employees over a date range, loaded in bulk."""

    shifts: dict[str, Shift] = field(default_factory=dict)
    rules: dict[str, Rules] = field(default_factory=dict)
    holidays: dict[str, set[dt.date]] = field(default_factory=dict)
    punches: dict[tuple[str, dt.date], list[Punch]] = field(default_factory=dict)
    manual: dict[tuple[str, dt.date], ManualEntry] = field(default_factory=dict)
    leave: dict[tuple[str, dt.date], LeaveDay] = field(default_factory=dict)
    sub_companies: dict[str, SubCompany] = field(default_factory=dict)


def shift_rules(shift: Shift) -> ShiftRules:
    """Engine view of a shift. Pure, no I/O."""
    return ShiftRules(
        start_minute=engine.to_minute(shift.start_time),
        end_minute=engine.to_minute(shift.end_time),
        is_overnight=shift.is_overnight,
        grace_minutes=shift.grace_period_minutes,
        minimum_working_hours=shift.minimum_working_hours,
    )


def engine_rules(settings: SettingsBody) -> Rules:
    """Engine view of company settings. Pure, no I/O."""
    return Rules(
        early_out_threshold=settings.early_out_threshold_minutes,
        minimum_hours_enabled=settings.minimum_working_hours_enabled,
        overtime_threshold=settings.overtime_threshold_minutes,
        overtime_enabled=settings.overtime_enabled,
    )


def first_day(employee: Employee) -> dt.date:
    """D7: the later of the joining date and the day the record was created."""
    return max(employee.joining_date, employee.created_at.date())


def today_of(sub: SubCompany | None) -> dt.date:
    """Today in the sub company's time zone (UTC when unknown). Pure, no I/O."""
    zone = ZoneInfo(sub.timezone) if sub else dt.UTC
    return dt.datetime.now(zone).date()


async def load_inputs(employees: list[Employee], start: dt.date, end: dt.date) -> Inputs:
    """Bulk-load shifts, settings, holidays, punches, manual entries and leave for the employees and range."""
    m = Meter(ATT.METER_LOAD)
    try:
        data = Inputs()
        if not employees:
            return data
        ids = list({e.id for e in employees})
        shift_ids = list({e.shift_id for e in employees})
        company_ids = list({e.company_id for e in employees})
        sub_ids = list({e.sub_company_id for e in employees})
        for shift in await query.fetch_all(Shift, [query.in_(COL.ID, shift_ids)]):
            data.shifts[shift.id] = shift
        saved = await query.fetch_all(AttendanceSettings, [query.in_(COL.COMPANY_ID, company_ids)])
        by_company = {row.company_id: row for row in saved}
        for company_id in company_ids:
            row = by_company.get(company_id)
            body = (
                SettingsBody.model_validate(row.model_dump(include=set(SettingsBody.model_fields)))
                if row
                else SettingsBody()
            )
            data.rules[company_id] = engine_rules(body)
        for sub in await query.fetch_all(SubCompany, [query.in_(COL.ID, sub_ids)]):
            data.sub_companies[sub.id] = sub
        holidays = await query.fetch_all(
            Holiday,
            [
                query.in_(COL.SUB_COMPANY_ID, sub_ids),
                query.eq(COL.STATUS, STATE.ACTIVE),
                query.gte(COL.DATE, start),
                query.lte(COL.DATE, end),
            ],
        )
        for holiday in holidays:
            data.holidays.setdefault(holiday.sub_company_id, set()).add(holiday.date)
        lower = dt.datetime.combine(start, dt.time.min)
        upper = dt.datetime.combine(end + dt.timedelta(days=ATT.PUNCH_LOOKAHEAD_DAYS), dt.time.min)
        punches = await query.fetch_all(
            Punch,
            [
                query.in_(COL.EMPLOYEE_ID, ids),
                query.eq(COL.APPLIED, True),
                query.gte(COL.PUNCH_TIME, lower),
                query.lt(COL.PUNCH_TIME, upper),
            ],
            order_by=[(COL.PUNCH_TIME, False)],
        )
        employee_by_id = {e.id: e for e in employees}
        for punch in punches:
            employee = employee_by_id[punch.employee_id]
            day = engine.owner_date(punch.punch_time, shift_rules(data.shifts[employee.shift_id]))
            if start <= day <= end:
                data.punches.setdefault((punch.employee_id, day), []).append(punch)
        window = [query.in_(COL.EMPLOYEE_ID, ids)]
        for entry in await query.fetch_all(
            ManualEntry, [*window, query.gte(COL.ENTRY_DATE, start), query.lte(COL.ENTRY_DATE, end)]
        ):
            data.manual[(entry.employee_id, entry.entry_date)] = entry
        for leave in await query.fetch_all(
            LeaveDay, [*window, query.gte(COL.LEAVE_DATE, start), query.lte(COL.LEAVE_DATE, end)]
        ):
            data.leave[(leave.employee_id, leave.leave_date)] = leave
        return data
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def _device_taps(punches: list[Punch]) -> list[Tap]:
    """Taps from stored punches: the stored direction when every punch has one, else alternate. Pure, no I/O."""
    if punches and all(p.punch_type for p in punches):
        return [Tap(p.punch_time, p.punch_type or ATT.IN, p.id, p.device_id, p.device_name) for p in punches]
    by_time = {p.punch_time: p for p in punches}
    taps: list[Tap] = []
    for moment, kind in engine.dedupe_and_alternate(list(by_time)):
        p = by_time[moment]
        taps.append(Tap(moment, kind, p.id, p.device_id, p.device_name))
    return taps


def build_record(employee: Employee, day: dt.date, data: Inputs) -> AttendanceRecord:
    """One employee-day, decided by section 9.1. Pure given `data`, no I/O."""
    shift = data.shifts[employee.shift_id]
    sub = data.sub_companies.get(employee.sub_company_id)
    manual = data.manual.get((employee.id, day))
    leave = data.leave.get((employee.id, day))
    inputs = DayInputs(
        device_taps=_device_taps(data.punches.get((employee.id, day), [])),
        manual=[p for p in manual.punches] if manual else None,
        leave=leave is not None,
        weekly_off=WEEKDAY.ORDERED[day.weekday()] in employee.weekly_off,
        holiday=day in data.holidays.get(employee.sub_company_id, set()),
    )
    metrics, is_manual = engine.decide(day, inputs, shift_rules(shift), data.rules[employee.company_id])
    punch_records = [
        PunchRecord(
            id=tap.id or ATT.MANUAL_ID.format(employee=employee.id, day=day.isoformat(), index=index),
            employee_id=employee.id,
            employee_code=employee.employee_code,
            employee_name=employee.full_name,
            device_id=tap.device_id,
            device_name=tap.device_name,
            punch_time=tap.time,
            punch_type=tap.type,
            company_id=employee.company_id,
            sub_company_id=employee.sub_company_id,
            date=day,
        )
        for index, tap in enumerate(metrics.taps)
    ]
    show_leave = leave is not None and inputs.manual is None
    return AttendanceRecord(
        id=ATT.RECORD_ID.format(employee=employee.id, day=day.isoformat()),
        employee_id=employee.id,
        employee_code=employee.employee_code,
        employee_name=employee.full_name,
        department=employee.department,
        designation=employee.designation,
        date=day,
        shift_id=shift.id,
        shift_name=shift.name,
        shift_start_time=shift.start_time,
        shift_end_time=shift.end_time,
        first_punch_in=metrics.first_in,
        last_punch_out=metrics.last_out,
        punch_records=punch_records,
        working_minutes=metrics.working,
        break_minutes=metrics.breaks,
        late_minutes=metrics.late,
        early_out_minutes=metrics.early_out,
        overtime_minutes=metrics.overtime,
        status=metrics.status,
        company_id=employee.company_id,
        sub_company_id=employee.sub_company_id,
        sub_company_name=sub.name if sub else None,
        is_manual=True if is_manual else None,
        manual_reason=manual.reason if manual and is_manual else None,
        manual_source=manual.source if manual and is_manual else None,
        manual_by=manual.entered_by if manual and is_manual else None,
        manual_at=manual.creation_date if manual and is_manual else None,
        leave_type=leave.leave_type if show_leave and leave else None,
        leave_request_id=leave.request_id if show_leave and leave else None,
        leave_source=leave.source if show_leave and leave else None,
        leave_reason=leave.reason if show_leave and leave else None,
        leave_marked_by=leave.marked_by if show_leave and leave else None,
        leave_marked_at=leave.creation_date if show_leave and leave else None,
    )


def stats_of(records: list[AttendanceRecord]) -> DailyStats:
    """Daily counters. `present` = PRESENT + LATE + EARLY_OUT; `missingPunch` = INCOMPLETE. Pure, no I/O."""
    counts = DailyStats(total=len(records))
    for record in records:
        counts.overtime_minutes += record.overtime_minutes
        if record.status in ATT.ATTENDED:
            counts.present += 1
        if record.status == ATT.ABSENT:
            counts.absent += 1
        elif record.status == ATT.LATE:
            counts.late += 1
        elif record.status == ATT.EARLY_OUT:
            counts.early_out += 1
        elif record.status == ATT.INCOMPLETE:
            counts.missing_punch += 1
        elif record.status == ATT.ON_LEAVE:
            counts.on_leave += 1
        elif record.status == ATT.HOLIDAY:
            counts.holiday += 1
        elif record.status == ATT.WEEKLY_OFF:
            counts.weekly_off += 1
    return counts


async def _employees(caller: Caller, conds: list[query.Cond | None]) -> list[Employee]:
    return await query.fetch_all(
        Employee, [*tenancy.scope_conds(caller), *conds], order_by=[(COL.EMPLOYEE_CODE, False)]
    )


def _has_data(employee_id: str, day: dt.date, data: Inputs) -> bool:
    """True when a punch, manual entry or leave day exists. Pure, no I/O."""
    key = (employee_id, day)
    return key in data.punches or key in data.manual or key in data.leave


async def build_range(employees: list[Employee], start: dt.date, end: dt.date) -> list[AttendanceRecord]:
    """A record for every employee and every date in the range that falls between their first day and today."""
    m = Meter(ATT.METER_BUILD)
    try:
        data = await load_inputs(employees, start, end)
        records: list[AttendanceRecord] = []
        for employee in employees:
            today = today_of(data.sub_companies.get(employee.sub_company_id))
            last = min(end, today)
            begin = first_day(employee)
            day = start
            while day <= last:
                # D7: nothing before the first day, unless real data (a punch, entry or leave) exists for it.
                if day >= begin or _has_data(employee.id, day, data):
                    records.append(build_record(employee, day, data))
                day += dt.timedelta(days=1)
        return records
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def daily(
    caller: Caller,
    day: dt.date,
    *,
    sub_company_id: str | None,
    department: str | None,
    status: str | None,
    search: str | None,
) -> DailyOut:
    m = Meter(ATT.METER_DAILY)
    try:
        await modules.assert_feature(caller, MODULES.TIME_ATTENDANCE)
        employees = await _employees(
            caller,
            [
                query.eq(COL.STATUS, STATE.ACTIVE),
                query.eq_if(COL.SUB_COMPANY_ID, sub_company_id),
                query.eq_if(COL.DEPARTMENT, department),
                query.search((COL.FULL_NAME, COL.EMPLOYEE_CODE), search),
            ],
        )
        records = await build_range(employees, day, day)
        records = [r for r in records if not status or r.status == status] if status else records
        return DailyOut(records=records, stats=stats_of(records))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def month_range(month: int, year: int) -> tuple[dt.date, dt.date]:
    """First and last date of a month. Pure, no I/O."""
    if not ATT.MONTH_MIN <= month <= ATT.MONTH_MAX:
        raise BadRequestError(ATT.MSG_BAD_MONTH)
    start = dt.date(year, month, 1)
    following = dt.date(year + (month == ATT.MONTH_MAX), month % ATT.MONTH_MAX + 1, 1)
    return start, following - dt.timedelta(days=1)


async def monthly(
    caller: Caller,
    month: int,
    year: int,
    *,
    sub_company_id: str | None,
    department: str | None,
    employee_id: str | None,
) -> list[AttendanceRecord]:
    m = Meter(ATT.METER_MONTHLY)
    try:
        await modules.assert_feature(caller, MODULES.TIME_ATTENDANCE)
        start, end = month_range(month, year)
        employees = await _employees(
            caller,
            [
                query.eq_if(COL.ID, employee_id),
                query.eq_if(COL.SUB_COMPANY_ID, sub_company_id),
                query.eq_if(COL.DEPARTMENT, department),
                None if employee_id else query.eq(COL.STATUS, STATE.ACTIVE),
            ],
        )
        records = await build_range(employees, start, end)
        return sorted(records, key=lambda r: (r.date, r.employee_code))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def employee_month(caller: Caller, employee_id: str, month: int, year: int) -> list[AttendanceRecord]:
    m = Meter(ATT.METER_EMPLOYEE_MONTH)
    try:
        await modules.assert_feature(caller, MODULES.TIME_ATTENDANCE)
        await tenancy.get_in_scope(Employee, employee_id, caller, ATT.LABEL)
        start, end = month_range(month, year)
        employees = await _employees(caller, [query.eq(COL.ID, employee_id)])
        return await build_range(employees, start, end)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def day_record(caller: Caller, employee_id: str, day: dt.date) -> AttendanceRecord:
    """One day, or 404 when it is in the future or before the employee's first day."""
    m = Meter(ATT.METER_DAY)
    try:
        await modules.assert_feature(caller, MODULES.TIME_ATTENDANCE)
        employee = await tenancy.get_in_scope(Employee, employee_id, caller, ATT.LABEL)
        records = await build_range([employee], day, day)
        if not records:
            raise tenancy.not_found(ATT.LABEL_DAY)
        return records[0]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
