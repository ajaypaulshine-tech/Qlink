"""Sub companies (spec 4.2)."""

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from src.app.api.common import activity, changes, tenancy
from src.app.api.companies.service import check_status
from src.app.api.sub_companies.schemas import SubCompanyIn, SubCompanyListParams, SubCompanyPatch
from src.core.artifacts.constants.default import (
    ACTION,
    COL,
    IDS,
    MODULE_NAME,
    ROLE,
    STATE,
    SUB_COMPANIES,
    WEEKDAY,
)
from src.core.exceptions import BadRequestError, ConflictError
from src.core.lib import db, query
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models._base import Page
from src.db.models.company import Company, SubCompany
from src.dependencies.auth import Caller


def check_timezone(name: str) -> str:
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise BadRequestError(SUB_COMPANIES.MSG_BAD_TIMEZONE.format(timezone=name)) from exc
    return name


def check_working_days(days: list[str]) -> list[str]:
    if not days or any(day not in WEEKDAY.ORDERED for day in days):
        raise BadRequestError(WEEKDAY.MSG_INVALID)
    # Stored in calendar order, without duplicates.
    return [day for day in WEEKDAY.ORDERED if day in days]


def _scope(caller: Caller) -> list[query.Cond | None]:
    """Platform roles: all. Admin: their company. HR: only their own sub company."""
    if caller.role == ROLE.ADMIN:
        return [query.eq(COL.COMPANY_ID, caller.company_id)]
    if caller.role == ROLE.HR:
        return [query.eq(COL.ID, caller.sub_company_id)]
    return []


async def list_sub_companies(caller: Caller, params: SubCompanyListParams) -> Page[SubCompany]:
    m = Meter(SUB_COMPANIES.METER_LIST)
    try:
        conds = [
            *_scope(caller),
            query.eq_if(COL.COMPANY_ID, params.company_id),
            query.search(SUB_COMPANIES.SEARCH_COLUMNS, params.search),
            query.eq_if(COL.STATUS, params.status),
        ]
        return await query.fetch_page(
            SubCompany,
            conds,
            sort_by=params.sort_by,
            sort_dir=params.sort_dir,
            default_sort=COL.NAME,
            page=params.page,
            page_size=params.page_size,
        )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def list_for_company(caller: Caller, company_id: str) -> list[SubCompany]:
    """Array for selectors: the active-or-not sub companies of one company, by name."""
    m = Meter(SUB_COMPANIES.METER_LIST_FOR_COMPANY)
    try:
        conds = [*_scope(caller), query.eq(COL.COMPANY_ID, company_id)]
        return await query.fetch_all(SubCompany, conds, order_by=[(COL.NAME, False)])
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def get_sub_company(caller: Caller, sub_company_id: str) -> SubCompany:
    m = Meter(SUB_COMPANIES.METER_GET)
    try:
        row = await query.fetch_one(SubCompany, [query.eq(COL.ID, sub_company_id), *_scope(caller)])
        if row is None:
            raise tenancy.not_found(SUB_COMPANIES.LABEL)
        return row
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def create_sub_company(caller: Caller, body: SubCompanyIn) -> SubCompany:
    m = Meter(SUB_COMPANIES.METER_CREATE)
    try:
        check_status(body.status)
        check_timezone(body.timezone)
        days = check_working_days(body.working_days)
        company = await query.fetch_one(Company, [query.eq(COL.ID, body.company_id)])
        if company is None or company.status != STATE.ACTIVE:
            raise BadRequestError(SUB_COMPANIES.MSG_COMPANY_INACTIVE)
        await tenancy.assert_unique(SubCompany, COL.CODE, body.code, SUB_COMPANIES.LABEL_CODE)
        sub_company_id = new_id(IDS.SUB_COMPANY_PREFIX)
        values = {**body.model_dump(), COL.WORKING_DAYS: days}
        async with db.transaction() as tx:
            await query.insert(SubCompany, dict(id=sub_company_id, **values), actor=caller.actor, tx=tx)
            await activity.record(
                caller,
                action=ACTION.CREATED,
                module=MODULE_NAME.SUB_COMPANIES,
                target=body.name,
                target_id=sub_company_id,
                details=company.name,
                company_id=body.company_id,
                tx=tx,
            )
        return await get_sub_company(caller, sub_company_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def update_sub_company(caller: Caller, sub_company_id: str, body: SubCompanyPatch) -> SubCompany:
    m = Meter(SUB_COMPANIES.METER_UPDATE)
    try:
        row = await get_sub_company(caller, sub_company_id)
        values = body.model_dump(exclude_unset=True, exclude_none=True)
        if values.get(COL.COMPANY_ID, row.company_id) != row.company_id:
            raise ConflictError(SUB_COMPANIES.MSG_CANNOT_MOVE)
        values.pop(COL.COMPANY_ID, None)
        if COL.STATUS in values:
            check_status(values[COL.STATUS])
        if COL.TIMEZONE in values:
            check_timezone(values[COL.TIMEZONE])
        if COL.WORKING_DAYS in values:
            values[COL.WORKING_DAYS] = check_working_days(values[COL.WORKING_DAYS])
        if COL.CODE in values:
            await tenancy.assert_unique(
                SubCompany, COL.CODE, values[COL.CODE], SUB_COMPANIES.LABEL_CODE, exclude_id=sub_company_id
            )
        diff = changes.changed(row, values)
        if diff:
            async with db.transaction() as tx:
                await query.update(SubCompany, diff, [query.eq(COL.ID, sub_company_id)], actor=caller.actor, tx=tx)
                await activity.record(
                    caller,
                    action=ACTION.UPDATED,
                    module=MODULE_NAME.SUB_COMPANIES,
                    target=row.name,
                    target_id=sub_company_id,
                    details=changes.describe(row, diff),
                    company_id=row.company_id,
                    tx=tx,
                )
        return await get_sub_company(caller, sub_company_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def set_status(caller: Caller, sub_company_id: str, status: str) -> SubCompany:
    m = Meter(SUB_COMPANIES.METER_SET_STATUS)
    try:
        check_status(status)
        row = await get_sub_company(caller, sub_company_id)
        if row.status != status:
            async with db.transaction() as tx:
                await query.update(
                    SubCompany, {COL.STATUS: status}, [query.eq(COL.ID, sub_company_id)], actor=caller.actor, tx=tx
                )
                await activity.record(
                    caller,
                    action=ACTION.ACTIVATED if status == STATE.ACTIVE else ACTION.DEACTIVATED,
                    module=MODULE_NAME.SUB_COMPANIES,
                    target=row.name,
                    target_id=sub_company_id,
                    company_id=row.company_id,
                    tx=tx,
                )
        return await get_sub_company(caller, sub_company_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
