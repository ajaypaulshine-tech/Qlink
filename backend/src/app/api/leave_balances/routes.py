"""Leave balances (spec 7.2)."""

import datetime as dt

from fastapi import APIRouter, Depends

from src.app.api.leave_balances import service
from src.app.api.leave_balances.schemas import EmployeeBalance
from src.core.artifacts.constants.default import BALANCES, SETUP
from src.core.utils.metering import Meter
from src.dependencies.auth import CurrentUser, require_roles

router = APIRouter(prefix=BALANCES.PATH, tags=[BALANCES.TAG])


@router.get(BALANCES.LIST_PATH, dependencies=[Depends(require_roles(*SETUP.ROLES_MANAGE))])
async def list_balances(
    caller: CurrentUser, year: int | None = None, sub_company_id: str | None = None, search: str | None = None
) -> list[EmployeeBalance]:
    m = Meter(BALANCES.METER_LIST)
    try:
        return await service.list_balances(caller, year or dt.date.today().year, sub_company_id, search)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
