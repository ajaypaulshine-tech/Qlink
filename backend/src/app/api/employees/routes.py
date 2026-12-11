"""Employees (spec 5.4)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from src.app.api.companies.schemas import StatusIn
from src.app.api.employees import service
from src.app.api.employees.schemas import EmployeeIn, EmployeeListParams, EmployeePatch, ShiftIn
from src.core.artifacts.constants.default import EMPLOYEES, SETUP
from src.core.utils.metering import Meter
from src.db.models._base import Page
from src.db.models.attendance import Employee
from src.dependencies.auth import CurrentUser, require_roles

router = APIRouter(tags=[EMPLOYEES.TAG])

_VIEW = Depends(require_roles(*SETUP.ROLES_VIEW))
_MANAGE = Depends(require_roles(*SETUP.ROLES_MANAGE))


@router.get(EMPLOYEES.PREFIX + EMPLOYEES.LIST_PATH, dependencies=[_VIEW])
async def list_employees(caller: CurrentUser, params: Annotated[EmployeeListParams, Query()]) -> Page[Employee]:
    m = Meter(EMPLOYEES.METER_LIST)
    try:
        return await service.list_employees(caller, params)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(EMPLOYEES.PICKER_PATH, dependencies=[_VIEW])
async def list_for_sub_company(sub_company_id: str, caller: CurrentUser) -> list[Employee]:
    m = Meter(EMPLOYEES.METER_LIST_FOR_SUB_COMPANY)
    try:
        return await service.list_for_sub_company(caller, sub_company_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(EMPLOYEES.PREFIX + EMPLOYEES.ITEM_PATH, dependencies=[_VIEW])
async def get_employee(employee_id: str, caller: CurrentUser) -> Employee:
    m = Meter(EMPLOYEES.METER_GET)
    try:
        return await service.get_employee(caller, employee_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(EMPLOYEES.PREFIX + EMPLOYEES.LIST_PATH, dependencies=[_MANAGE], status_code=status.HTTP_201_CREATED)
async def create_employee(body: EmployeeIn, caller: CurrentUser) -> Employee:
    m = Meter(EMPLOYEES.METER_CREATE)
    try:
        return await service.create_employee(caller, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.patch(EMPLOYEES.PREFIX + EMPLOYEES.ITEM_PATH, dependencies=[_MANAGE])
async def update_employee(employee_id: str, body: EmployeePatch, caller: CurrentUser) -> Employee:
    m = Meter(EMPLOYEES.METER_UPDATE)
    try:
        return await service.update_employee(caller, employee_id, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.patch(EMPLOYEES.PREFIX + EMPLOYEES.STATUS_PATH, dependencies=[_MANAGE])
async def set_employee_status(employee_id: str, body: StatusIn, caller: CurrentUser) -> Employee:
    m = Meter(EMPLOYEES.METER_SET_STATUS)
    try:
        return await service.set_status(caller, employee_id, body.status)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.put(EMPLOYEES.PREFIX + EMPLOYEES.SHIFT_PATH, dependencies=[_MANAGE])
async def set_employee_shift(employee_id: str, body: ShiftIn, caller: CurrentUser) -> Employee:
    m = Meter(EMPLOYEES.METER_SET_SHIFT)
    try:
        return await service.set_shift(caller, employee_id, body.shift_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
