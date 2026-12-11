"""Holidays, per sub company (spec 5.3). Only ACTIVE holidays affect attendance."""

import datetime as dt

from src.app.api.common import activity, changes, modules, setup, tenancy
from src.app.api.companies.service import check_status
from src.app.api.holidays.schemas import HolidayIn, HolidayPatch
from src.core.artifacts.constants.default import (
    ACTION,
    COL,
    ERRORS,
    HOLIDAYS,
    IDS,
    MODULE_NAME,
    MODULES,
)
from src.core.exceptions import ConflictError
from src.core.lib import db, query
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models.attendance import Holiday
from src.dependencies.auth import Caller


async def _assert_free_date(sub_company_id: str, day: dt.date, *, exclude_id: str | None = None) -> None:
    """409 DUPLICATE when the sub company already has a holiday on `day`."""
    m = Meter(HOLIDAYS.METER_ASSERT_FREE)
    try:
        conds = [query.eq(COL.SUB_COMPANY_ID, sub_company_id), query.eq(COL.DATE, day)]
        if exclude_id:
            conds.append(query.ne(COL.ID, exclude_id))
        if await query.exists(Holiday, conds):
            raise ConflictError(HOLIDAYS.MSG_DUPLICATE.format(date=day.isoformat()), code=ERRORS.CODE_DUPLICATE)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def list_holidays(
    caller: Caller, sub_company_id: str | None, year: int | None, company_id: str | None
) -> list[Holiday]:
    m = Meter(HOLIDAYS.METER_LIST)
    try:
        conds = [
            *tenancy.scope_conds(caller, company_id=company_id, sub_company_id=sub_company_id),
            query.eq_if(COL.YEAR, year),
        ]
        return await query.fetch_all(Holiday, conds, order_by=[(COL.DATE, False)])
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def get_holiday(caller: Caller, holiday_id: str) -> Holiday:
    m = Meter(HOLIDAYS.METER_GET)
    try:
        return await tenancy.get_in_scope(Holiday, holiday_id, caller, HOLIDAYS.LABEL)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def create_holiday(caller: Caller, body: HolidayIn) -> Holiday:
    m = Meter(HOLIDAYS.METER_CREATE)
    try:
        await modules.assert_feature(caller, MODULES.TIME)
        check_status(body.status)
        sub = await setup.sub_company_in_scope(caller, body.sub_company_id)
        await _assert_free_date(sub.id, body.date)
        holiday_id = new_id(IDS.HOLIDAY_PREFIX)
        values = dict(
            id=holiday_id,
            name=body.name,
            holiday_date=body.date,
            description=body.description,
            status=body.status,
            company_id=sub.company_id,
            sub_company_id=sub.id,
        )
        async with db.transaction() as tx:
            await query.insert(Holiday, values, actor=caller.actor, tx=tx)
            await activity.record(
                caller,
                action=ACTION.CREATED,
                module=MODULE_NAME.HOLIDAYS,
                target=body.name,
                target_id=holiday_id,
                details=HOLIDAYS.ACTIVITY_DETAILS.format(date=body.date.isoformat()),
                company_id=sub.company_id,
                tx=tx,
            )
        return await get_holiday(caller, holiday_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def update_holiday(caller: Caller, holiday_id: str, body: HolidayPatch) -> Holiday:
    m = Meter(HOLIDAYS.METER_UPDATE)
    try:
        await modules.assert_feature(caller, MODULES.TIME)
        row = await get_holiday(caller, holiday_id)
        values = body.model_dump(exclude_unset=True, exclude_none=True)
        if COL.STATUS in values:
            check_status(values[COL.STATUS])
        if COL.DATE in values:
            await _assert_free_date(row.sub_company_id, values[COL.DATE], exclude_id=holiday_id)
        diff = changes.changed(row, values)
        if diff:
            stored = {(COL.HOLIDAY_DATE if k == COL.DATE else k): v for k, v in diff.items()}
            async with db.transaction() as tx:
                await query.update(Holiday, stored, [query.eq(COL.ID, holiday_id)], actor=caller.actor, tx=tx)
                await activity.record(
                    caller,
                    action=ACTION.UPDATED,
                    module=MODULE_NAME.HOLIDAYS,
                    target=row.name,
                    target_id=holiday_id,
                    details=changes.describe(row, diff),
                    company_id=row.company_id,
                    tx=tx,
                )
        return await get_holiday(caller, holiday_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def delete_holiday(caller: Caller, holiday_id: str) -> None:
    m = Meter(HOLIDAYS.METER_DELETE)
    try:
        await modules.assert_feature(caller, MODULES.TIME)
        row = await get_holiday(caller, holiday_id)
        async with db.transaction() as tx:
            await query.soft_delete(Holiday, [query.eq(COL.ID, holiday_id)], actor=caller.actor, tx=tx)
            await activity.record(
                caller,
                action=ACTION.DELETED,
                module=MODULE_NAME.HOLIDAYS,
                target=row.name,
                target_id=holiday_id,
                details=HOLIDAYS.ACTIVITY_DETAILS.format(date=row.date.isoformat()),
                company_id=row.company_id,
                tx=tx,
            )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
