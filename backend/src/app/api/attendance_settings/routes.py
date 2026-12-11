"""Attendance settings (spec 5.5)."""

from fastapi import APIRouter, Depends

from src.app.api.attendance_settings import service
from src.app.api.attendance_settings.schemas import SettingsBody
from src.core.artifacts.constants.default import SETTINGS, SETUP
from src.core.utils.metering import Meter
from src.dependencies.auth import CurrentUser, require_roles

router = APIRouter(prefix=SETTINGS.PREFIX, tags=[SETTINGS.TAG])


@router.get(SETTINGS.PATH, dependencies=[Depends(require_roles(*SETUP.ROLES_VIEW))])
async def get_settings(caller: CurrentUser, company_id: str | None = None) -> SettingsBody:
    m = Meter(SETTINGS.METER_GET)
    try:
        return await service.get_settings(caller, company_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.put(SETTINGS.PATH, dependencies=[Depends(require_roles(*SETUP.ROLES_MANAGE))])
async def put_settings(body: SettingsBody, caller: CurrentUser, company_id: str | None = None) -> SettingsBody:
    m = Meter(SETTINGS.METER_PUT)
    try:
        return await service.put_settings(caller, company_id, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
