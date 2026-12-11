"""Holidays (spec 5.3)."""

from fastapi import APIRouter, Depends, Response, status

from src.app.api.holidays import service
from src.app.api.holidays.schemas import HolidayIn, HolidayPatch
from src.core.artifacts.constants.default import HOLIDAYS, SETUP
from src.core.utils.metering import Meter
from src.db.models.attendance import Holiday
from src.dependencies.auth import CurrentUser, require_roles

router = APIRouter(prefix=HOLIDAYS.PREFIX, tags=[HOLIDAYS.TAG])

_VIEW = Depends(require_roles(*SETUP.ROLES_VIEW))
_MANAGE = Depends(require_roles(*SETUP.ROLES_MANAGE))


@router.get(HOLIDAYS.LIST_PATH, dependencies=[_VIEW])
async def list_holidays(
    caller: CurrentUser, sub_company_id: str | None = None, year: int | None = None, company_id: str | None = None
) -> list[Holiday]:
    m = Meter(HOLIDAYS.METER_LIST)
    try:
        return await service.list_holidays(caller, sub_company_id, year, company_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(HOLIDAYS.LIST_PATH, dependencies=[_MANAGE], status_code=status.HTTP_201_CREATED)
async def create_holiday(body: HolidayIn, caller: CurrentUser) -> Holiday:
    m = Meter(HOLIDAYS.METER_CREATE)
    try:
        return await service.create_holiday(caller, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.patch(HOLIDAYS.ITEM_PATH, dependencies=[_MANAGE])
async def update_holiday(holiday_id: str, body: HolidayPatch, caller: CurrentUser) -> Holiday:
    m = Meter(HOLIDAYS.METER_UPDATE)
    try:
        return await service.update_holiday(caller, holiday_id, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.delete(HOLIDAYS.ITEM_PATH, dependencies=[_MANAGE], status_code=status.HTTP_204_NO_CONTENT)
async def delete_holiday(holiday_id: str, caller: CurrentUser) -> Response:
    m = Meter(HOLIDAYS.METER_DELETE)
    try:
        await service.delete_holiday(caller, holiday_id)
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
