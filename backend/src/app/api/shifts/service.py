"""Shifts, per sub company (spec 5.2)."""

from typing import Any

from src.app.api.common import activity, changes, modules, setup, tenancy
from src.app.api.companies.service import check_status
from src.app.api.shifts.schemas import ShiftIn, ShiftPatch
from src.core.artifacts.constants.default import (
    ACTION,
    COL,
    IDS,
    MODULE_NAME,
    MODULES,
    SHIFTS,
    STATE,
)
from src.core.exceptions import BadRequestError, ConflictError
from src.core.lib import db, query
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models.attendance import Employee, Shift
from src.dependencies.auth import Caller


def minutes_of(clock: str) -> int:
    """`HH:MM` -> minutes since midnight. Pure helper, no I/O."""
    hours, minutes = clock.split(SHIFTS.CLOCK_SEPARATOR)
    return int(hours) * SHIFTS.MINUTES_PER_HOUR + int(minutes)


def derive(values: dict[str, Any]) -> dict[str, Any]:
    """`isOvernight` and `totalWorkMinutes` from the timings; also checks the break pair. Pure, no I/O."""
    start, end = minutes_of(values[COL.START_TIME]), minutes_of(values[COL.END_TIME])
    if start == end:
        raise BadRequestError(SHIFTS.MSG_SAME_TIMES)
    overnight = end < start
    span = end - start + (SHIFTS.MINUTES_PER_DAY if overnight else 0)
    break_start, break_end = values.get(COL.BREAK_START_TIME), values.get(COL.BREAK_END_TIME)
    if bool(break_start) != bool(break_end):
        raise BadRequestError(SHIFTS.MSG_BREAK_PAIR)
    if break_start:
        gap = minutes_of(break_end) - minutes_of(break_start)
        span -= gap + (SHIFTS.MINUTES_PER_DAY if gap < 0 else 0)
    return {COL.IS_OVERNIGHT: overnight, COL.TOTAL_WORK_MINUTES: max(span, 0)}


async def list_shifts(caller: Caller, sub_company_id: str | None, company_id: str | None) -> list[Shift]:
    m = Meter(SHIFTS.METER_LIST)
    try:
        conds = tenancy.scope_conds(caller, company_id=company_id, sub_company_id=sub_company_id)
        return await query.fetch_all(Shift, conds, order_by=[(COL.NAME, False)])
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def get_shift(caller: Caller, shift_id: str) -> Shift:
    m = Meter(SHIFTS.METER_GET)
    try:
        return await tenancy.get_in_scope(Shift, shift_id, caller, SHIFTS.LABEL)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def create_shift(caller: Caller, body: ShiftIn) -> Shift:
    m = Meter(SHIFTS.METER_CREATE)
    try:
        await modules.assert_feature(caller, MODULES.TIME)
        check_status(body.status)
        sub = await setup.sub_company_in_scope(caller, body.sub_company_id)
        values = body.model_dump()
        values.update(derive(values))
        await tenancy.assert_unique(
            Shift,
            COL.NAME,
            body.name,
            SHIFTS.LABEL,
            extra=[query.eq(COL.SUB_COMPANY_ID, sub.id)],
            message=SHIFTS.MSG_DUPLICATE.format(name=body.name.strip()),
        )
        shift_id = new_id(IDS.SHIFT_PREFIX)
        async with db.transaction() as tx:
            await query.insert(Shift, dict(id=shift_id, **values, company_id=sub.company_id), actor=caller.actor, tx=tx)
            await activity.record(
                caller,
                action=ACTION.CREATED,
                module=MODULE_NAME.SHIFTS,
                target=body.name,
                target_id=shift_id,
                details=SHIFTS.DETAILS.format(start=body.start_time, end=body.end_time),
                company_id=sub.company_id,
                tx=tx,
            )
        return await get_shift(caller, shift_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _assert_unused(shift: Shift, message: str) -> None:
    """409 when active employees are still on the shift."""
    m = Meter(SHIFTS.METER_ASSERT_UNUSED)
    try:
        count = await query.count(Employee, [query.eq(COL.SHIFT_ID, shift.id), query.eq(COL.STATUS, STATE.ACTIVE)])
        if count:
            raise ConflictError(message.format(name=shift.name, count=count))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def update_shift(caller: Caller, shift_id: str, body: ShiftPatch) -> Shift:
    m = Meter(SHIFTS.METER_UPDATE)
    try:
        await modules.assert_feature(caller, MODULES.TIME)
        row = await get_shift(caller, shift_id)
        sent = body.model_dump(exclude_unset=True)
        if COL.STATUS in sent and sent[COL.STATUS] is not None:
            check_status(sent[COL.STATUS])
            if sent[COL.STATUS] != STATE.ACTIVE and row.status == STATE.ACTIVE:
                await _assert_unused(row, SHIFTS.MSG_IN_USE_DEACTIVATE)
        # Nullable fields (break, minimum hours) may be cleared with an explicit null.
        clearable = {COL.BREAK_START_TIME, COL.BREAK_END_TIME, COL.MINIMUM_WORKING_HOURS}
        values = {k: v for k, v in sent.items() if v is not None or k in clearable}
        merged = {**row.model_dump(), **values}
        derived = derive(merged)
        if COL.NAME in values:
            await tenancy.assert_unique(
                Shift,
                COL.NAME,
                values[COL.NAME],
                SHIFTS.LABEL,
                exclude_id=shift_id,
                extra=[query.eq(COL.SUB_COMPANY_ID, row.sub_company_id)],
                message=SHIFTS.MSG_DUPLICATE.format(name=values[COL.NAME].strip()),
            )
        diff = changes.changed(row, {**values, **derived})
        if diff:
            shown = {k: v for k, v in diff.items() if k in values}
            async with db.transaction() as tx:
                await query.update(Shift, diff, [query.eq(COL.ID, shift_id)], actor=caller.actor, tx=tx)
                await activity.record(
                    caller,
                    action=ACTION.UPDATED,
                    module=MODULE_NAME.SHIFTS,
                    target=row.name,
                    target_id=shift_id,
                    details=changes.describe(row, shown),
                    company_id=row.company_id,
                    tx=tx,
                )
        return await get_shift(caller, shift_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def set_status(caller: Caller, shift_id: str, status: str) -> Shift:
    m = Meter(SHIFTS.METER_SET_STATUS)
    try:
        await modules.assert_feature(caller, MODULES.TIME)
        check_status(status)
        row = await get_shift(caller, shift_id)
        if row.status != status:
            if status != STATE.ACTIVE:
                await _assert_unused(row, SHIFTS.MSG_IN_USE_DEACTIVATE)
            async with db.transaction() as tx:
                await query.update(Shift, {COL.STATUS: status}, [query.eq(COL.ID, shift_id)], actor=caller.actor, tx=tx)
                await activity.record(
                    caller,
                    action=ACTION.ACTIVATED if status == STATE.ACTIVE else ACTION.DEACTIVATED,
                    module=MODULE_NAME.SHIFTS,
                    target=row.name,
                    target_id=shift_id,
                    company_id=row.company_id,
                    tx=tx,
                )
        return await get_shift(caller, shift_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def delete_shift(caller: Caller, shift_id: str) -> None:
    m = Meter(SHIFTS.METER_DELETE)
    try:
        await modules.assert_feature(caller, MODULES.TIME)
        row = await get_shift(caller, shift_id)
        await _assert_unused(row, SHIFTS.MSG_IN_USE_DELETE)
        async with db.transaction() as tx:
            await query.soft_delete(Shift, [query.eq(COL.ID, shift_id)], actor=caller.actor, tx=tx)
            await activity.record(
                caller,
                action=ACTION.DELETED,
                module=MODULE_NAME.SHIFTS,
                target=row.name,
                target_id=shift_id,
                company_id=row.company_id,
                tx=tx,
            )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
