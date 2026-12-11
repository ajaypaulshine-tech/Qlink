"""Sub companies (spec 4.2). The employee picker `/sub-companies/{id}/employees` lives with employees."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from src.app.api.companies.schemas import StatusIn
from src.app.api.sub_companies import service
from src.app.api.sub_companies.schemas import SubCompanyIn, SubCompanyListParams, SubCompanyPatch
from src.core.artifacts.constants.default import COMPANIES, ROLE, SUB_COMPANIES
from src.core.utils.metering import Meter
from src.db.models._base import Page
from src.db.models.company import SubCompany
from src.dependencies.auth import CurrentUser, require_roles

router = APIRouter(prefix=SUB_COMPANIES.PREFIX, tags=[SUB_COMPANIES.TAG])
company_router = APIRouter(tags=[SUB_COMPANIES.TAG])

_ADMIN_OR_PLATFORM = Depends(require_roles(ROLE.SUPER_ADMIN, ROLE.SUPER_ADMIN_VIEWER, ROLE.ADMIN))
_SUPER_ADMIN = Depends(require_roles(ROLE.SUPER_ADMIN))


@router.get(SUB_COMPANIES.LIST_PATH, dependencies=[_ADMIN_OR_PLATFORM])
async def list_sub_companies(caller: CurrentUser, params: Annotated[SubCompanyListParams, Query()]) -> Page[SubCompany]:
    m = Meter(SUB_COMPANIES.METER_LIST)
    try:
        return await service.list_sub_companies(caller, params)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@company_router.get(COMPANIES.PREFIX + COMPANIES.SUB_COMPANIES_PATH, dependencies=[_ADMIN_OR_PLATFORM])
async def list_for_company(company_id: str, caller: CurrentUser) -> list[SubCompany]:
    m = Meter(SUB_COMPANIES.METER_LIST_FOR_COMPANY)
    try:
        return await service.list_for_company(caller, company_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(SUB_COMPANIES.ITEM_PATH)
async def get_sub_company(sub_company_id: str, caller: CurrentUser) -> SubCompany:
    m = Meter(SUB_COMPANIES.METER_GET)
    try:
        return await service.get_sub_company(caller, sub_company_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(SUB_COMPANIES.LIST_PATH, dependencies=[_SUPER_ADMIN], status_code=status.HTTP_201_CREATED)
async def create_sub_company(body: SubCompanyIn, caller: CurrentUser) -> SubCompany:
    m = Meter(SUB_COMPANIES.METER_CREATE)
    try:
        return await service.create_sub_company(caller, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.patch(SUB_COMPANIES.ITEM_PATH, dependencies=[_SUPER_ADMIN])
async def update_sub_company(sub_company_id: str, body: SubCompanyPatch, caller: CurrentUser) -> SubCompany:
    m = Meter(SUB_COMPANIES.METER_UPDATE)
    try:
        return await service.update_sub_company(caller, sub_company_id, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.patch(SUB_COMPANIES.STATUS_PATH, dependencies=[_SUPER_ADMIN])
async def set_sub_company_status(sub_company_id: str, body: StatusIn, caller: CurrentUser) -> SubCompany:
    m = Meter(SUB_COMPANIES.METER_SET_STATUS)
    try:
        return await service.set_status(caller, sub_company_id, body.status)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
