"""Read-only audit trail (spec 4.7). Super Admin sees everything; an Admin their company's entries; HR none."""

import datetime as dt

from src.app.api.activity_logs.schemas import ActivityListParams
from src.app.api.common import tenancy
from src.core.artifacts.constants.default import ACTIVITY_LOGS, COL
from src.core.lib import query
from src.core.utils.metering import Meter
from src.db.models._base import Page
from src.db.models.company import ActivityLog
from src.dependencies.auth import Caller


def _day_start(day: dt.date | None, offset: dt.timedelta = ACTIVITY_LOGS.NO_OFFSET) -> dt.datetime | None:
    """UTC midnight of `day` (plus `offset`), or None. Trivial helper, no I/O."""
    if day is None:
        return None
    return dt.datetime.combine(day, dt.time.min, tzinfo=dt.UTC) + offset


async def list_logs(caller: Caller, params: ActivityListParams) -> Page[ActivityLog]:
    m = Meter(ACTIVITY_LOGS.METER_LIST)
    try:
        conds = [
            *tenancy.scope_conds(caller, sub_company_column=None, company_id=params.company_id),
            query.eq_if(COL.ACTION, params.action),
            query.eq_if(COL.MODULE, params.module),
            query.eq_if(COL.USER_ID, params.user_id),
            query.gte_if(COL.DATE, _day_start(params.date_from)),
            query.lt_if(COL.DATE, _day_start(params.date_to, ACTIVITY_LOGS.ONE_DAY)),
            query.search(ACTIVITY_LOGS.SEARCH_COLUMNS, params.search),
        ]
        return await query.fetch_page(
            ActivityLog,
            conds,
            sort_by=params.sort_by,
            sort_dir=params.sort_dir,
            default_sort=COL.DATE,
            default_desc=True,
            page=params.page,
            page_size=params.page_size,
        )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
