"""Companies and their module subscription (spec 4.1, 4.6)."""

from typing import Any

from src.app.api.common import activity, changes, modules, tenancy
from src.app.api.common.schemas import ListParams
from src.app.api.companies.schemas import CompanyIn, CompanyPatch, CompanyProfilePatch, ModulesBody
from src.core.artifacts.constants.default import (
    ACTION,
    COL,
    COMPANIES,
    IDS,
    MODULE_NAME,
    MODULES,
    ROLE,
    STATE,
    TEXT,
)
from src.core.exceptions import BadRequestError, ForbiddenError
from src.core.lib import db, query
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models._base import Page
from src.db.models.company import Company, CompanyModule
from src.dependencies.auth import Caller

_STATUSES = (STATE.ACTIVE, STATE.INACTIVE)


def check_status(value: str) -> str:
    if value not in _STATUSES:
        raise BadRequestError(COMPANIES.MSG_BAD_STATUS.format(values=TEXT.COMMA_SPACE.join(_STATUSES)))
    return value


async def list_companies(caller: Caller, params: ListParams) -> Page[Company]:
    m = Meter(COMPANIES.METER_LIST)
    try:
        conds = [query.search(COMPANIES.SEARCH_COLUMNS, params.search), query.eq_if(COL.STATUS, params.status)]
        return await query.fetch_page(
            Company,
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


async def get_company(caller: Caller, company_id: str) -> Company:
    """Platform roles read any company; company users only their own (else 404)."""
    m = Meter(COMPANIES.METER_GET)
    try:
        if not caller.is_platform and company_id != caller.company_id:
            raise tenancy.not_found(COMPANIES.LABEL)
        row = await query.fetch_one(Company, [query.eq(COL.ID, company_id)])
        if row is None:
            raise tenancy.not_found(COMPANIES.LABEL)
        return row
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def create_company(caller: Caller, body: CompanyIn) -> Company:
    m = Meter(COMPANIES.METER_CREATE)
    try:
        check_status(body.status)
        await tenancy.assert_unique(Company, COL.CODE, body.code, COMPANIES.LABEL_CODE)
        company_id = new_id(IDS.COMPANY_PREFIX)
        async with db.transaction() as tx:
            await query.insert(Company, dict(id=company_id, **body.model_dump()), actor=caller.actor, tx=tx)
            await query.insert(
                CompanyModule,
                dict(id=company_id, company_id=company_id, config=modules.default_config()),
                actor=caller.actor,
                tx=tx,
            )
            await activity.record(
                caller,
                action=ACTION.CREATED,
                module=MODULE_NAME.COMPANIES,
                target=body.name,
                target_id=company_id,
                details=body.code,
                company_id=company_id,
                tx=tx,
            )
        return await get_company(caller, company_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def update_company(caller: Caller, company_id: str, body: CompanyPatch) -> Company:
    m = Meter(COMPANIES.METER_UPDATE)
    try:
        row = await get_company(caller, company_id)
        values = body.model_dump(exclude_unset=True, exclude_none=True)
        if COL.STATUS in values:
            check_status(values[COL.STATUS])
        if COL.CODE in values:
            await tenancy.assert_unique(
                Company, COL.CODE, values[COL.CODE], COMPANIES.LABEL_CODE, exclude_id=company_id
            )
        diff = changes.changed(row, values)
        if diff:
            async with db.transaction() as tx:
                await query.update(Company, diff, [query.eq(COL.ID, company_id)], actor=caller.actor, tx=tx)
                await activity.record(
                    caller,
                    action=ACTION.UPDATED,
                    module=MODULE_NAME.COMPANIES,
                    target=row.name,
                    target_id=company_id,
                    details=changes.describe(row, diff),
                    company_id=company_id,
                    tx=tx,
                )
        return await get_company(caller, company_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def update_profile(caller: Caller, company_id: str, body: CompanyProfilePatch) -> Company:
    """An Admin edits their own company's contact details; another company's id is 404 (via `get_company`)."""
    m = Meter(COMPANIES.METER_UPDATE_PROFILE)
    try:
        return await update_company(caller, company_id, CompanyPatch(**body.model_dump(exclude_unset=True)))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def set_status(caller: Caller, company_id: str, status: str) -> Company:
    m = Meter(COMPANIES.METER_SET_STATUS)
    try:
        check_status(status)
        row = await get_company(caller, company_id)
        if row.status != status:
            async with db.transaction() as tx:
                await query.update(
                    Company, {COL.STATUS: status}, [query.eq(COL.ID, company_id)], actor=caller.actor, tx=tx
                )
                await activity.record(
                    caller,
                    action=ACTION.ACTIVATED if status == STATE.ACTIVE else ACTION.DEACTIVATED,
                    module=MODULE_NAME.COMPANIES,
                    target=row.name,
                    target_id=company_id,
                    company_id=company_id,
                    tx=tx,
                )
        return await get_company(caller, company_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Module subscription ─────────────────────────────────────────────────────


async def get_modules(caller: Caller, company_id: str) -> dict[str, Any]:
    """Platform roles: any company. Company users: their own (else 404)."""
    m = Meter(COMPANIES.METER_GET_MODULES)
    try:
        await get_company(caller, company_id)
        if caller.role == ROLE.HR and company_id != caller.company_id:
            raise tenancy.not_found(COMPANIES.LABEL)
        return await modules.load_config(company_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def _validated(body: ModulesBody) -> dict[str, Any]:
    """The submitted subscription, rejecting unknown feature keys."""
    submitted = body.model_dump(exclude_none=True)
    for module, entry in submitted.items():
        for feature in entry.get(MODULES.KEY_FEATURES) or {}:
            if feature not in MODULES.FEATURES[module]:
                raise BadRequestError(COMPANIES.MSG_UNKNOWN_FEATURE.format(feature=feature))
    return submitted


def _describe_modules(before: dict[str, Any], after: dict[str, Any]) -> str:
    """`Requests off · Devices off` -- every switch that changed."""
    parts: list[str] = []
    for module in MODULES.KEYS:
        if before[module][MODULES.KEY_ENABLED] != after[module][MODULES.KEY_ENABLED]:
            template = (
                COMPANIES.ACTIVITY_MODULE_ON if after[module][MODULES.KEY_ENABLED] else COMPANIES.ACTIVITY_MODULE_OFF
            )
            parts.append(template.format(label=MODULES.LABELS[module]))
        for feature in MODULES.FEATURES[module]:
            was, now = modules.is_on(before, feature), modules.is_on(after, feature)
            if was != now and after[module][MODULES.KEY_ENABLED] and before[module][MODULES.KEY_ENABLED]:
                template = COMPANIES.ACTIVITY_MODULE_ON if now else COMPANIES.ACTIVITY_MODULE_OFF
                parts.append(template.format(label=MODULES.LABELS[feature]))
    return COMPANIES.ACTIVITY_SEPARATOR.join(parts) or COMPANIES.ACTIVITY_NOTHING


async def set_modules(caller: Caller, company_id: str, body: ModulesBody) -> dict[str, Any]:
    m = Meter(COMPANIES.METER_SET_MODULES)
    try:
        if caller.role != ROLE.SUPER_ADMIN:
            raise ForbiddenError(COMPANIES.MSG_ONLY_SUPER_ADMIN_MODULES)
        company = await get_company(caller, company_id)
        submitted = _validated(body)
        before = await modules.load_config(company_id)
        merged: dict[str, Any] = {**before, **submitted}
        after = modules.normalise(merged)
        async with db.transaction() as tx:
            existing = await query.fetch_one(CompanyModule, [query.eq(COL.COMPANY_ID, company_id)], tx=tx)
            if existing is None:
                await query.insert(
                    CompanyModule, dict(id=company_id, company_id=company_id, config=after), actor=caller.actor, tx=tx
                )
            else:
                await query.update(
                    CompanyModule,
                    {COL.CONFIG: after},
                    [query.eq(COL.COMPANY_ID, company_id)],
                    actor=caller.actor,
                    tx=tx,
                )
            await activity.record(
                caller,
                action=ACTION.UPDATED,
                module=MODULE_NAME.COMPANIES,
                target=COMPANIES.ACTIVITY_MODULES_TARGET.format(company=company.name),
                target_id=company_id,
                details=_describe_modules(before, after),
                company_id=company_id,
                tx=tx,
            )
        return after
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
