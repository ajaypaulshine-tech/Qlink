"""Sign-in endpoints (spec 3). `/auth/login` is the only unauthenticated route besides /health."""

from fastapi import APIRouter, Request, Response, status

from src.app.api.auth import service
from src.app.api.auth.schemas import AuthUser, ChangePasswordIn, LoginIn, LoginOut
from src.app.api.users import service as users_service
from src.app.api.users.schemas import ProfilePatch
from src.core.artifacts.constants.default import AUTH
from src.core.utils.metering import Meter
from src.db.models.company import User
from src.dependencies.auth import CurrentUser

router = APIRouter(prefix=AUTH.PREFIX, tags=[AUTH.TAG])


@router.post(AUTH.LOGIN_PATH)
async def login(body: LoginIn, request: Request) -> LoginOut:
    m = Meter(AUTH.METER_LOGIN)
    try:
        ip = request.client.host if request.client else AUTH.UNKNOWN_IP
        return await service.login(body.email, body.password, ip)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(AUTH.ME_PATH)
async def me(caller: CurrentUser) -> AuthUser:
    m = Meter(AUTH.METER_ME)
    try:
        return await service.me(caller)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(AUTH.PROFILE_PATH)
async def get_profile(caller: CurrentUser) -> User:
    m = Meter(AUTH.METER_PROFILE_GET)
    try:
        return await users_service.get_profile(caller)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.patch(AUTH.PROFILE_PATH)
async def update_profile(body: ProfilePatch, caller: CurrentUser) -> User:
    m = Meter(AUTH.METER_PROFILE_UPDATE)
    try:
        return await users_service.update_profile(caller, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(AUTH.LOGOUT_PATH, status_code=status.HTTP_204_NO_CONTENT)
async def logout(caller: CurrentUser) -> Response:
    m = Meter(AUTH.METER_LOGOUT)
    try:
        await service.logout(caller)
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(AUTH.CHANGE_PASSWORD_PATH, status_code=status.HTTP_204_NO_CONTENT)
async def change_password(body: ChangePasswordIn, caller: CurrentUser) -> Response:
    m = Meter(AUTH.METER_CHANGE_PASSWORD)
    try:
        await service.change_password(caller, body)
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
