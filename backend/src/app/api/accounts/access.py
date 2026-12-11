"""Who may use Accounts, and whose books they work on (ACCOUNTS_API 2.1 - 2.3).

    @router.get(X.PATH)
    async def list_things(books: Annotated[Books, Depends(feature_books(MODULES.ACCOUNTS_SALES))]): ...
    @router.put(X.PATH)
    async def change(books: Annotated[Books, Depends(feature_books(MODULES.ACCOUNTS_ACCOUNTING, setup=True))]): ...

The company is the caller's own company, taken from the token's user row, never from the request.
Reads need `accounts:view`; writes need `accounts:manage` (`setup=True`: `accounts:setup`). Platform
roles and HR have no Accounts permission. A company without the feature gets 403 FEATURE_DISABLED.
The first request of a company seeds its chart, number series and settings.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request

from src.app.api.accounts import seed
from src.app.api.common import modules
from src.core.artifacts.constants.default import ACCOUNTS, MODULES, ROLE
from src.core.exceptions import ForbiddenError
from src.core.utils.metering import Meter
from src.dependencies.auth import Caller, CurrentUser


@dataclass(frozen=True)
class Books:
    """The books a request works on: the caller and their company."""

    caller: Caller
    company_id: str
    permissions: frozenset[str]

    @property
    def actor(self) -> str:
        return self.caller.actor

    def can(self, permission: str) -> bool:
        return permission in self.permissions


def feature_books(feature: str = MODULES.ACCOUNTS, *, setup: bool = False) -> Callable[..., Awaitable[Books]]:
    """A FastAPI dependency giving the caller's `Books`, after the role, feature and write checks."""

    async def dependency(request: Request, caller: CurrentUser) -> Books:
        m = Meter(ACCOUNTS.METER_GATE)
        try:
            permissions = ACCOUNTS.PERMISSIONS.get(caller.role, frozenset())
            write = request.method not in ROLE.READ_METHODS
            needed = (ACCOUNTS.PERM_SETUP if setup else ACCOUNTS.PERM_MANAGE) if write else ACCOUNTS.PERM_VIEW
            if caller.company_id is None or needed not in permissions:
                raise ForbiddenError(ACCOUNTS.MSG_NOT_PERMITTED)
            await modules.assert_feature(caller, MODULES.ACCOUNTS)
            if feature != MODULES.ACCOUNTS:
                await modules.assert_feature(caller, feature)
            books = Books(caller=caller, company_id=caller.company_id, permissions=permissions)
            await seed.ensure_books(books.company_id, books.actor)
            return books
        except Exception as exc:
            m.error(exc)
            raise
        finally:
            m.done()

    return dependency


#: Any Accounts screen that needs only the module (dashboard, masters).
AccountsBooks = Annotated[Books, Depends(feature_books())]
