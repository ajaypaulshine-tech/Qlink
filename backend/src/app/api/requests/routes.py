"""Requests (spec 7.1). Admin and HR; only an Admin approves or rejects."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from src.app.api.requests import service
from src.app.api.requests.schemas import CancelIn, RequestIn, RequestListParams, ReviewIn
from src.core.artifacts.constants.default import REQ, SETUP
from src.core.utils.metering import Meter
from src.db.models._base import Page
from src.db.models.attendance import Request
from src.dependencies.auth import CurrentUser, require_roles

router = APIRouter(prefix=REQ.PREFIX, tags=[REQ.TAG])

_ACTORS = Depends(require_roles(*SETUP.ROLES_MANAGE))


@router.get(REQ.LIST_PATH, dependencies=[_ACTORS])
async def list_requests(caller: CurrentUser, params: Annotated[RequestListParams, Query()]) -> Page[Request]:
    m = Meter(REQ.METER_LIST)
    try:
        return await service.list_requests(caller, params)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(REQ.LIST_PATH, dependencies=[_ACTORS], status_code=status.HTTP_201_CREATED)
async def create_request(body: RequestIn, caller: CurrentUser) -> Request:
    m = Meter(REQ.METER_CREATE)
    try:
        return await service.create_request(caller, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(REQ.REVIEW_PATH, dependencies=[_ACTORS])
async def review_request(request_id: str, body: ReviewIn, caller: CurrentUser) -> Request:
    m = Meter(REQ.METER_REVIEW)
    try:
        return await service.review_request(caller, request_id, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(REQ.CANCEL_PATH, dependencies=[_ACTORS])
async def cancel_request(request_id: str, caller: CurrentUser, body: CancelIn | None = None) -> Request:
    m = Meter(REQ.METER_CANCEL)
    try:
        return await service.cancel_request(caller, request_id, body or CancelIn())
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
