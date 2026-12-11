"""Shifts (spec 5.2)."""

from fastapi import APIRouter, Depends, Response, status

from src.app.api.companies.schemas import StatusIn
from src.app.api.shifts import service
from src.app.api.shifts.schemas import ShiftIn, ShiftPatch
from src.core.artifacts.constants.default import SETUP, SHIFTS
from src.core.utils.metering import Meter
from src.db.models.attendance import Shift
from src.dependencies.auth import CurrentUser, require_roles

router = APIRouter(prefix=SHIFTS.PREFIX, tags=[SHIFTS.TAG])

_VIEW = Depends(require_roles(*SETUP.ROLES_VIEW))
_MANAGE = Depends(require_roles(*SETUP.ROLES_MANAGE))


@router.get(SHIFTS.LIST_PATH, dependencies=[_VIEW])
async def list_shifts(
    caller: CurrentUser, sub_company_id: str | None = None, company_id: str | None = None
) -> list[Shift]:
    m = Meter(SHIFTS.METER_LIST)
    try:
        return await service.list_shifts(caller, sub_company_id, company_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(SHIFTS.ITEM_PATH, dependencies=[_VIEW])
async def get_shift(shift_id: str, caller: CurrentUser) -> Shift:
    m = Meter(SHIFTS.METER_GET)
    try:
        return await service.get_shift(caller, shift_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(SHIFTS.LIST_PATH, dependencies=[_MANAGE], status_code=status.HTTP_201_CREATED)
async def create_shift(body: ShiftIn, caller: CurrentUser) -> Shift:
    m = Meter(SHIFTS.METER_CREATE)
    try:
        return await service.create_shift(caller, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.patch(SHIFTS.ITEM_PATH, dependencies=[_MANAGE])
async def update_shift(shift_id: str, body: ShiftPatch, caller: CurrentUser) -> Shift:
    m = Meter(SHIFTS.METER_UPDATE)
    try:
        return await service.update_shift(caller, shift_id, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.patch(SHIFTS.STATUS_PATH, dependencies=[_MANAGE])
async def set_shift_status(shift_id: str, body: StatusIn, caller: CurrentUser) -> Shift:
    m = Meter(SHIFTS.METER_SET_STATUS)
    try:
        return await service.set_status(caller, shift_id, body.status)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.delete(SHIFTS.ITEM_PATH, dependencies=[_MANAGE], status_code=status.HTTP_204_NO_CONTENT)
async def delete_shift(shift_id: str, caller: CurrentUser) -> Response:
    m = Meter(SHIFTS.METER_DELETE)
    try:
        await service.delete_shift(caller, shift_id)
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
