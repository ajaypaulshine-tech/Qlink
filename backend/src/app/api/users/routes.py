"""Users (spec 4.3): Super Admin manages everyone, an Admin manages HR of their company."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from src.app.api.companies.schemas import StatusIn
from src.app.api.users import service
from src.app.api.users.schemas import UserIn, UserListParams, UserPatch
from src.core.artifacts.constants.default import ROLE, USERS
from src.core.utils.metering import Meter
from src.db.models._base import Page
from src.db.models.company import User
from src.dependencies.auth import CurrentUser, require_roles

router = APIRouter(prefix=USERS.PREFIX, tags=[USERS.TAG])

_READERS = Depends(require_roles(ROLE.SUPER_ADMIN, ROLE.SUPER_ADMIN_VIEWER, ROLE.ADMIN))
_WRITERS = Depends(require_roles(ROLE.SUPER_ADMIN, ROLE.ADMIN))


@router.get(USERS.LIST_PATH, dependencies=[_READERS])
async def list_users(caller: CurrentUser, params: Annotated[UserListParams, Query()]) -> Page[User]:
    m = Meter(USERS.METER_LIST)
    try:
        return await service.list_users(caller, params)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(USERS.ITEM_PATH, dependencies=[_READERS])
async def get_user(user_id: str, caller: CurrentUser) -> User:
    m = Meter(USERS.METER_GET)
    try:
        return await service.get_user(caller, user_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(USERS.LIST_PATH, dependencies=[_WRITERS], status_code=status.HTTP_201_CREATED)
async def create_user(body: UserIn, caller: CurrentUser) -> User:
    m = Meter(USERS.METER_CREATE)
    try:
        return await service.create_user(caller, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.patch(USERS.ITEM_PATH, dependencies=[_WRITERS])
async def update_user(user_id: str, body: UserPatch, caller: CurrentUser) -> User:
    m = Meter(USERS.METER_UPDATE)
    try:
        return await service.update_user(caller, user_id, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.patch(USERS.STATUS_PATH, dependencies=[_WRITERS])
async def set_user_status(user_id: str, body: StatusIn, caller: CurrentUser) -> User:
    m = Meter(USERS.METER_SET_STATUS)
    try:
        return await service.set_status(caller, user_id, body.status)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
