"""Companies (spec 4.1) and their module subscription (spec 4.6)."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, status

from src.app.api.common.schemas import ListParams
from src.app.api.companies import service
from src.app.api.companies.schemas import CompanyIn, CompanyPatch, CompanyProfilePatch, ModulesBody, StatusIn
from src.core.artifacts.constants.default import COMPANIES, ROLE
from src.core.utils.metering import Meter
from src.db.models._base import Page
from src.db.models.company import Company
from src.dependencies.auth import CurrentUser, require_roles

router = APIRouter(prefix=COMPANIES.PREFIX, tags=[COMPANIES.TAG])
platform_router = APIRouter(tags=[COMPANIES.TAG])

_PLATFORM = Depends(require_roles(*ROLE.PLATFORM))
_SUPER_ADMIN = Depends(require_roles(ROLE.SUPER_ADMIN))
_ADMIN_OR_PLATFORM = Depends(require_roles(ROLE.SUPER_ADMIN, ROLE.SUPER_ADMIN_VIEWER, ROLE.ADMIN))
_ADMIN_OR_SUPER_ADMIN = Depends(require_roles(ROLE.SUPER_ADMIN, ROLE.ADMIN))


@router.get(COMPANIES.LIST_PATH, dependencies=[_PLATFORM])
async def list_companies(caller: CurrentUser, params: Annotated[ListParams, Query()]) -> Page[Company]:
    m = Meter(COMPANIES.METER_LIST)
    try:
        return await service.list_companies(caller, params)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(COMPANIES.ITEM_PATH, dependencies=[_ADMIN_OR_PLATFORM])
async def get_company(company_id: str, caller: CurrentUser) -> Company:
    m = Meter(COMPANIES.METER_GET)
    try:
        return await service.get_company(caller, company_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(COMPANIES.LIST_PATH, dependencies=[_SUPER_ADMIN], status_code=status.HTTP_201_CREATED)
async def create_company(body: CompanyIn, caller: CurrentUser) -> Company:
    m = Meter(COMPANIES.METER_CREATE)
    try:
        return await service.create_company(caller, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.patch(COMPANIES.ITEM_PATH, dependencies=[_SUPER_ADMIN])
async def update_company(company_id: str, body: CompanyPatch, caller: CurrentUser) -> Company:
    m = Meter(COMPANIES.METER_UPDATE)
    try:
        return await service.update_company(caller, company_id, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.patch(COMPANIES.PROFILE_PATH, dependencies=[_ADMIN_OR_SUPER_ADMIN])
async def update_company_profile(company_id: str, body: CompanyProfilePatch, caller: CurrentUser) -> Company:
    m = Meter(COMPANIES.METER_UPDATE_PROFILE)
    try:
        return await service.update_profile(caller, company_id, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.patch(COMPANIES.STATUS_PATH, dependencies=[_SUPER_ADMIN])
async def set_company_status(company_id: str, body: StatusIn, caller: CurrentUser) -> Company:
    m = Meter(COMPANIES.METER_SET_STATUS)
    try:
        return await service.set_status(caller, company_id, body.status)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@platform_router.get(COMPANIES.MODULES_PATH)
async def get_modules(company_id: str, caller: CurrentUser) -> dict[str, Any]:
    m = Meter(COMPANIES.METER_GET_MODULES)
    try:
        return await service.get_modules(caller, company_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@platform_router.put(COMPANIES.MODULES_PATH, dependencies=[_SUPER_ADMIN])
async def set_modules(company_id: str, body: ModulesBody, caller: CurrentUser) -> dict[str, Any]:
    m = Meter(COMPANIES.METER_SET_MODULES)
    try:
        return await service.set_modules(caller, company_id, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
