"""Attendance (spec 6). Read for every role; manual entries and leave marks for Admin and HR."""

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from src.app.api.attendance import manual, service
from src.app.api.attendance.schemas import AttendanceRecord, DailyOut, LeaveMarkIn, ManualIn, ManualOut
from src.core.artifacts.constants.default import ATT, SETUP
from src.core.utils.metering import Meter
from src.dependencies.auth import CurrentUser, require_roles

router = APIRouter(prefix=ATT.PREFIX, tags=[ATT.TAG])

_VIEW = Depends(require_roles(*SETUP.ROLES_VIEW))
_MANAGE = Depends(require_roles(*SETUP.ROLES_MANAGE))


@router.get(ATT.DAILY_PATH, dependencies=[_VIEW])
async def daily(
    caller: CurrentUser,
    date: Annotated[dt.date, Query()],
    sub_company_id: str | None = None,
    department: str | None = None,
    status: str | None = None,
    search: str | None = None,
) -> DailyOut:
    m = Meter(ATT.METER_DAILY)
    try:
        return await service.daily(
            caller, date, sub_company_id=sub_company_id, department=department, status=status, search=search
        )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ATT.MONTHLY_PATH, dependencies=[_VIEW])
async def monthly(
    caller: CurrentUser,
    month: Annotated[int, Query()],
    year: Annotated[int, Query()],
    sub_company_id: str | None = None,
    department: str | None = None,
    employee_id: str | None = None,
) -> list[AttendanceRecord]:
    m = Meter(ATT.METER_MONTHLY)
    try:
        return await service.monthly(
            caller, month, year, sub_company_id=sub_company_id, department=department, employee_id=employee_id
        )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ATT.EMPLOYEE_PATH, dependencies=[_VIEW])
async def employee_month(
    employee_id: str, caller: CurrentUser, month: Annotated[int, Query()], year: Annotated[int, Query()]
) -> list[AttendanceRecord]:
    m = Meter(ATT.METER_EMPLOYEE_MONTH)
    try:
        return await service.employee_month(caller, employee_id, month, year)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ATT.DAY_PATH, dependencies=[_VIEW])
async def day_record(employee_id: str, day: dt.date, caller: CurrentUser) -> AttendanceRecord:
    m = Meter(ATT.METER_DAY)
    try:
        return await service.day_record(caller, employee_id, day)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ATT.MANUAL_PATH, dependencies=[_VIEW])
async def get_manual(employee_id: str, day: dt.date, caller: CurrentUser) -> ManualOut:
    m = Meter(ATT.METER_GET_MANUAL)
    try:
        return await manual.get_manual(caller, employee_id, day)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ATT.MANUAL_PATH, dependencies=[_MANAGE], status_code=status.HTTP_201_CREATED)
async def create_manual(employee_id: str, day: dt.date, body: ManualIn, caller: CurrentUser) -> AttendanceRecord:
    m = Meter(ATT.METER_SAVE_MANUAL)
    try:
        return await manual.create_manual(caller, employee_id, day, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.put(ATT.MANUAL_PATH, dependencies=[_MANAGE])
async def replace_manual(employee_id: str, day: dt.date, body: ManualIn, caller: CurrentUser) -> AttendanceRecord:
    m = Meter(ATT.METER_SAVE_MANUAL)
    try:
        return await manual.replace_manual(caller, employee_id, day, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.delete(ATT.MANUAL_PATH, dependencies=[_MANAGE], status_code=status.HTTP_204_NO_CONTENT)
async def delete_manual(employee_id: str, day: dt.date, caller: CurrentUser) -> Response:
    m = Meter(ATT.METER_DELETE_MANUAL)
    try:
        await manual.delete_manual(caller, employee_id, day)
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ATT.LEAVE_MARK_PATH, dependencies=[_MANAGE], status_code=status.HTTP_201_CREATED)
async def mark_leave(employee_id: str, day: dt.date, body: LeaveMarkIn, caller: CurrentUser) -> AttendanceRecord:
    m = Meter(ATT.METER_LEAVE_MARK)
    try:
        return await manual.mark_leave(caller, employee_id, day, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.delete(ATT.LEAVE_MARK_PATH, dependencies=[_MANAGE])
async def unmark_leave(employee_id: str, day: dt.date, caller: CurrentUser) -> AttendanceRecord:
    m = Meter(ATT.METER_LEAVE_UNMARK)
    try:
        return await manual.unmark_leave(caller, employee_id, day)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
