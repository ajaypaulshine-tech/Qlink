"""Attendance reports (spec 10): collect records, lay them out, render to a file."""

import datetime as dt
from dataclasses import dataclass

from src.app.api.attendance import service as attendance
from src.app.api.attendance.schemas import AttendanceRecord
from src.app.api.common import modules, tenancy
from src.app.api.reports import render
from src.app.api.reports.render import Section
from src.app.api.reports.schemas import ReportIn
from src.core.artifacts.constants.default import ATT, COL, MODULES, REPORTS, STATE, TEXT
from src.core.exceptions import BadRequestError
from src.core.lib import query
from src.core.utils.metering import Meter
from src.db.models.attendance import Employee
from src.dependencies.auth import Caller


@dataclass(frozen=True)
class Report:
    """A finished file."""

    content: bytes
    filename: str
    media_type: str


def _clock(moment: dt.datetime | None) -> str:
    return moment.strftime(REPORTS.CLOCK) if moment else TEXT.EMPTY


def _hours(minutes: int) -> float:
    return round(minutes / ATT.MINUTES_PER_HOUR, REPORTS.HOURS_DECIMALS)


def _need(value: object, field: str, report_type: str) -> None:
    if value is None:
        raise BadRequestError(REPORTS.MSG_NEED.format(field=field, type=report_type))


def day_rows(records: list[AttendanceRecord]) -> list[list[str | int | float]]:
    """One row per day with every column. Pure, no I/O."""
    return [
        [
            r.date.isoformat(), r.shift_name, _clock(r.first_punch_in), _clock(r.last_punch_out),
            _hours(r.working_minutes), _hours(r.break_minutes), r.late_minutes, r.early_out_minutes,
            r.overtime_minutes, REPORTS.STATUS_LABELS.get(r.status, r.status),
        ]
        for r in records
    ]  # fmt: skip


def with_totals(rows: list[list[str | int | float]], records: list[AttendanceRecord]) -> list[list[str | int | float]]:
    """The day rows plus a totals row. Pure, no I/O."""
    total = [
        REPORTS.TOTAL_LABEL, TEXT.EMPTY, TEXT.EMPTY, TEXT.EMPTY,
        _hours(sum(r.working_minutes for r in records)), _hours(sum(r.break_minutes for r in records)),
        sum(r.late_minutes for r in records), sum(r.early_out_minutes for r in records),
        sum(r.overtime_minutes for r in records), TEXT.EMPTY,
    ]  # fmt: skip
    return [*rows, total]


def _count(records: list[AttendanceRecord], *statuses: str) -> int:
    """Days whose status is one of `statuses`. Pure, no I/O."""
    return sum(r.status in statuses for r in records)


def daily_section(day: dt.date, records: list[AttendanceRecord]) -> Section:
    rows = [
        [
            r.employee_code, r.employee_name, r.department, r.shift_name, _clock(r.first_punch_in),
            _clock(r.last_punch_out), _hours(r.working_minutes), r.late_minutes, r.early_out_minutes,
            r.overtime_minutes, REPORTS.STATUS_LABELS.get(r.status, r.status),
        ]
        for r in sorted(records, key=lambda r: r.employee_code)
    ]  # fmt: skip
    return Section(REPORTS.TITLE_DAILY.format(date=day), REPORTS.HEADERS_DAILY, rows)


def monthly_section(month: int, year: int, employees: list[Employee], records: list[AttendanceRecord]) -> Section:
    """Per-employee counts and hours, then a day-by-day status grid (one column per day)."""
    last = attendance.month_range(month, year)[1].day
    headers = (*REPORTS.HEADERS_MONTHLY, *(str(d) for d in range(1, last + 1)))
    by_employee: dict[str, list[AttendanceRecord]] = {}
    for record in records:
        by_employee.setdefault(record.employee_id, []).append(record)
    rows: list[list[str | int | float]] = []
    for employee in employees:
        mine = by_employee.get(employee.id, [])
        grid = {r.date.day: REPORTS.GRID_CODES.get(r.status, TEXT.EMPTY) for r in mine}
        rows.append(
            [
                employee.employee_code, employee.full_name, employee.department,
                _count(mine, *ATT.ATTENDED), _count(mine, ATT.ABSENT), _count(mine, ATT.LATE),
                _count(mine, ATT.EARLY_OUT),
                _count(mine, ATT.ON_LEAVE), _count(mine, ATT.HOLIDAY), _count(mine, ATT.WEEKLY_OFF),
                _hours(sum(r.working_minutes for r in mine)), _hours(sum(r.overtime_minutes for r in mine)),
                *(grid.get(d, TEXT.EMPTY) for d in range(1, last + 1)),
            ]
        )  # fmt: skip
    return Section(REPORTS.TITLE_MONTHLY.format(first=dt.date(year, month, 1)), headers, rows, REPORTS.GRID_KEY)


def employee_section(employee: Employee, records: list[AttendanceRecord]) -> Section:
    title = REPORTS.TITLE_EMPLOYEE.format(name=employee.full_name, code=employee.employee_code)
    return Section(title, REPORTS.HEADERS_DAYS, with_totals(day_rows(records), records))


async def _employees(caller: Caller, body: ReportIn) -> list[Employee]:
    m = Meter(REPORTS.METER_COLLECT)
    try:
        conds = [
            *tenancy.scope_conds(caller, sub_company_id=body.sub_company_id),
            query.eq_if(COL.DEPARTMENT, body.department),
        ]
        if body.employee_ids is not None:
            conds.append(query.in_(COL.ID, body.employee_ids))
        else:
            conds.append(query.eq(COL.STATUS, STATE.ACTIVE))
        return await query.fetch_all(Employee, conds, order_by=[(COL.EMPLOYEE_CODE, False)])
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def _filename(body: ReportIn, ext: str, now: dt.datetime) -> str:
    """Spec 10 file names. Pure, no I/O."""
    if body.type == REPORTS.DAILY and body.date:
        return REPORTS.NAME_DAILY.format(date=body.date.strftime(REPORTS.DATE_COMPACT), ext=ext)
    if body.type == REPORTS.MONTHLY and body.month and body.year:
        return REPORTS.NAME_MONTHLY.format(
            year=body.year, month=REPORTS.MONTH_TWO_DIGITS.format(month=body.month), ext=ext
        )
    return REPORTS.NAME_OTHER.format(type=body.type.lower(), stamp=now.strftime(REPORTS.STAMP_FORMAT), ext=ext)


async def generate(caller: Caller, body: ReportIn) -> Report:
    m = Meter(REPORTS.METER_GENERATE)
    try:
        await modules.assert_feature(caller, MODULES.TIME_REPORTS)
        if body.type not in REPORTS.TYPES:
            raise BadRequestError(REPORTS.MSG_BAD_TYPE)
        if body.format not in REPORTS.FORMATS:
            raise BadRequestError(REPORTS.MSG_BAD_FORMAT)
        today = dt.date.today()
        sections: list[Section] = []
        employees = await _employees(caller, body)
        if body.type == REPORTS.DAILY:
            _need(body.date, COL.DATE, body.type)
            if body.date > today:
                raise BadRequestError(REPORTS.MSG_FUTURE)
            records = await attendance.build_range(employees, body.date, body.date)
            sections.append(daily_section(body.date, records))
        elif body.type == REPORTS.MONTHLY:
            _need(body.month, COL.MONTH, body.type)
            _need(body.year, COL.YEAR, body.type)
            start, end = attendance.month_range(body.month, body.year)
            if start > today:
                raise BadRequestError(REPORTS.MSG_FUTURE)
            records = await attendance.build_range(employees, start, end)
            sections.append(monthly_section(body.month, body.year, employees, records))
        else:
            ids = body.employee_ids or []
            if body.type == REPORTS.EMPLOYEE:
                if len(ids) != 1:
                    raise BadRequestError(REPORTS.MSG_ONE_EMPLOYEE)
                _need(body.month, COL.MONTH, body.type)
                _need(body.year, COL.YEAR, body.type)
                start, end = attendance.month_range(body.month, body.year)
            else:
                if not ids or len(ids) > REPORTS.MAX_EMPLOYEES:
                    raise BadRequestError(REPORTS.MSG_TOO_MANY)
                _need(body.start_date, COL.START_DATE, body.type)
                _need(body.end_date, COL.END_DATE, body.type)
                start, end = body.start_date, body.end_date
                if end < start:
                    raise BadRequestError(REPORTS.MSG_RANGE_ORDER)
                if (end - start).days + 1 > REPORTS.MAX_RANGE_DAYS:
                    raise BadRequestError(REPORTS.MSG_RANGE)
            if start > today or end > today and body.type == REPORTS.MULTI_EMPLOYEE:
                raise BadRequestError(REPORTS.MSG_FUTURE)
            if not employees:
                raise BadRequestError(REPORTS.MSG_NO_EMPLOYEES)
            records = await attendance.build_range(employees, start, end)
            for employee in employees:
                sections.append(employee_section(employee, [r for r in records if r.employee_id == employee.id]))
        if not employees:
            raise BadRequestError(REPORTS.MSG_NO_EMPLOYEES)
        return Report(
            content=render.render(body.format, sections, employees[0].company_name),
            filename=_filename(body, REPORTS.EXTENSIONS[body.format], dt.datetime.now()),
            media_type=REPORTS.MEDIA_TYPES[body.format],
        )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
