"""Authentication: who is calling, and what they may do. Every protected route depends on these.

    @router.get("/orders")
    async def list_orders(caller: CurrentUser): ...                    # any signed-in user

    @router.post("/x", dependencies=[Depends(require_roles(ROLE.ADMIN))])
    async def create(caller: CurrentUser): ...                         # role-gated

The bearer token holds only the user id and a token id; the user row is read on EVERY
request, so role, company, sub company and active status are always current. Tenant scope
comes from here, never from the request (query parameters may only narrow it).

A `SUPER_ADMIN_VIEWER` is read-only: any method other than GET / HEAD / OPTIONS is
`403 READ_ONLY_ACCOUNT` before the route runs.
"""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from src.core.artifacts.constants.default import AUTH, COL, ROLE, SECURITY, STATE
from src.core.config import get_settings
from src.core.exceptions import ForbiddenError, ReadOnlyAccountError, UnauthorizedError
from src.core.lib import query, redis
from src.core.lib.security import decode_token
from src.core.utils.log_context import set_user_email
from src.core.utils.metering import Meter
from src.db.models.company import User

_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Caller:
    """The signed-in user, as read from the database for this request."""

    user_id: str
    email: str
    name: str
    role: str
    company_id: str | None
    sub_company_id: str | None
    ip: str
    token_jti: str
    token_exp: int

    @property
    def is_platform(self) -> bool:
        """Super Admin or its read-only viewer: sees every company."""
        return self.role in ROLE.PLATFORM

    @property
    def actor(self) -> str:
        """What goes into CREATED_BY / LAST_UPDATED_BY."""
        return self.email


def revoked_key(jti: str) -> str:
    return redis.cache_key(AUTH.REVOKED_KEY, jti)


async def get_caller(
    request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]
) -> Caller:
    m = Meter(AUTH.METER_GET_CALLER)
    try:
        if credentials is None:
            raise UnauthorizedError(AUTH.MSG_NOT_AUTHENTICATED)
        try:
            claims = decode_token(credentials.credentials)
        except ValueError as exc:
            raise UnauthorizedError(AUTH.MSG_NOT_AUTHENTICATED) from exc
        if await redis.cache_get(revoked_key(claims[SECURITY.CLAIM_JTI])) is not None:
            raise UnauthorizedError(AUTH.MSG_NOT_AUTHENTICATED)
        user = await query.fetch_one(
            User, [query.eq(COL.ID, claims[SECURITY.CLAIM_SUB]), query.eq(COL.STATUS, STATE.ACTIVE)]
        )
        if user is None:
            raise UnauthorizedError(AUTH.MSG_NOT_AUTHENTICATED)
        set_user_email(user.email)
        if user.role == ROLE.SUPER_ADMIN_VIEWER and request.method not in ROLE.READ_METHODS:
            raise ReadOnlyAccountError(AUTH.MSG_READ_ONLY)
        if user.role == ROLE.ACCOUNTANT and not _accountant_may_call(request):
            raise ForbiddenError(AUTH.MSG_ACCOUNTANT_ONLY)
        return Caller(
            user_id=user.id,
            email=user.email,
            name=user.full_name,
            role=user.role,
            company_id=user.company_id,
            sub_company_id=user.sub_company_id,
            ip=request.client.host if request.client else AUTH.UNKNOWN_IP,
            token_jti=claims[SECURITY.CLAIM_JTI],
            token_exp=int(claims[SECURITY.CLAIM_EXP]),
        )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def _accountant_may_call(request: Request) -> bool:
    """Accountants reach only the Accounts package, their own sign-in/profile, and read their module gate and logo.

    No I/O: runs inside get_caller's try.
    """
    path = request.url.path.removeprefix(get_settings().api_prefix)
    # R07: technical - the request's route path against a fixed allow-list in default.py, not free text
    if path.startswith(AUTH.ACCOUNTANT_PATHS):
        return True
    # R07: technical - the request's route path against a fixed allow-list in default.py, not free text
    return request.method in ROLE.READ_METHODS and path.startswith(AUTH.ACCOUNTANT_READ_PATHS)


CurrentUser = Annotated[Caller, Depends(get_caller)]


def require_roles(*allowed: str):
    """Dependency factory: 403 FORBIDDEN unless the caller's role is one of `allowed`."""
    wanted = frozenset(allowed)

    async def _check(caller: CurrentUser) -> Caller:
        m = Meter(AUTH.METER_REQUIRE_ROLES)
        try:
            if caller.role not in wanted:
                raise ForbiddenError(AUTH.MSG_ROLE_NOT_ALLOWED)
            return caller
        except Exception as exc:
            m.error(exc)
            raise
        finally:
            m.done()

    return _check
