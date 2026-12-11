"""Departments (spec 5.1)."""

from fastapi import APIRouter, Depends, Response, status

from src.app.api.companies.schemas import StatusIn
from src.app.api.departments import service
from src.app.api.departments.schemas import DepartmentIn, DepartmentPatch
from src.core.artifacts.constants.default import DEPARTMENTS, SETUP
from src.core.utils.metering import Meter
from src.db.models.attendance import Department
from src.dependencies.auth import CurrentUser, require_roles

router = APIRouter(prefix=DEPARTMENTS.PREFIX, tags=[DEPARTMENTS.TAG])

_VIEW = Depends(require_roles(*SETUP.ROLES_VIEW))
_MANAGE = Depends(require_roles(*SETUP.ROLES_MANAGE))


@router.get(DEPARTMENTS.LIST_PATH, dependencies=[_VIEW])
async def list_departments(caller: CurrentUser, company_id: str | None = None) -> list[Department]:
    m = Meter(DEPARTMENTS.METER_LIST)
    try:
        return await service.list_departments(caller, company_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(DEPARTMENTS.ITEM_PATH, dependencies=[_VIEW])
async def get_department(department_id: str, caller: CurrentUser) -> Department:
    m = Meter(DEPARTMENTS.METER_GET)
    try:
        return await service.get_department(caller, department_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(DEPARTMENTS.LIST_PATH, dependencies=[_MANAGE], status_code=status.HTTP_201_CREATED)
async def create_department(body: DepartmentIn, caller: CurrentUser) -> Department:
    m = Meter(DEPARTMENTS.METER_CREATE)
    try:
        return await service.create_department(caller, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.patch(DEPARTMENTS.ITEM_PATH, dependencies=[_MANAGE])
async def update_department(department_id: str, body: DepartmentPatch, caller: CurrentUser) -> Department:
    m = Meter(DEPARTMENTS.METER_UPDATE)
    try:
        return await service.update_department(caller, department_id, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.patch(DEPARTMENTS.STATUS_PATH, dependencies=[_MANAGE])
async def set_department_status(department_id: str, body: StatusIn, caller: CurrentUser) -> Department:
    m = Meter(DEPARTMENTS.METER_SET_STATUS)
    try:
        return await service.set_status(caller, department_id, body.status)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.delete(DEPARTMENTS.ITEM_PATH, dependencies=[_MANAGE], status_code=status.HTTP_204_NO_CONTENT)
async def delete_department(department_id: str, caller: CurrentUser) -> Response:
    m = Meter(DEPARTMENTS.METER_DELETE)
    try:
        await service.delete_department(caller, department_id)
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
