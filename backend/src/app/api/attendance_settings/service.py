"""Attendance settings, one row per company (spec 5.5)."""

from src.app.api.attendance_settings.schemas import SettingsBody
from src.app.api.common import activity, changes, modules, setup
from src.core.artifacts.constants.default import (
    ACTION,
    COL,
    IDS,
    MODULE_NAME,
    MODULES,
    SETTINGS,
)
from src.core.lib import db, query
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models.attendance import AttendanceSettings
from src.dependencies.auth import Caller


async def load(company_id: str, *, tx: query.Runner = None) -> SettingsBody:
    """The company's settings, or the defaults when never saved."""
    m = Meter(SETTINGS.METER_LOAD)
    try:
        row = await query.fetch_one(AttendanceSettings, [query.eq(COL.COMPANY_ID, company_id)], tx=tx)
        if row is None:
            return SettingsBody()
        return SettingsBody.model_validate(row.model_dump(include=set(SettingsBody.model_fields)))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def get_settings(caller: Caller, company_id: str | None) -> SettingsBody:
    m = Meter(SETTINGS.METER_GET)
    try:
        return await load(await setup.company_for(caller, company_id))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def put_settings(caller: Caller, company_id: str | None, body: SettingsBody) -> SettingsBody:
    m = Meter(SETTINGS.METER_PUT)
    try:
        await modules.assert_feature(caller, MODULES.TIME)
        target = await setup.company_for(caller, company_id)
        before = await load(target)
        values = body.model_dump()
        diff = {k: v for k, v in values.items() if getattr(before, k) != v}
        async with db.transaction() as tx:
            existing = await query.fetch_one(AttendanceSettings, [query.eq(COL.COMPANY_ID, target)], tx=tx)
            if existing is None:
                await query.insert(
                    AttendanceSettings,
                    dict(id=new_id(IDS.SETTINGS_PREFIX), company_id=target, **values),
                    actor=caller.actor,
                    tx=tx,
                )
            elif diff:
                await query.update(
                    AttendanceSettings, diff, [query.eq(COL.COMPANY_ID, target)], actor=caller.actor, tx=tx
                )
            if existing is None or diff:
                await activity.record(
                    caller,
                    action=ACTION.UPDATED,
                    module=MODULE_NAME.CONFIGURATION,
                    target=SETTINGS.ACTIVITY_TARGET,
                    target_id=target,
                    details=changes.describe(before, diff or values),
                    company_id=target,
                    tx=tx,
                )
        return await load(target)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
