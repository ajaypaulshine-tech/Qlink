"""Employees (spec 5.4). `employeeCode` is also the identity enrolled on the punch devices."""

from src.app.api.common import activity, changes, modules, setup, tenancy
from src.app.api.companies.service import check_status
from src.app.api.employees.schemas import EmployeeIn, EmployeeListParams, EmployeePatch
from src.app.api.shifts.service import derive
from src.app.api.sub_companies.service import check_working_days
from src.core.artifacts.constants.default import (
    ACTION,
    COL,
    EMPLOYEES,
    IDS,
    MODULE_NAME,
    MODULES,
    SHIFTS,
    STATE,
    TEXT,
    WEEKDAY,
)
from src.core.exceptions import BadRequestError
from src.core.lib import db, query
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models._base import Page
from src.db.models.attendance import Department, Employee, Shift
from src.db.models.company import SubCompany
from src.dependencies.auth import Caller


def default_weekly_off(sub: SubCompany) -> list[str]:
    """The days the sub company does not work. Pure helper, no I/O."""
    return [day for day in WEEKDAY.ORDERED if day not in sub.working_days]


async def list_employees(caller: Caller, params: EmployeeListParams) -> Page[Employee]:
    m = Meter(EMPLOYEES.METER_LIST)
    try:
        conds = [
            *tenancy.scope_conds(caller, company_id=params.company_id, sub_company_id=params.sub_company_id),
            query.eq_if(COL.DEPARTMENT, params.department),
            query.eq_if(COL.SHIFT_ID, params.shift_id),
            query.eq_if(COL.STATUS, params.status),
            query.search(EMPLOYEES.SEARCH_COLUMNS, params.search),
        ]
        return await query.fetch_page(
            Employee,
            conds,
            sort_by=params.sort_by,
            sort_dir=params.sort_dir,
            default_sort=COL.FULL_NAME,
            page=params.page,
            page_size=params.page_size,
        )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def list_for_sub_company(caller: Caller, sub_company_id: str) -> list[Employee]:
    """Array for pickers."""
    m = Meter(EMPLOYEES.METER_LIST_FOR_SUB_COMPANY)
    try:
        conds = tenancy.scope_conds(caller, sub_company_id=sub_company_id)
        return await query.fetch_all(
            Employee, [*conds, query.eq(COL.SUB_COMPANY_ID, sub_company_id)], order_by=[(COL.FULL_NAME, False)]
        )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def get_employee(caller: Caller, employee_id: str) -> Employee:
    m = Meter(EMPLOYEES.METER_GET)
    try:
        return await tenancy.get_in_scope(Employee, employee_id, caller, EMPLOYEES.LABEL)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _default_shift(caller: Caller, sub: SubCompany) -> Shift:
    """For a company without the Time module, where shifts cannot be managed: the sub company's first active
    shift, or a new office-hours one."""
    m = Meter(EMPLOYEES.METER_DEFAULT_SHIFT)
    try:
        in_sub = [query.eq(COL.SUB_COMPANY_ID, sub.id), query.eq(COL.STATUS, STATE.ACTIVE)]
        existing = await query.fetch_all(Shift, in_sub, order_by=[(COL.NAME, False)])
        if existing:
            return existing[0]
        values = dict(
            name=EMPLOYEES.DEFAULT_SHIFT_NAME,
            start_time=EMPLOYEES.DEFAULT_SHIFT_START,
            end_time=EMPLOYEES.DEFAULT_SHIFT_END,
            status=STATE.ACTIVE,
            sub_company_id=sub.id,
        )
        values.update(derive(values))
        shift_id = new_id(IDS.SHIFT_PREFIX)
        async with db.transaction() as tx:
            await query.insert(Shift, dict(id=shift_id, **values, company_id=sub.company_id), actor=caller.actor, tx=tx)
            await activity.record(
                caller,
                action=ACTION.CREATED,
                module=MODULE_NAME.SHIFTS,
                target=EMPLOYEES.DEFAULT_SHIFT_NAME,
                target_id=shift_id,
                details=SHIFTS.DETAILS.format(start=EMPLOYEES.DEFAULT_SHIFT_START, end=EMPLOYEES.DEFAULT_SHIFT_END),
                company_id=sub.company_id,
                tx=tx,
            )
        return await query.fetch_one(Shift, [query.eq(COL.ID, shift_id)])
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _resolve_shift(caller: Caller, shift_id: str | None, sub: SubCompany) -> Shift:
    """The shift, which must exist, be active and belong to the sub company. Without the Time module a missing
    shift means the default one."""
    m = Meter(EMPLOYEES.METER_RESOLVE_SHIFT)
    try:
        sub_company_id = sub.id
        if not shift_id and not await modules.feature_enabled(sub.company_id, MODULES.TIME):
            return await _default_shift(caller, sub)
        if not shift_id:
            raise BadRequestError(EMPLOYEES.MSG_SELECT_SHIFT)
        shift = await query.fetch_one(Shift, [query.eq(COL.ID, shift_id)])
        if shift is None:
            raise BadRequestError(EMPLOYEES.MSG_SHIFT_NOT_FOUND)
        if shift.sub_company_id != sub_company_id:
            raise BadRequestError(EMPLOYEES.MSG_SHIFT_MISMATCH)
        if shift.status != STATE.ACTIVE:
            raise BadRequestError(EMPLOYEES.MSG_SHIFT_INACTIVE)
        return shift
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _resolve_department(company_id: str, name: str | None) -> str | None:
    """Department id from its name inside the company (blank means none)."""
    m = Meter(EMPLOYEES.METER_RESOLVE_DEPARTMENT)
    try:
        if not name or name == TEXT.EMPTY:
            return None
        row = await query.fetch_one(
            Department, [query.eq(COL.COMPANY_ID, company_id), query.eq_ci(COL.NAME, name.strip())]
        )
        if row is None:
            raise BadRequestError(EMPLOYEES.MSG_DEPARTMENT_NOT_FOUND.format(name=name))
        return row.id
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def _check_type(value: str) -> None:
    if value not in EMPLOYEES.TYPES:
        raise BadRequestError(EMPLOYEES.MSG_BAD_TYPE.format(values=TEXT.COMMA_SPACE.join(EMPLOYEES.TYPES)))


async def create_employee(caller: Caller, body: EmployeeIn) -> Employee:
    m = Meter(EMPLOYEES.METER_CREATE)
    try:
        await modules.assert_any_feature(caller, MODULES.ORGANISATION)
        check_status(body.status)
        _check_type(body.employee_type)
        sub = await setup.sub_company_in_scope(caller, body.sub_company_id)
        shift = await _resolve_shift(caller, body.shift_id, sub)
        department_id = await _resolve_department(sub.company_id, body.department)
        weekly_off = check_working_days(body.weekly_off) if body.weekly_off else default_weekly_off(sub)
        in_company = [query.eq(COL.COMPANY_ID, sub.company_id)]
        await tenancy.assert_unique(
            Employee, COL.EMPLOYEE_CODE, body.employee_code, EMPLOYEES.LABEL_CODE, extra=in_company,
            message=EMPLOYEES.MSG_DUPLICATE_CODE.format(value=body.employee_code.strip()),
        )  # fmt: skip
        await tenancy.assert_unique(
            Employee, COL.EMAIL, body.email, EMPLOYEES.LABEL_EMAIL, extra=in_company,
            message=EMPLOYEES.MSG_DUPLICATE_EMAIL.format(value=body.email.strip()),
        )  # fmt: skip
        employee_id = new_id(IDS.EMPLOYEE_PREFIX)
        values = body.model_dump(exclude={COL.DEPARTMENT, COL.SHIFT_ID, COL.WEEKLY_OFF, COL.SUB_COMPANY_ID})
        values.update(
            id=employee_id,
            company_id=sub.company_id,
            sub_company_id=sub.id,
            shift_id=shift.id,
            department_id=department_id,
            weekly_off=weekly_off,
        )
        async with db.transaction() as tx:
            await query.insert(Employee, values, actor=caller.actor, tx=tx)
            await activity.record(
                caller,
                action=ACTION.CREATED,
                module=MODULE_NAME.EMPLOYEES,
                target=EMPLOYEES.TARGET.format(code=body.employee_code, first=body.first_name, last=body.last_name),
                target_id=employee_id,
                details=sub.name,
                company_id=sub.company_id,
                tx=tx,
            )
        return await get_employee(caller, employee_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def update_employee(caller: Caller, employee_id: str, body: EmployeePatch) -> Employee:
    m = Meter(EMPLOYEES.METER_UPDATE)
    try:
        await modules.assert_any_feature(caller, MODULES.ORGANISATION)
        row = await get_employee(caller, employee_id)
        sent = body.model_dump(exclude_unset=True)
        values = {k: v for k, v in sent.items() if v is not None or k in EMPLOYEES.CLEARABLE}
        if COL.STATUS in values:
            check_status(values[COL.STATUS])
        if COL.EMPLOYEE_TYPE in values:
            _check_type(values[COL.EMPLOYEE_TYPE])
        sub_company_id = values.pop(COL.SUB_COMPANY_ID, row.sub_company_id)
        moving = sub_company_id != row.sub_company_id
        sub = await setup.sub_company_in_scope(caller, sub_company_id)
        shift_id = values.pop(COL.SHIFT_ID, row.shift_id)
        if moving or shift_id != row.shift_id:
            shift = await _resolve_shift(caller, shift_id, sub)
            values[COL.SHIFT_ID] = shift.id
        if COL.DEPARTMENT in values:
            values[COL.DEPARTMENT_ID] = await _resolve_department(row.company_id, values.pop(COL.DEPARTMENT))
        if COL.WEEKLY_OFF in values:
            values[COL.WEEKLY_OFF] = check_working_days(values[COL.WEEKLY_OFF]) if values[COL.WEEKLY_OFF] else []
        elif moving:
            values[COL.WEEKLY_OFF] = default_weekly_off(sub)
        if moving:
            values[COL.SUB_COMPANY_ID] = sub.id
            values[COL.COMPANY_ID] = sub.company_id
        in_company = [query.eq(COL.COMPANY_ID, sub.company_id)]
        if COL.EMPLOYEE_CODE in values:
            await tenancy.assert_unique(
                Employee, COL.EMPLOYEE_CODE, values[COL.EMPLOYEE_CODE], EMPLOYEES.LABEL_CODE,
                exclude_id=employee_id, extra=in_company,
                message=EMPLOYEES.MSG_DUPLICATE_CODE.format(value=values[COL.EMPLOYEE_CODE].strip()),
            )  # fmt: skip
        if COL.EMAIL in values:
            await tenancy.assert_unique(
                Employee, COL.EMAIL, values[COL.EMAIL], EMPLOYEES.LABEL_EMAIL,
                exclude_id=employee_id, extra=in_company,
                message=EMPLOYEES.MSG_DUPLICATE_EMAIL.format(value=values[COL.EMAIL].strip()),
            )  # fmt: skip
        diff = changes.changed(row, {k: v for k, v in values.items() if k != COL.DEPARTMENT_ID})
        stored = {k: v for k, v in values.items() if k == COL.DEPARTMENT_ID or k in diff}
        if COL.DEPARTMENT_ID in stored and stored[COL.DEPARTMENT_ID] == row.department_id:
            stored.pop(COL.DEPARTMENT_ID)
        if stored:
            async with db.transaction() as tx:
                await query.update(Employee, stored, [query.eq(COL.ID, employee_id)], actor=caller.actor, tx=tx)
                await activity.record(
                    caller,
                    action=ACTION.UPDATED,
                    module=MODULE_NAME.EMPLOYEES,
                    target=EMPLOYEES.TARGET.format(code=row.employee_code, first=row.first_name, last=row.last_name),
                    target_id=employee_id,
                    details=changes.describe(row, diff) if diff else EMPLOYEES.ACTIVITY_DEPARTMENT,
                    company_id=sub.company_id,
                    tx=tx,
                )
        return await get_employee(caller, employee_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def set_status(caller: Caller, employee_id: str, status: str) -> Employee:
    m = Meter(EMPLOYEES.METER_SET_STATUS)
    try:
        await modules.assert_any_feature(caller, MODULES.ORGANISATION)
        check_status(status)
        row = await get_employee(caller, employee_id)
        if row.status != status:
            async with db.transaction() as tx:
                await query.update(
                    Employee, {COL.STATUS: status}, [query.eq(COL.ID, employee_id)], actor=caller.actor, tx=tx
                )
                await activity.record(
                    caller,
                    action=ACTION.ACTIVATED if status == STATE.ACTIVE else ACTION.DEACTIVATED,
                    module=MODULE_NAME.EMPLOYEES,
                    target=EMPLOYEES.TARGET.format(code=row.employee_code, first=row.first_name, last=row.last_name),
                    target_id=employee_id,
                    company_id=row.company_id,
                    tx=tx,
                )
        return await get_employee(caller, employee_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def set_shift(caller: Caller, employee_id: str, shift_id: str) -> Employee:
    m = Meter(EMPLOYEES.METER_SET_SHIFT)
    try:
        await modules.assert_any_feature(caller, MODULES.ORGANISATION)
        row = await get_employee(caller, employee_id)
        sub = await setup.sub_company_in_scope(caller, row.sub_company_id)
        shift = await _resolve_shift(caller, shift_id, sub)
        if shift.id != row.shift_id:
            async with db.transaction() as tx:
                await query.update(
                    Employee, {COL.SHIFT_ID: shift.id}, [query.eq(COL.ID, employee_id)], actor=caller.actor, tx=tx
                )
                await activity.record(
                    caller,
                    action=ACTION.UPDATED,
                    module=MODULE_NAME.EMPLOYEES,
                    target=EMPLOYEES.TARGET.format(code=row.employee_code, first=row.first_name, last=row.last_name),
                    target_id=employee_id,
                    details=EMPLOYEES.ACTIVITY_SHIFT.format(old=row.shift_name, new=shift.name),
                    company_id=row.company_id,
                    tx=tx,
                )
        return await get_employee(caller, employee_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
