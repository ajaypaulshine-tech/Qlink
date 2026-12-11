"""Endpoints the biometric devices call. Authenticated by serial number + secret headers, not by a user token."""

from typing import Annotated

from fastapi import APIRouter, Header

from src.app.api.device_gateway import service
from src.app.api.device_gateway.schemas import Heartbeat, HeartbeatIn, PunchBatch, PunchBatchResult
from src.core.artifacts.constants.default import GATEWAY
from src.core.utils.metering import Meter

router = APIRouter(prefix=GATEWAY.PREFIX, tags=[GATEWAY.TAG])

Serial = Annotated[str | None, Header(alias=GATEWAY.HEADER_SERIAL)]
Secret = Annotated[str | None, Header(alias=GATEWAY.HEADER_SECRET)]


@router.post(GATEWAY.HEARTBEAT_PATH)
async def heartbeat(serial: Serial, secret: Secret, body: HeartbeatIn | None = None) -> Heartbeat:
    m = Meter(GATEWAY.METER_HEARTBEAT)
    try:
        device = await service.authenticate(serial, secret)
        return await service.heartbeat(device, body or HeartbeatIn())
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(GATEWAY.PUNCHES_PATH)
async def punches(serial: Serial, secret: Secret, body: PunchBatch) -> PunchBatchResult:
    m = Meter(GATEWAY.METER_PUNCHES)
    try:
        device = await service.authenticate(serial, secret)
        return await service.ingest(device, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
