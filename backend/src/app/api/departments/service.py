"""Departments: company-wide, shared by every sub company (spec 5.1)."""

from src.app.api.common import activity, changes, modules, setup, tenancy
from src.app.api.companies.service import check_status
from src.app.api.departments.schemas import DepartmentIn, DepartmentPatch
from src.core.artifacts.constants.default import (
    ACTION,
    COL,
    DEPARTMENTS,
    IDS,
    MODULE_NAME,
    MODULES,
    STATE,
)
from src.core.exceptions import ConflictError
from src.core.lib import db, query
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models.attendance import Department, Employee
from src.dependencies.auth import Caller


async def list_departments(caller: Caller, company_id: str | None) -> list[Department]:
    m = Meter(DEPARTMENTS.METER_LIST)
    try:
        conds = tenancy.scope_conds(caller, sub_company_column=None, company_id=company_id)
        return await query.fetch_all(Department, conds, order_by=[(COL.NAME, False)])
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def get_department(caller: Caller, department_id: str) -> Department:
    m = Meter(DEPARTMENTS.METER_GET)
    try:
        return await tenancy.get_in_scope(
            Department,
            department_id,
            caller,
            DEPARTMENTS.LABEL,
            conds=tenancy.scope_conds(caller, sub_company_column=None),
        )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def create_department(caller: Caller, body: DepartmentIn) -> Department:
    m = Meter(DEPARTMENTS.METER_CREATE)
    try:
        await modules.assert_any_feature(caller, MODULES.ORGANISATION)
        check_status(body.status)
        company_id = await setup.company_for(caller, body.company_id)
        await tenancy.assert_unique(
            Department,
            COL.NAME,
            body.name,
            DEPARTMENTS.LABEL,
            extra=[query.eq(COL.COMPANY_ID, company_id)],
            message=DEPARTMENTS.MSG_DUPLICATE.format(name=body.name.strip()),
        )
        department_id = new_id(IDS.DEPARTMENT_PREFIX)
        values = body.model_dump(exclude={COL.COMPANY_ID})
        async with db.transaction() as tx:
            await query.insert(
                Department, dict(id=department_id, company_id=company_id, **values), actor=caller.actor, tx=tx
            )
            await activity.record(
                caller,
                action=ACTION.CREATED,
                module=MODULE_NAME.CONFIGURATION,
                target=body.name,
                target_id=department_id,
                details=DEPARTMENTS.LABEL,
                company_id=company_id,
                tx=tx,
            )
        return await get_department(caller, department_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def update_department(caller: Caller, department_id: str, body: DepartmentPatch) -> Department:
    m = Meter(DEPARTMENTS.METER_UPDATE)
    try:
        await modules.assert_any_feature(caller, MODULES.ORGANISATION)
        row = await get_department(caller, department_id)
        values = body.model_dump(exclude_unset=True, exclude_none=True)
        if COL.STATUS in values:
            check_status(values[COL.STATUS])
        if COL.NAME in values:
            await tenancy.assert_unique(
                Department,
                COL.NAME,
                values[COL.NAME],
                DEPARTMENTS.LABEL,
                exclude_id=department_id,
                extra=[query.eq(COL.COMPANY_ID, row.company_id)],
                message=DEPARTMENTS.MSG_DUPLICATE.format(name=values[COL.NAME].strip()),
            )
        diff = changes.changed(row, values)
        if diff:
            async with db.transaction() as tx:
                await query.update(Department, diff, [query.eq(COL.ID, department_id)], actor=caller.actor, tx=tx)
                await activity.record(
                    caller,
                    action=ACTION.UPDATED,
                    module=MODULE_NAME.CONFIGURATION,
                    target=row.name,
                    target_id=department_id,
                    details=changes.describe(row, diff),
                    company_id=row.company_id,
                    tx=tx,
                )
        return await get_department(caller, department_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def set_status(caller: Caller, department_id: str, status: str) -> Department:
    m = Meter(DEPARTMENTS.METER_SET_STATUS)
    try:
        await modules.assert_any_feature(caller, MODULES.ORGANISATION)
        check_status(status)
        row = await get_department(caller, department_id)
        if row.status != status:
            async with db.transaction() as tx:
                await query.update(
                    Department, {COL.STATUS: status}, [query.eq(COL.ID, department_id)], actor=caller.actor, tx=tx
                )
                await activity.record(
                    caller,
                    action=ACTION.ACTIVATED if status == STATE.ACTIVE else ACTION.DEACTIVATED,
                    module=MODULE_NAME.CONFIGURATION,
                    target=row.name,
                    target_id=department_id,
                    company_id=row.company_id,
                    tx=tx,
                )
        return await get_department(caller, department_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def delete_department(caller: Caller, department_id: str) -> None:
    m = Meter(DEPARTMENTS.METER_DELETE)
    try:
        await modules.assert_any_feature(caller, MODULES.ORGANISATION)
        row = await get_department(caller, department_id)
        members = await query.count(Employee, [query.eq(COL.DEPARTMENT_ID, department_id)])
        if members:
            raise ConflictError(DEPARTMENTS.MSG_IN_USE.format(name=row.name, count=members))
        async with db.transaction() as tx:
            await query.soft_delete(Department, [query.eq(COL.ID, department_id)], actor=caller.actor, tx=tx)
            await activity.record(
                caller,
                action=ACTION.DELETED,
                module=MODULE_NAME.CONFIGURATION,
                target=row.name,
                target_id=department_id,
                details=DEPARTMENTS.LABEL,
                company_id=row.company_id,
                tx=tx,
            )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
