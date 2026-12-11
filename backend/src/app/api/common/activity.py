"""The activity log: one append-only entry per write (spec 2.10, 4.7).

    await activity.record(caller, action=ACTION.CREATED, module=MODULE_NAME.SHIFTS,
                          target=shift.name, target_id=shift.id, details="09:00 - 18:00",
                          company_id=shift.company_id, tx=tx)

Pass `tx` so the entry commits with the change it describes.
"""

from src.core.artifacts.constants.default import IDS, TENANCY
from src.core.lib import query
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models.company import ActivityLog
from src.dependencies.auth import Caller


async def record(
    caller: Caller,
    *,
    action: str,
    module: str,
    target: str,
    target_id: str | None = None,
    details: str | None = None,
    company_id: str | None = None,
    tx: query.Runner = None,
) -> None:
    m = Meter(TENANCY.METER_RECORD_ACTIVITY)
    try:
        values = dict(
            id=new_id(IDS.LOG_PREFIX),
            user_id=caller.user_id,
            user_name=caller.name,
            user_role=caller.role,
            action=action,
            module=module,
            target=target,
            target_id=target_id,
            details=details,
            ip_address=caller.ip,
            company_id=company_id if company_id is not None else caller.company_id,
        )
        await query.insert(ActivityLog, values, actor=caller.actor, tx=tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
