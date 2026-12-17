"""Admin / HR / read-only Super Admin accounts (spec 4.3).

Who may create whom: Super Admin -> Super Admin (Read-only), Admin, HR. Admin -> HR of their own company.
HR and viewers create nobody. Users are never moved between companies; they are deactivated instead.
"""

from src.app.api.common import activity, changes, tenancy
from src.app.api.companies.service import check_status
from src.app.api.users.schemas import ProfilePatch, UserIn, UserListParams, UserPatch
from src.core.artifacts.constants.default import (
    ACTION,
    COL,
    IDS,
    MODULE_NAME,
    ROLE,
    STATE,
    USERS,
)
from src.core.exceptions import BadRequestError, ForbiddenError
from src.core.lib import db, query
from src.core.lib.security import hash_password
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models._base import Page
from src.db.models.company import Company, SubCompany, User
from src.dependencies.auth import Caller


def _scope(caller: Caller) -> list[query.Cond | None]:
    """Super Admin: everyone. Viewer: everyone, read-only. Admin: their company's HR and Accountants.

    Everyone else: only themselves.
    """
    if caller.role == ROLE.ADMIN:
        return [query.eq(COL.COMPANY_ID, caller.company_id), query.in_(COL.ROLE, USERS.ADMIN_MANAGED_ROLES)]
    if not caller.is_platform:
        return [query.eq(COL.ID, caller.user_id)]
    return []


async def list_users(caller: Caller, params: UserListParams) -> Page[User]:
    m = Meter(USERS.METER_LIST)
    try:
        conds = [
            *_scope(caller),
            query.eq_if(COL.ROLE, params.role),
            query.eq_if(COL.COMPANY_ID, params.company_id),
            query.eq_if(COL.SUB_COMPANY_ID, params.sub_company_id),
            query.eq_if(COL.STATUS, params.status),
            query.search(USERS.SEARCH_COLUMNS, params.search),
        ]
        return await query.fetch_page(
            User,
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


async def get_user(caller: Caller, user_id: str) -> User:
    m = Meter(USERS.METER_GET)
    try:
        row = await query.fetch_one(User, [query.eq(COL.ID, user_id), *_scope(caller)])
        if row is None:
            raise tenancy.not_found(USERS.LABEL)
        return row
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _check_creatable(caller: Caller, body: UserIn) -> tuple[Company, SubCompany | None]:
    """Role rules and the organisation the new user belongs to."""
    if body.role not in USERS.CREATABLE_ROLES:
        raise BadRequestError(USERS.MSG_ROLE_NOT_CREATABLE)
    if caller.role == ROLE.ADMIN and body.role not in USERS.ADMIN_MANAGED_ROLES:
        raise ForbiddenError(USERS.MSG_ADMIN_HR_ONLY)
    if caller.role not in (ROLE.SUPER_ADMIN, ROLE.ADMIN):
        raise ForbiddenError(USERS.MSG_CANNOT_MANAGE)
    check_status(body.status)
    if body.role == ROLE.SUPER_ADMIN_VIEWER:
        return None, None  # type: ignore[return-value]
    company_id = caller.company_id if caller.role == ROLE.ADMIN else body.company_id
    if not company_id:
        raise BadRequestError(USERS.MSG_COMPANY_REQUIRED)
    company = await query.fetch_one(Company, [query.eq(COL.ID, company_id)])
    if company is None or company.status != STATE.ACTIVE:
        raise BadRequestError(USERS.MSG_COMPANY_INACTIVE)
    sub: SubCompany | None = None
    if body.role == ROLE.HR:
        if not body.sub_company_id:
            raise BadRequestError(USERS.MSG_SUB_COMPANY_REQUIRED)
        sub = await query.fetch_one(SubCompany, [query.eq(COL.ID, body.sub_company_id)])
        if sub is None or sub.company_id != company_id:
            raise BadRequestError(USERS.MSG_SUB_COMPANY_MISMATCH)
    return company, sub


async def create_user(caller: Caller, body: UserIn) -> User:
    m = Meter(USERS.METER_CREATE)
    try:
        company, sub = await _check_creatable(caller, body)
        await tenancy.assert_unique(User, COL.EMAIL, body.email, USERS.LABEL, message=USERS.MSG_DUPLICATE_EMAIL)
        await tenancy.assert_unique(
            User, COL.USERNAME, body.username, USERS.LABEL, message=USERS.MSG_DUPLICATE_USERNAME
        )
        user_id = new_id(IDS.USER_PREFIX)
        values = body.model_dump(exclude={COL.PASSWORD, COL.COMPANY_ID, COL.SUB_COMPANY_ID})
        values.update(
            id=user_id,
            email=body.email.strip(),
            password_hash=hash_password(body.password),
            company_id=company.id if company else None,
            sub_company_id=sub.id if sub else None,
        )
        async with db.transaction() as tx:
            await query.insert(User, values, actor=caller.actor, tx=tx)
            await activity.record(
                caller,
                action=ACTION.CREATED,
                module=MODULE_NAME.USERS,
                target=USERS.ACTIVITY_TARGET.format(
                    name=USERS.FULL_NAME.format(first=body.first_name, last=body.last_name), role=body.role
                ),
                target_id=user_id,
                details=body.email,
                company_id=company.id if company else None,
                tx=tx,
            )
        return await get_user(caller, user_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def update_user(caller: Caller, user_id: str, body: UserPatch) -> User:
    m = Meter(USERS.METER_UPDATE)
    try:
        row = await get_user(caller, user_id)
        values = body.model_dump(exclude_unset=True, exclude_none=True)
        password = values.pop(COL.PASSWORD, None)
        if password and row.id == caller.user_id:
            # Resetting someone else's password needs no old one; your own goes through change password.
            raise ForbiddenError(USERS.MSG_OWN_PASSWORD)
        if COL.STATUS in values:
            check_status(values[COL.STATUS])
        if COL.EMAIL in values:
            await tenancy.assert_unique(
                User, COL.EMAIL, values[COL.EMAIL], USERS.LABEL, exclude_id=user_id, message=USERS.MSG_DUPLICATE_EMAIL
            )
        if COL.USERNAME in values:
            await tenancy.assert_unique(
                User, COL.USERNAME, values[COL.USERNAME], USERS.LABEL, exclude_id=user_id,
                message=USERS.MSG_DUPLICATE_USERNAME,
            )  # fmt: skip
        diff = changes.changed(row, values)
        stored = dict(diff)
        if password:
            stored[COL.PASSWORD_HASH] = hash_password(password)
        if stored:
            details = changes.describe(row, diff) if diff else USERS.ACTIVITY_PASSWORD_RESET
            if password and diff:
                details = USERS.ACTIVITY_WITH_PASSWORD.format(details=details)
            async with db.transaction() as tx:
                await query.update(User, stored, [query.eq(COL.ID, user_id)], actor=caller.actor, tx=tx)
                await activity.record(
                    caller,
                    action=ACTION.UPDATED,
                    module=MODULE_NAME.USERS,
                    target=USERS.ACTIVITY_TARGET.format(name=row.full_name, role=row.role),
                    target_id=user_id,
                    details=details,
                    company_id=row.company_id,
                    tx=tx,
                )
        return await get_user(caller, user_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def get_profile(caller: Caller) -> User:
    """The signed-in user's own record. Needs no role: everyone may read and edit their own profile."""
    m = Meter(USERS.METER_PROFILE)
    try:
        row = await query.fetch_one(User, [query.eq(COL.ID, caller.user_id)])
        if row is None:
            raise tenancy.not_found(USERS.LABEL)
        return row
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def update_profile(caller: Caller, body: ProfilePatch) -> User:
    m = Meter(USERS.METER_PROFILE_UPDATE)
    try:
        row = await get_profile(caller)
        values = body.model_dump(exclude_unset=True, exclude_none=True)
        diff = changes.changed(row, values)
        if diff:
            async with db.transaction() as tx:
                await query.update(User, dict(diff), [query.eq(COL.ID, caller.user_id)], actor=caller.actor, tx=tx)
                await activity.record(
                    caller,
                    action=ACTION.UPDATED,
                    module=MODULE_NAME.USERS,
                    target=USERS.ACTIVITY_OWN_PROFILE,
                    target_id=caller.user_id,
                    details=changes.describe(row, diff),
                    company_id=row.company_id,
                    tx=tx,
                )
        return await get_profile(caller)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def set_status(caller: Caller, user_id: str, status: str) -> User:
    m = Meter(USERS.METER_SET_STATUS)
    try:
        check_status(status)
        row = await get_user(caller, user_id)
        if row.id == caller.user_id and status != STATE.ACTIVE:
            raise ForbiddenError(USERS.MSG_CANNOT_DEACTIVATE_SELF)
        if row.status != status:
            async with db.transaction() as tx:
                await query.update(User, {COL.STATUS: status}, [query.eq(COL.ID, user_id)], actor=caller.actor, tx=tx)
                await activity.record(
                    caller,
                    action=ACTION.ACTIVATED if status == STATE.ACTIVE else ACTION.DEACTIVATED,
                    module=MODULE_NAME.USERS,
                    target=USERS.ACTIVITY_TARGET.format(name=row.full_name, role=row.role),
                    target_id=user_id,
                    company_id=row.company_id,
                    tx=tx,
                )
        return await get_user(caller, user_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
