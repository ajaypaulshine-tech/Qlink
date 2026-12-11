"""Devices (spec 4.4, 4.5). Super Admin manages; an Admin reads devices allocated to their company."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from src.app.api.devices import service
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
from src.core.artifacts.constants.default import DEVICES, ROLE
from src.core.utils.metering import Meter
from src.db.models._base import Page
from src.db.models.device import Device, DeviceAllocation
from src.dependencies.auth import CurrentUser, require_roles

router = APIRouter(prefix=DEVICES.PREFIX, tags=[DEVICES.TAG])

_READERS = Depends(require_roles(ROLE.SUPER_ADMIN, ROLE.SUPER_ADMIN_VIEWER, ROLE.ADMIN))
_PLATFORM_READERS = Depends(require_roles(*ROLE.PLATFORM))
_SUPER_ADMIN = Depends(require_roles(ROLE.SUPER_ADMIN))


@router.get(DEVICES.LIST_PATH, dependencies=[_READERS])
async def list_devices(caller: CurrentUser, params: Annotated[DeviceListParams, Query()]) -> Page[Device]:
    m = Meter(DEVICES.METER_LIST)
    try:
        return await service.list_devices(caller, params)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(DEVICES.UNALLOCATED_PATH, dependencies=[_SUPER_ADMIN])
async def list_unallocated(caller: CurrentUser) -> list[Device]:
    m = Meter(DEVICES.METER_UNALLOCATED)
    try:
        return await service.list_unallocated(caller)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(DEVICES.ALLOCATIONS_PATH, dependencies=[_PLATFORM_READERS])
async def list_all_allocations(caller: CurrentUser, device_id: str | None = None) -> list[DeviceAllocation]:
    m = Meter(DEVICES.METER_ALLOCATIONS)
    try:
        return await service.list_allocations(caller, device_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(DEVICES.LIST_PATH, dependencies=[_SUPER_ADMIN], status_code=status.HTTP_201_CREATED)
async def create_device(body: DeviceIn, caller: CurrentUser) -> RegisteredDevice:
    m = Meter(DEVICES.METER_CREATE)
    try:
        return await service.create_device(caller, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(DEVICES.ITEM_PATH, dependencies=[_READERS])
async def get_device(device_id: str, caller: CurrentUser) -> Device:
    m = Meter(DEVICES.METER_GET)
    try:
        return await service.get_device(caller, device_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.patch(DEVICES.ITEM_PATH, dependencies=[_SUPER_ADMIN])
async def update_device(device_id: str, body: DevicePatch, caller: CurrentUser) -> Device:
    m = Meter(DEVICES.METER_UPDATE)
    try:
        return await service.update_device(caller, device_id, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(DEVICES.ALLOCATE_PATH, dependencies=[_SUPER_ADMIN])
async def allocate(device_id: str, body: AllocateIn, caller: CurrentUser) -> Device:
    m = Meter(DEVICES.METER_ALLOCATE)
    try:
        return await service.allocate(caller, device_id, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(DEVICES.DEALLOCATE_PATH, dependencies=[_SUPER_ADMIN])
async def deallocate(device_id: str, caller: CurrentUser, body: DeallocateIn | None = None) -> Device:
    m = Meter(DEVICES.METER_DEALLOCATE)
    try:
        return await service.deallocate(caller, device_id, body or DeallocateIn())
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(DEVICES.DEVICE_ALLOCATIONS_PATH, dependencies=[_READERS])
async def device_allocations(device_id: str, caller: CurrentUser) -> list[DeviceAllocation]:
    m = Meter(DEVICES.METER_ALLOCATIONS)
    try:
        return await service.list_allocations(caller, device_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(DEVICES.STATS_PATH, dependencies=[_READERS])
async def device_stats(device_id: str, caller: CurrentUser) -> DeviceStats:
    m = Meter(DEVICES.METER_STATS)
    try:
        return await service.stats(caller, device_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(DEVICES.PUNCH_LOGS_PATH, dependencies=[_READERS])
async def device_punch_logs(
    device_id: str, caller: CurrentUser, params: Annotated[PunchLogParams, Query()]
) -> Page[DevicePunchLog]:
    m = Meter(DEVICES.METER_PUNCH_LOGS)
    try:
        return await service.punch_logs(caller, device_id, params)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
