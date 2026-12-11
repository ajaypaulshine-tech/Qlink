"""Activity log (spec 4.7)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from src.app.api.activity_logs import service
from src.app.api.activity_logs.schemas import ActivityListParams
from src.core.artifacts.constants.default import ACTIVITY_LOGS, ROLE
from src.core.utils.metering import Meter
from src.db.models._base import Page
from src.db.models.company import ActivityLog
from src.dependencies.auth import CurrentUser, require_roles

router = APIRouter(prefix=ACTIVITY_LOGS.PREFIX, tags=[ACTIVITY_LOGS.TAG])


@router.get(
    ACTIVITY_LOGS.LIST_PATH,
    dependencies=[Depends(require_roles(ROLE.SUPER_ADMIN, ROLE.SUPER_ADMIN_VIEWER, ROLE.ADMIN))],
)
async def list_logs(caller: CurrentUser, params: Annotated[ActivityListParams, Query()]) -> Page[ActivityLog]:
    m = Meter(ACTIVITY_LOGS.METER_LIST)
    try:
        return await service.list_logs(caller, params)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
