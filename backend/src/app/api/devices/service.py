"""Devices and their allocations to sub companies (spec 4.4, 4.5).

A device belongs to the platform and is allocated to one sub company at a time. Online / offline is derived by the
`ATT_DEVICE_V` view from the last heartbeat (D9), so nothing has to flip a flag every five minutes.
"""

import datetime as dt

from src.app.api.attendance.service import today_of
from src.app.api.common import activity, changes, tenancy
from src.app.api.devices.schemas import (
    AllocateIn,
    DeallocateIn,
    DeviceIn,
    DeviceListParams,
    DevicePatch,
    DevicePunchLog,
    DeviceStats,
    PunchLogParams,
    RegisteredDevice,
)
from src.core.artifacts.constants.default import (
    ACTION,
    COL,
    DEVICES,
    IDS,
    MODULE_NAME,
    ROLE,
    STATE,
    TEXT,
)
from src.core.exceptions import BadRequestError, ConflictError
from src.core.lib import db, query
from src.core.lib.security import hash_device_secret, new_device_secret
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models._base import Page
from src.db.models.company import Company, SubCompany
from src.db.models.device import Device, DeviceAllocation, Punch
from src.dependencies.auth import Caller


def _scope(caller: Caller) -> list[query.Cond | None]:
    """Platform roles: every device. Admin: devices allocated to their company. HR: none."""
    if caller.role == ROLE.ADMIN:
        return [query.eq(COL.COMPANY_ID, caller.company_id)]
    return []


async def list_devices(caller: Caller, params: DeviceListParams) -> Page[Device]:
    m = Meter(DEVICES.METER_LIST)
    try:
        conds = [
            *_scope(caller),
            query.eq_if(COL.COMPANY_ID, params.company_id),
            query.eq_if(COL.SUB_COMPANY_ID, params.sub_company_id),
            query.eq_if(COL.STATUS, params.status),
            query.search(DEVICES.SEARCH_COLUMNS, params.search),
        ]
        return await query.fetch_page(
            Device,
            conds,
            sort_by=params.sort_by,
            sort_dir=params.sort_dir,
            default_sort=COL.NAME,
            page=params.page,
            page_size=params.page_size,
        )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def list_unallocated(caller: Caller) -> list[Device]:
    m = Meter(DEVICES.METER_UNALLOCATED)
    try:
        return await query.fetch_all(Device, [query.eq(COL.STATUS, DEVICES.UNALLOCATED)], order_by=[(COL.NAME, False)])
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def get_device(caller: Caller, device_id: str) -> Device:
    m = Meter(DEVICES.METER_GET)
    try:
        return await tenancy.get_in_scope(Device, device_id, caller, DEVICES.LABEL, conds=_scope(caller))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _assert_unique_identity(values: dict[str, str], *, exclude_id: str | None = None) -> None:
    for column in (COL.DEVICE_ID, COL.SERIAL_NUMBER, COL.MAC_ADDRESS):
        if column in values:
            await tenancy.assert_unique(
                Device,
                column,
                values[column],
                DEVICES.LABEL,
                exclude_id=exclude_id,
                message=DEVICES.MSG_DUPLICATE.format(field=column.replace(TEXT.UNDERSCORE, TEXT.SPACE)),
            )


async def create_device(caller: Caller, body: DeviceIn) -> RegisteredDevice:
    m = Meter(DEVICES.METER_CREATE)
    try:
        values = body.model_dump()
        await _assert_unique_identity(values)
        secret = new_device_secret()
        device_id = new_id(IDS.DEVICE_PREFIX)
        async with db.transaction() as tx:
            await query.insert(
                Device,
                dict(id=device_id, status=DEVICES.UNALLOCATED, secret_hash=hash_device_secret(secret), **values),
                actor=caller.actor,
                tx=tx,
            )
            await activity.record(
                caller,
                action=ACTION.CREATED,
                module=MODULE_NAME.DEVICES,
                target=body.name,
                target_id=device_id,
                details=body.serial_number,
                company_id=None,
                tx=tx,
            )
        device = await get_device(caller, device_id)
        return RegisteredDevice(**device.model_dump(), secret=secret)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def update_device(caller: Caller, device_id: str, body: DevicePatch) -> Device:
    m = Meter(DEVICES.METER_UPDATE)
    try:
        row = await get_device(caller, device_id)
        values = body.model_dump(exclude_unset=True, exclude_none=True)
        if COL.STATUS in values:
            if values[COL.STATUS] not in DEVICES.SETTABLE_STATUSES:
                raise BadRequestError(DEVICES.MSG_BAD_STATUS)
            if values[COL.STATUS] == DEVICES.ONLINE and row.status == DEVICES.UNALLOCATED:
                raise BadRequestError(DEVICES.MSG_NOT_ALLOCATED)
        await _assert_unique_identity(values, exclude_id=device_id)
        diff = changes.changed(row, values)
        if diff:
            async with db.transaction() as tx:
                await query.update(Device, diff, [query.eq(COL.ID, device_id)], actor=caller.actor, tx=tx)
                await activity.record(
                    caller,
                    action=ACTION.UPDATED,
                    module=MODULE_NAME.DEVICES,
                    target=row.name,
                    target_id=device_id,
                    details=changes.describe(row, diff),
                    company_id=row.company_id,
                    tx=tx,
                )
        return await get_device(caller, device_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def allocate(caller: Caller, device_id: str, body: AllocateIn) -> Device:
    m = Meter(DEVICES.METER_ALLOCATE)
    try:
        row = await get_device(caller, device_id)
        company = await query.fetch_one(Company, [query.eq(COL.ID, body.company_id)])
        if company is None or company.status != STATE.ACTIVE:
            raise BadRequestError(DEVICES.MSG_COMPANY_INACTIVE)
        sub = await query.fetch_one(SubCompany, [query.eq(COL.ID, body.sub_company_id)])
        if sub is None or sub.status != STATE.ACTIVE:
            raise BadRequestError(DEVICES.MSG_SUB_COMPANY_INACTIVE)
        if sub.company_id != company.id:
            raise BadRequestError(DEVICES.MSG_SUB_COMPANY_MISMATCH)
        if row.sub_company_id == sub.id:
            raise ConflictError(DEVICES.MSG_ALREADY_ALLOCATED)
        now = dt.datetime.now(dt.UTC)
        async with db.transaction() as tx:
            await _close_active(caller, device_id, DEVICES.REALLOCATED_REASON, now, tx)
            await query.insert(
                DeviceAllocation,
                dict(
                    id=new_id(IDS.ALLOCATION_PREFIX),
                    device_id=device_id,
                    company_id=company.id,
                    sub_company_id=sub.id,
                    allocated_by=caller.name,
                    allocated_at=now,
                    is_active=True,
                    notes=body.notes,
                ),
                actor=caller.actor,
                tx=tx,
            )
            fields = {COL.COMPANY_ID: company.id, COL.SUB_COMPANY_ID: sub.id, COL.ALLOCATED_AT: now}
            if row.status == DEVICES.UNALLOCATED:
                fields[COL.STATUS] = DEVICES.ONLINE
            await query.update(Device, fields, [query.eq(COL.ID, device_id)], actor=caller.actor, tx=tx)
            await activity.record(
                caller,
                action=ACTION.ALLOCATED,
                module=MODULE_NAME.DEVICES,
                target=row.name,
                target_id=device_id,
                details=DEVICES.ACTIVITY_ALLOCATED.format(company=company.name, sub=sub.name),
                company_id=company.id,
                tx=tx,
            )
        return await get_device(caller, device_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _close_active(caller: Caller, device_id: str, reason: str | None, now: dt.datetime, tx: query.Runner) -> None:
    """End the device's active allocation, if it has one (history is kept)."""
    await query.update(
        DeviceAllocation,
        {
            COL.IS_ACTIVE: False,
            COL.DEALLOCATED_AT: now,
            COL.DEALLOCATED_BY: caller.name,
            COL.DEALLOCATION_REASON: reason,
        },
        [query.eq(COL.DEVICE_ID, device_id), query.eq(COL.IS_ACTIVE, True)],
        actor=caller.actor,
        tx=tx,
    )


async def deallocate(caller: Caller, device_id: str, body: DeallocateIn) -> Device:
    m = Meter(DEVICES.METER_DEALLOCATE)
    try:
        row = await get_device(caller, device_id)
        if row.sub_company_id is None:
            raise ConflictError(DEVICES.MSG_NOT_ALLOCATED)
        async with db.transaction() as tx:
            await _close_active(caller, device_id, body.reason, dt.datetime.now(dt.UTC), tx)
            await query.update(
                Device,
                {
                    COL.COMPANY_ID: None,
                    COL.SUB_COMPANY_ID: None,
                    COL.ALLOCATED_AT: None,
                    COL.STATUS: DEVICES.UNALLOCATED,
                },
                [query.eq(COL.ID, device_id)],
                actor=caller.actor,
                tx=tx,
            )
            await activity.record(
                caller,
                action=ACTION.DEALLOCATED,
                module=MODULE_NAME.DEVICES,
                target=row.name,
                target_id=device_id,
                details=body.reason,
                company_id=row.company_id,
                tx=tx,
            )
        return await get_device(caller, device_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def list_allocations(caller: Caller, device_id: str | None) -> list[DeviceAllocation]:
    """Allocation history, newest first. An Admin sees only allocations to their own company."""
    m = Meter(DEVICES.METER_ALLOCATIONS)
    try:
        if device_id:
            await get_device(caller, device_id)
        conds = [*_scope(caller), query.eq_if(COL.DEVICE_ID, device_id)]
        return await query.fetch_all(DeviceAllocation, conds, order_by=[(COL.ALLOCATED_AT, True)])
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def stats(caller: Caller, device_id: str) -> DeviceStats:
    m = Meter(DEVICES.METER_STATS)
    try:
        device = await get_device(caller, device_id)
        sub = (
            await query.fetch_one(SubCompany, [query.eq(COL.ID, device.sub_company_id)])
            if device.sub_company_id
            else None
        )
        today = today_of(sub)
        start = dt.datetime.combine(today, dt.time.min)
        binds = dict(
            device_id=device_id,
            today_start=start,
            tomorrow_start=start + dt.timedelta(days=1),
            week_start=start - dt.timedelta(days=DEVICES.WEEK_DAYS),
            company_id=caller.company_id if caller.role == ROLE.ADMIN else None,
        )
        row = await db.fetch_one(DEVICES.SQL_STATS, binds, name=DEVICES.METER_STATS)
        return DeviceStats(
            punches_today=row[COL.PUNCHES_TODAY],
            punches_last7_days=row[COL.PUNCHES_LAST7_DAYS],
            unique_employees_today=row[COL.UNIQUE_EMPLOYEES_TODAY],
            last_punch=row[COL.LAST_PUNCH],
        )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def punch_logs(caller: Caller, device_id: str, params: PunchLogParams) -> Page[DevicePunchLog]:
    """Punches one device recorded (manual entries never appear here). An Admin sees only their company's."""
    m = Meter(DEVICES.METER_PUNCH_LOGS)
    try:
        await get_device(caller, device_id)
        conds = [
            query.eq(COL.DEVICE_ID, device_id),
            query.eq(COL.APPLIED, True),
            query.eq_if(COL.COMPANY_ID, caller.company_id if caller.role == ROLE.ADMIN else None),
            query.gte_if(COL.PUNCH_TIME, _midnight(params.start_date)),
            query.lt_if(COL.PUNCH_TIME, _midnight(params.end_date, dt.timedelta(days=1))),
            query.search(DEVICES.LOG_SEARCH_COLUMNS, params.search),
        ]
        page = await query.fetch_page(
            Punch,
            conds,
            sort_by=params.sort_by,
            sort_dir=params.sort_dir,
            default_sort=DEVICES.SORT_PUNCH_TIME,
            default_desc=True,
            page=params.page,
            page_size=params.page_size,
        )
        return Page[DevicePunchLog](
            data=[DevicePunchLog.model_validate(row, from_attributes=True) for row in page.data],
            total=page.total,
            page=page.page,
            page_size=page.page_size,
            total_pages=page.total_pages,
        )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def _midnight(day: dt.date | None, offset: dt.timedelta = dt.timedelta(0)) -> dt.datetime | None:
    """Local midnight of `day` plus `offset`, or None. Pure, no I/O."""
    return None if day is None else dt.datetime.combine(day, dt.time.min) + offset
