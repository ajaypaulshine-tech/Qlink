"""Manual entries and leave marks (spec 6.3, 6.4). Both are inputs to the engine; the day itself is derived."""

import datetime as dt

from src.app.api.attendance import service as attendance
from src.app.api.attendance.engine import to_minute
from src.app.api.attendance.schemas import AttendanceRecord, LeaveMarkIn, ManualIn, ManualOut, ManualPair
from src.app.api.common import activity, modules, tenancy
from src.core.artifacts.constants.default import (
    ACTION,
    ATT,
    COL,
    IDS,
    MODULE_NAME,
    MODULES,
    TEXT,
)
from src.core.exceptions import BadRequestError, ConflictError, NotFoundError
from src.core.lib import db, query
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models.attendance import Employee, LeaveDay, ManualEntry
from src.db.models.company import SubCompany
from src.dependencies.auth import Caller


def _target(employee: Employee, day: dt.date) -> str:
    return ATT.ACTIVITY_TARGET.format(name=employee.full_name, code=employee.employee_code, day=day.isoformat())


def _check_day(employee: Employee, day: dt.date) -> None:
    """Not in the future (employee's own time zone is applied by the caller) and not before joining."""
    if day < employee.joining_date:
        raise BadRequestError(ATT.MSG_BEFORE_JOINING)


async def _employee_for_write(caller: Caller, employee_id: str, day: dt.date, feature: str) -> Employee:
    """The employee, after the feature, scope, future-date and joining-date checks."""
    await modules.assert_feature(caller, feature)
    employee = await tenancy.get_in_scope(Employee, employee_id, caller, ATT.LABEL)
    sub = await query.fetch_one(SubCompany, [query.eq(COL.ID, employee.sub_company_id)])
    if day > attendance.today_of(sub):
        raise BadRequestError(ATT.MSG_FUTURE)
    _check_day(employee, day)
    return employee


def clean_pairs(body: ManualIn) -> list[dict[str, str]]:
    """Validated `{punchIn, punchOut}` pairs; at least one time overall. Pure, no I/O."""
    pairs: list[dict[str, str]] = []
    for pair in body.punches:
        for clock in (pair.punch_in, pair.punch_out):
            if clock:
                try:
                    to_minute(clock)
                except ValueError as exc:
                    raise BadRequestError(ATT.MSG_BAD_CLOCK) from exc
        if pair.punch_in or pair.punch_out:
            pairs.append({ATT.KEY_PUNCH_IN: pair.punch_in, ATT.KEY_PUNCH_OUT: pair.punch_out})
    if not pairs:
        raise BadRequestError(ATT.MSG_NEED_PUNCH)
    return pairs


async def _entry(employee_id: str, day: dt.date) -> ManualEntry | None:
    return await query.fetch_one(ManualEntry, [query.eq(COL.EMPLOYEE_ID, employee_id), query.eq(COL.ENTRY_DATE, day)])


def _as_out(entry: ManualEntry) -> ManualOut:
    return ManualOut(
        employee_id=entry.employee_id,
        date=entry.entry_date,
        entries=[
            ManualPair(punch_in=p.get(ATT.KEY_PUNCH_IN, TEXT.EMPTY), punch_out=p.get(ATT.KEY_PUNCH_OUT, TEXT.EMPTY))
            for p in entry.punches
        ],
        reason=entry.reason,
        source=entry.source,
        by=entry.entered_by,
        at=entry.creation_date,
    )


async def get_manual(caller: Caller, employee_id: str, day: dt.date) -> ManualOut:
    m = Meter(ATT.METER_GET_MANUAL)
    try:
        await modules.assert_feature(caller, MODULES.TIME_ATTENDANCE)
        await tenancy.get_in_scope(Employee, employee_id, caller, ATT.LABEL)
        entry = await _entry(employee_id, day)
        if entry is None:
            raise NotFoundError(ATT.MSG_NO_MANUAL)
        return _as_out(entry)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def create_manual(caller: Caller, employee_id: str, day: dt.date, body: ManualIn) -> AttendanceRecord:
    m = Meter(ATT.METER_SAVE_MANUAL)
    try:
        employee = await _employee_for_write(caller, employee_id, day, MODULES.TIME_ATTENDANCE)
        pairs = clean_pairs(body)
        if len(body.reason.strip()) < ATT.REASON_MIN_LENGTH:
            raise BadRequestError(ATT.MSG_REASON_SHORT)
        if await _entry(employee_id, day) is not None:
            raise ConflictError(ATT.MSG_MANUAL_EXISTS)
        async with db.transaction() as tx:
            await query.insert(
                ManualEntry,
                dict(
                    id=new_id(IDS.MANUAL_PREFIX),
                    employee_id=employee_id,
                    entry_date=day,
                    punches=pairs,
                    reason=body.reason.strip(),
                    source=ATT.SOURCE_MANUAL,
                    entered_by=caller.name,
                ),
                actor=caller.actor,
                tx=tx,
            )
            # Saving a manual entry removes a DIRECT leave mark on that day.
            await query.soft_delete(
                LeaveDay,
                [
                    query.eq(COL.EMPLOYEE_ID, employee_id),
                    query.eq(COL.LEAVE_DATE, day),
                    query.eq(COL.SOURCE, ATT.LEAVE_DIRECT),
                ],
                actor=caller.actor,
                tx=tx,
            )
            await activity.record(
                caller,
                action=ACTION.CREATED,
                module=MODULE_NAME.ATTENDANCE,
                target=_target(employee, day),
                target_id=employee_id,
                details=body.reason.strip(),
                company_id=employee.company_id,
                tx=tx,
            )
        return await attendance.day_record(caller, employee_id, day)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def replace_manual(caller: Caller, employee_id: str, day: dt.date, body: ManualIn) -> AttendanceRecord:
    m = Meter(ATT.METER_SAVE_MANUAL)
    try:
        employee = await _employee_for_write(caller, employee_id, day, MODULES.TIME_ATTENDANCE)
        pairs = clean_pairs(body)
        if len(body.reason.strip()) < ATT.REASON_MIN_LENGTH:
            raise BadRequestError(ATT.MSG_REASON_SHORT)
        entry = await _entry(employee_id, day)
        if entry is None:
            raise NotFoundError(ATT.MSG_NO_MANUAL)
        async with db.transaction() as tx:
            await query.update(
                ManualEntry,
                {COL.PUNCHES: pairs, COL.REASON: body.reason.strip(), COL.ENTERED_BY: caller.name},
                [query.eq(COL.ID, entry.id)],
                actor=caller.actor,
                tx=tx,
            )
            await activity.record(
                caller,
                action=ACTION.UPDATED,
                module=MODULE_NAME.ATTENDANCE,
                target=_target(employee, day),
                target_id=employee_id,
                details=body.reason.strip(),
                company_id=employee.company_id,
                tx=tx,
            )
        return await attendance.day_record(caller, employee_id, day)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def delete_manual(caller: Caller, employee_id: str, day: dt.date) -> None:
    m = Meter(ATT.METER_DELETE_MANUAL)
    try:
        employee = await _employee_for_write(caller, employee_id, day, MODULES.TIME_ATTENDANCE)
        entry = await _entry(employee_id, day)
        if entry is None:
            raise NotFoundError(ATT.MSG_NO_MANUAL)
        async with db.transaction() as tx:
            await query.soft_delete(ManualEntry, [query.eq(COL.ID, entry.id)], actor=caller.actor, tx=tx)
            await activity.record(
                caller,
                action=ACTION.DELETED,
                module=MODULE_NAME.ATTENDANCE,
                target=_target(employee, day),
                target_id=employee_id,
                company_id=employee.company_id,
                tx=tx,
            )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def mark_leave(caller: Caller, employee_id: str, day: dt.date, body: LeaveMarkIn) -> AttendanceRecord:
    m = Meter(ATT.METER_LEAVE_MARK)
    try:
        employee = await _employee_for_write(caller, employee_id, day, MODULES.TIME_LEAVES)
        if len(body.reason.strip()) < ATT.REASON_MIN_LENGTH:
            raise BadRequestError(ATT.MSG_REASON_SHORT)
        current = await attendance.day_record(caller, employee_id, day)
        if current.status != ATT.ABSENT:
            raise ConflictError(ATT.MSG_NOT_ABSENT)
        async with db.transaction() as tx:
            await query.insert(
                LeaveDay,
                dict(
                    id=new_id(IDS.LEAVE_DAY_PREFIX),
                    employee_id=employee_id,
                    leave_date=day,
                    leave_type=body.leave_type,
                    source=ATT.LEAVE_DIRECT,
                    reason=body.reason.strip(),
                    marked_by=caller.name,
                ),
                actor=caller.actor,
                tx=tx,
            )
            await activity.record(
                caller,
                action=ACTION.APPROVED,
                module=MODULE_NAME.ATTENDANCE,
                target=_target(employee, day),
                target_id=employee_id,
                details=ATT.ACTIVITY_LEAVE.format(leave_type=body.leave_type, reason=body.reason.strip()),
                company_id=employee.company_id,
                tx=tx,
            )
        return await attendance.day_record(caller, employee_id, day)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def unmark_leave(caller: Caller, employee_id: str, day: dt.date) -> AttendanceRecord:
    m = Meter(ATT.METER_LEAVE_UNMARK)
    try:
        employee = await _employee_for_write(caller, employee_id, day, MODULES.TIME_LEAVES)
        leave = await query.fetch_one(LeaveDay, [query.eq(COL.EMPLOYEE_ID, employee_id), query.eq(COL.LEAVE_DATE, day)])
        if leave is None:
            raise NotFoundError(ATT.MSG_NO_LEAVE_MARK)
        if leave.source != ATT.LEAVE_DIRECT:
            raise ConflictError(ATT.MSG_REQUEST_LEAVE)
        async with db.transaction() as tx:
            await query.soft_delete(LeaveDay, [query.eq(COL.ID, leave.id)], actor=caller.actor, tx=tx)
            await activity.record(
                caller,
                action=ACTION.CANCELLED,
                module=MODULE_NAME.ATTENDANCE,
                target=_target(employee, day),
                target_id=employee_id,
                details=ATT.ACTIVITY_LEAVE.format(leave_type=leave.leave_type, reason=leave.reason or TEXT.EMPTY),
                company_id=employee.company_id,
                tx=tx,
            )
        return await attendance.day_record(caller, employee_id, day)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
