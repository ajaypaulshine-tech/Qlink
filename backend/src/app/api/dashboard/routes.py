"""Dashboards (spec 4.8)."""

from fastapi import APIRouter, Depends

from src.app.api.dashboard import service
from src.app.api.dashboard.schemas import AdminDashboard, HrDashboard, SuperAdminDashboard
from src.core.artifacts.constants.default import DASHBOARD, ROLE
from src.core.utils.metering import Meter
from src.dependencies.auth import CurrentUser, require_roles

router = APIRouter(prefix=DASHBOARD.PREFIX, tags=[DASHBOARD.TAG])


@router.get(DASHBOARD.SUPER_ADMIN_PATH, dependencies=[Depends(require_roles(*ROLE.PLATFORM))])
async def super_admin(caller: CurrentUser) -> SuperAdminDashboard:
    m = Meter(DASHBOARD.METER_SUPER_ADMIN)
    try:
        return await service.super_admin(caller)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(DASHBOARD.ADMIN_PATH, dependencies=[Depends(require_roles(ROLE.ADMIN))])
async def admin(caller: CurrentUser, sub_company_id: str | None = None) -> AdminDashboard:
    m = Meter(DASHBOARD.METER_ADMIN)
    try:
        return await service.admin(caller, sub_company_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(DASHBOARD.HR_PATH, dependencies=[Depends(require_roles(ROLE.HR))])
async def hr(caller: CurrentUser) -> HrDashboard:
    m = Meter(DASHBOARD.METER_HR)
    try:
        return await service.hr(caller)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
