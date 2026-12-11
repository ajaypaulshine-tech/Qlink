"""Sign-in, sign-out, password change and the first-Super-Admin bootstrap (spec 3)."""

import time

from loguru import logger

from src.app.api.auth.schemas import AuthUser, ChangePasswordIn, LoginOut
from src.app.api.common import activity
from src.core.artifacts.constants.default import (
    ACTION,
    AUTH,
    COL,
    IDS,
    MODULE_NAME,
    ROLE,
    STATE,
)
from src.core.config import get_settings
from src.core.exceptions import BadRequestError, ForbiddenError, TooManyRequestsError, UnauthorizedError
from src.core.lib import db, query, redis
from src.core.lib.security import create_token, hash_password, verify_password
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models.company import Company, SubCompany, User
from src.dependencies.auth import Caller, revoked_key


def to_auth_user(user: User) -> AuthUser:
    return AuthUser(
        id=user.id,
        email=user.email,
        first_name=user.first_name,
        last_name=user.last_name,
        role=user.role,
        company_id=user.company_id,
        company_name=user.company_name,
        sub_company_id=user.sub_company_id,
        sub_company_name=user.sub_company_name,
        is_active=user.status == STATE.ACTIVE,
    )


async def _check_rate_limit(email: str, ip: str) -> None:
    """429 once this email + IP has failed `login_max_attempts` times inside the window."""
    m = Meter(AUTH.METER_RATE_LIMIT)
    try:
        key = redis.cache_key(AUTH.LOGIN_KEY, email.lower(), ip)
        if await redis.hits(key) >= get_settings().login_max_attempts:
            raise TooManyRequestsError(AUTH.MSG_TOO_MANY_ATTEMPTS)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _record_failure(email: str, ip: str) -> None:
    m = Meter(AUTH.METER_RATE_LIMIT)
    try:
        await redis.hit(redis.cache_key(AUTH.LOGIN_KEY, email.lower(), ip), get_settings().login_window_seconds)
    except Exception as exc:
        m.warn(exc)
    finally:
        m.done()


async def login(email: str, password: str, ip: str) -> LoginOut:
    m = Meter(AUTH.METER_LOGIN)
    try:
        email = email.strip()
        await _check_rate_limit(email, ip)
        row = await db.fetch_one(AUTH.SQL_GET_CREDENTIAL, dict(email=email), name=AUTH.METER_LOGIN)
        # An unknown email still costs one hash verification, so timing does not give it away.
        stored = row[COL.PASSWORD_HASH] if row else hash_password(AUTH.DUMMY_PASSWORD)
        if not verify_password(password, stored) or row is None:
            await _record_failure(email, ip)
            raise UnauthorizedError(AUTH.MSG_INVALID_CREDENTIALS)
        if row[COL.STATUS] != STATE.ACTIVE:
            raise ForbiddenError(AUTH.MSG_USER_INACTIVE)
        user = await query.fetch_one(User, [query.eq(COL.ID, row[COL.ID])])
        if user is None:
            raise UnauthorizedError(AUTH.MSG_INVALID_CREDENTIALS)
        await _check_organisation(user)
        await db.execute(AUTH.SQL_TOUCH_LAST_LOGIN, dict(id=user.id), name=AUTH.METER_LOGIN)
        token, _ = create_token(user.id)
        return LoginOut(token=token, user=to_auth_user(user))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _check_organisation(user: User) -> None:
    """403 when the user's company or sub company is inactive."""
    if user.company_id:
        company = await query.fetch_one(Company, [query.eq(COL.ID, user.company_id)])
        if company is None or company.status != STATE.ACTIVE:
            raise ForbiddenError(AUTH.MSG_ORG_INACTIVE)
    if user.sub_company_id:
        sub = await query.fetch_one(SubCompany, [query.eq(COL.ID, user.sub_company_id)])
        if sub is None or sub.status != STATE.ACTIVE:
            raise ForbiddenError(AUTH.MSG_ORG_INACTIVE)


async def me(caller: Caller) -> AuthUser:
    m = Meter(AUTH.METER_ME)
    try:
        user = await query.fetch_one(User, [query.eq(COL.ID, caller.user_id)])
        if user is None:
            raise UnauthorizedError(AUTH.MSG_NOT_AUTHENTICATED)
        return to_auth_user(user)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def logout(caller: Caller) -> None:
    """Revoke this token until it would have expired anyway."""
    m = Meter(AUTH.METER_LOGOUT)
    try:
        remaining = max(caller.token_exp - int(time.time()), 1)
        await redis.cache_set(revoked_key(caller.token_jti), True, remaining)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def change_password(caller: Caller, body: ChangePasswordIn) -> None:
    m = Meter(AUTH.METER_CHANGE_PASSWORD)
    try:
        row = await db.fetch_one(AUTH.SQL_GET_PASSWORD_HASH, dict(id=caller.user_id), name=AUTH.METER_CHANGE_PASSWORD)
        if row is None or not verify_password(body.current_password, row[COL.PASSWORD_HASH]):
            raise BadRequestError(AUTH.MSG_WRONG_CURRENT_PASSWORD)
        if body.new_password == body.current_password:
            raise BadRequestError(AUTH.MSG_SAME_PASSWORD)
        async with db.transaction() as tx:
            await tx.execute(
                AUTH.SQL_SET_PASSWORD,
                dict(hash=hash_password(body.new_password), actor=caller.actor, id=caller.user_id),
                name=AUTH.METER_CHANGE_PASSWORD,
            )
            await activity.record(
                caller,
                action=ACTION.UPDATED,
                module=MODULE_NAME.USERS,
                target=AUTH.ACTIVITY_PASSWORD_TARGET,
                target_id=caller.user_id,
                details=AUTH.ACTIVITY_PASSWORD_DETAILS,
                tx=tx,
            )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def bootstrap_super_admin() -> None:
    """Create the first Super Admin from BOOTSTRAP_ADMIN_* when none exists (startup only)."""
    m = Meter(AUTH.METER_BOOTSTRAP)
    try:
        settings = get_settings()
        if not (settings.bootstrap_admin_email and settings.bootstrap_admin_password):
            logger.info(AUTH.LOG_BOOTSTRAP_SKIPPED.format(reason=AUTH.BOOTSTRAP_REASON_UNSET))
            return
        existing = await db.fetch_value(
            AUTH.SQL_COUNT_SUPER_ADMINS, dict(role=ROLE.SUPER_ADMIN), name=AUTH.METER_BOOTSTRAP
        )
        if existing:
            logger.info(AUTH.LOG_BOOTSTRAP_SKIPPED.format(reason=AUTH.BOOTSTRAP_REASON_EXISTS))
            return
        await query.insert(
            User,
            dict(
                id=new_id(IDS.USER_PREFIX),
                first_name=AUTH.BOOTSTRAP_FIRST_NAME,
                last_name=AUTH.BOOTSTRAP_LAST_NAME,
                email=settings.bootstrap_admin_email.strip(),
                username=AUTH.BOOTSTRAP_USERNAME,
                password_hash=hash_password(settings.bootstrap_admin_password),
                role=ROLE.SUPER_ADMIN,
                status=STATE.ACTIVE,
            ),
            actor=AUTH.ACTOR_ANONYMOUS,
        )
        logger.info(AUTH.LOG_BOOTSTRAP_CREATED.format(email=settings.bootstrap_admin_email))
    except Exception as exc:
        m.warn(exc)
    finally:
        m.done()
