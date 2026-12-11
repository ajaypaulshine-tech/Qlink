"""Liveness and readiness probes (no auth, no `/api/v1` prefix).

    GET /health        -> 200 while the process is up (liveness)
    GET /health/ready  -> 200 when every CONFIGURED dependency answers, else 503

`/health` has no try/except or metering on purpose: it only returns a constant,
and load balancers hit it every few seconds.
"""

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from src.core.artifacts.constants.default import API, STATUS
from src.core.config import get_settings
from src.core.lib import db, redis
from src.core.lib.cognitive import configured_clients
from src.core.utils.metering import Meter

router = APIRouter(prefix=API.HEALTH_PREFIX, tags=[API.HEALTH_TAG])


@router.get(API.LIVENESS_PATH)
async def health() -> dict[str, str]:
    return dict(status=STATUS.OK)


async def _database_status() -> str:
    m = Meter(API.METER_HEALTH_DATABASE)
    try:
        if not get_settings().database_configured:
            return STATUS.NOT_CONFIGURED
        await db.check_connection()
        return STATUS.OK
    except Exception as exc:
        m.warn(exc)
        return STATUS.ERROR_WITH_TYPE.format(type=type(exc).__name__)
    finally:
        m.done()


@router.get(API.READY_PATH)
async def ready() -> JSONResponse:
    m = Meter(API.METER_HEALTH_READY)
    try:
        checks: dict[str, str] = {API.CHECK_DATABASE: await _database_status()}
        checks[API.CHECK_REDIS] = STATUS.OK if await redis.ping() else STATUS.ERROR
        for name, client in configured_clients().items():
            checks[name] = STATUS.CONFIGURED if client is not None else STATUS.NOT_CONFIGURED

        healthy = all(not value.startswith(STATUS.ERROR) for value in checks.values())
        return JSONResponse(
            status_code=status.HTTP_200_OK if healthy else status.HTTP_503_SERVICE_UNAVAILABLE,
            content=dict(status=STATUS.OK if healthy else STATUS.DEGRADED, checks=checks),
        )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
