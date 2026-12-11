"""Dashboards (spec 4.8). "Present" means attended at all: PRESENT + LATE + EARLY_OUT."""

import datetime as dt

from src.app.api.attendance import service as attendance
from src.app.api.attendance.schemas import AttendanceRecord
from src.app.api.common import tenancy
from src.app.api.dashboard.schemas import (
    AdminDashboard,
    DayPoint,
    DepartmentAttendance,
    HrDashboard,
    RecentActivity,
    Slice,
    SuperAdminDashboard,
    TopCompany,
    TrendPoint,
)
from src.core.artifacts.constants.default import ATT, COL, DASH, DASHBOARD, STATE
from src.core.lib import db, query
from src.core.utils.metering import Meter
from src.db.models.attendance import Employee
from src.db.models.company import SubCompany
from src.db.models.device import Device
from src.dependencies.auth import Caller


def _color(index: int) -> str:
    return DASH.PALETTE[index % len(DASH.PALETTE)]


async def super_admin(caller: Caller) -> SuperAdminDashboard:
    m = Meter(DASHBOARD.METER_SUPER_ADMIN)
    try:
        totals = await db.fetch_one(DASHBOARD.SQL_SUPER_ADMIN_TOTALS, {}, name=DASHBOARD.METER_SUPER_ADMIN)
        statuses = await db.fetch_all(DASHBOARD.SQL_DEVICE_STATUS_COUNTS, {}, name=DASHBOARD.METER_SUPER_ADMIN)
        trend = await db.fetch_all(
            DASHBOARD.SQL_COMPANY_TREND, dict(months=DASHBOARD.TREND_MONTHS), name=DASHBOARD.METER_SUPER_ADMIN
        )
        top = await db.fetch_all(DASHBOARD.SQL_TOP_COMPANIES, {}, name=DASHBOARD.METER_SUPER_ADMIN)
        recent = await db.fetch_all(DASHBOARD.SQL_RECENT_ACTIVITY, {}, name=DASHBOARD.METER_SUPER_ADMIN)
        return SuperAdminDashboard(
            total_companies=totals[COL.TOTAL_COMPANIES],
            active_companies=totals[COL.ACTIVE_COMPANIES],
            total_sub_companies=totals[COL.TOTAL_SUB_COMPANIES],
            total_employees=totals[COL.TOTAL_EMPLOYEES],
            total_users=totals[COL.TOTAL_USERS],
            total_devices=totals[COL.TOTAL_DEVICES],
            online_devices=totals[COL.ONLINE_DEVICES],
            offline_devices=totals[COL.OFFLINE_DEVICES],
            company_trend=[TrendPoint(month=r[COL.MONTH], companies=r[COL.COMPANIES]) for r in trend],
            device_status=[
                Slice(
                    name=r[COL.NAME],
                    value=r[COL.VALUE],
                    color=DASHBOARD.DEVICE_STATUS_COLORS.get(r[COL.NAME], DASHBOARD.DEFAULT_COLOR),
                )
                for r in statuses
            ],
            top_companies=[
                TopCompany(
                    id=r[COL.ID], name=r[COL.NAME], employees=r[COL.EMPLOYEES], sub_companies=r[COL.SUB_COMPANIES]
                )
                for r in top
            ],
            recent_activity=[RecentActivity(**{k: r[k] for k in RecentActivity.model_fields}) for r in recent],
        )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _week(
    caller: Caller, conds: list[query.Cond | None]
) -> tuple[dt.date, list[Employee], list[AttendanceRecord]]:
    """Active employees in scope and their records for the last 7 days, today included."""
    m = Meter(DASH.METER_ATTENDANCE)
    try:
        employees = await query.fetch_all(
            Employee,
            [*conds, query.eq(COL.STATUS, STATE.ACTIVE)],
            order_by=[(COL.EMPLOYEE_CODE, False)],
        )
        sub = await query.fetch_one(SubCompany, [query.eq(COL.ID, employees[0].sub_company_id)]) if employees else None
        today = attendance.today_of(sub)
        records = await attendance.build_range(employees, today - dt.timedelta(days=ATT.TREND_DAYS - 1), today)
        return today, employees, records
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def _trend(records: list[AttendanceRecord], today: dt.date) -> list[DayPoint]:
    """Present / absent / late per day for the last 7 days. Pure, no I/O."""
    points: list[DayPoint] = []
    for offset in range(ATT.TREND_DAYS - 1, -1, -1):
        day = today - dt.timedelta(days=offset)
        rows = [r for r in records if r.date == day]
        points.append(
            DayPoint(
                date=day.strftime(ATT.WEEKDAY_SHORT_FORMAT),
                present=sum(r.status in ATT.ATTENDED for r in rows),
                absent=sum(r.status == ATT.ABSENT for r in rows),
                late=sum(r.status == ATT.LATE for r in rows),
            )
        )
    return points


def _by_department(
    employees: list[Employee], todays: list[AttendanceRecord]
) -> tuple[list[Slice], list[DepartmentAttendance]]:
    """Headcount slices and attended-today per department. Pure, no I/O."""
    names = sorted({e.department or DASH.NO_DEPARTMENT for e in employees})
    slices = [
        Slice(name=n, value=sum((e.department or DASH.NO_DEPARTMENT) == n for e in employees), color=_color(i))
        for i, n in enumerate(names)
    ]
    attended = [
        DepartmentAttendance(
            dept=n,
            present=sum(r.status in ATT.ATTENDED and (r.department or DASH.NO_DEPARTMENT) == n for r in todays),
            total=sum((e.department or DASH.NO_DEPARTMENT) == n for e in employees),
        )
        for n in names
    ]
    return slices, attended


async def admin(caller: Caller, sub_company_id: str | None) -> AdminDashboard:
    m = Meter(DASHBOARD.METER_ADMIN)
    try:
        conds = tenancy.scope_conds(caller, sub_company_id=sub_company_id)
        today, employees, records = await _week(caller, conds)
        todays = [r for r in records if r.date == today]
        slices, by_dept = _by_department(employees, todays)
        sub_conds = [query.eq(COL.COMPANY_ID, caller.company_id), query.eq_if(COL.ID, sub_company_id)]
        device_conds = [query.eq(COL.COMPANY_ID, caller.company_id), query.eq_if(COL.SUB_COMPANY_ID, sub_company_id)]
        return AdminDashboard(
            total_employees=len(employees),
            present_today=sum(r.status in ATT.ATTENDED for r in todays),
            absent_today=sum(r.status == ATT.ABSENT for r in todays),
            late_today=sum(r.status == ATT.LATE for r in todays),
            total_sub_companies=await query.count(SubCompany, sub_conds),
            total_devices=await query.count(Device, device_conds),
            attendance_trend=_trend(records, today),
            department_distribution=slices,
            department_attendance=by_dept,
        )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def hr(caller: Caller) -> HrDashboard:
    m = Meter(DASHBOARD.METER_HR)
    try:
        today, employees, records = await _week(caller, tenancy.scope_conds(caller))
        todays = [r for r in records if r.date == today]
        stats = attendance.stats_of(todays)
        _, by_dept = _by_department(employees, todays)
        recent = sorted(
            (r for r in todays if r.first_punch_in), key=lambda r: r.last_punch_out or r.first_punch_in, reverse=True
        )
        return HrDashboard(
            total_employees=len(employees),
            present_today=stats.present,
            absent_today=stats.absent,
            late_today=stats.late,
            early_out=stats.early_out,
            missing_punch=stats.missing_punch,
            on_leave=stats.on_leave,
            holiday=stats.holiday,
            weekly_attendance=_trend(records, today),
            department_attendance=by_dept,
            recent_attendance=recent[: DASH.RECENT_LIMIT],
        )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
