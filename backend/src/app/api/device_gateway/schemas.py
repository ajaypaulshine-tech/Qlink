"""Bodies of the device gateway (spec 8). Devices send times in the device's local clock."""

import datetime as dt

from pydantic import Field

from src.core.artifacts.constants.default import GATEWAY, LIMITS
from src.db.models._base import ApiModel


class HeartbeatIn(ApiModel):
    ip_address: str | None = Field(default=None, max_length=LIMITS.CODE_MAX)
    firmware_version: str | None = Field(default=None, max_length=LIMITS.CODE_MAX)


class PunchIn(ApiModel):
    employee_code: str = Field(min_length=1, max_length=LIMITS.CODE_MAX)
    punch_time: dt.datetime
    verify_mode: str | None = Field(default=None, max_length=LIMITS.CODE_MAX)
    #: Only when the device's direction flag is reliable; otherwise IN / OUT alternate (D10).
    direction: str | None = Field(default=None, pattern=GATEWAY.DIRECTION_PATTERN)


class PunchBatch(ApiModel):
    punches: list[PunchIn] = Field(min_length=1, max_length=GATEWAY.MAX_BATCH)


class PunchBatchResult(ApiModel):
    stored: int
    duplicates: int
    unmatched: int
    not_applied: int


class Heartbeat(ApiModel):
    status: str
    server_time: dt.datetime
