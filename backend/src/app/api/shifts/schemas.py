"""Bodies of /shifts. `isOvernight`, `totalWorkMinutes` and `companyId` are derived, never sent."""

from pydantic import Field

from src.core.artifacts.constants.default import LIMITS, SHIFTS, STATE
from src.db.models._base import ApiModel


class ShiftIn(ApiModel):
    name: str = Field(min_length=1, max_length=LIMITS.NAME_MAX)
    start_time: str = Field(pattern=SHIFTS.TIME_PATTERN)
    end_time: str = Field(pattern=SHIFTS.TIME_PATTERN)
    break_start_time: str | None = Field(default=None, pattern=SHIFTS.TIME_PATTERN)
    break_end_time: str | None = Field(default=None, pattern=SHIFTS.TIME_PATTERN)
    grace_period_minutes: int = Field(default=0, ge=0, le=LIMITS.MINUTES_MAX)
    minimum_working_hours: int | None = Field(default=None, ge=0, le=LIMITS.HOURS_MAX)
    status: str = STATE.ACTIVE
    sub_company_id: str


class ShiftPatch(ApiModel):
    name: str | None = Field(default=None, min_length=1, max_length=LIMITS.NAME_MAX)
    start_time: str | None = Field(default=None, pattern=SHIFTS.TIME_PATTERN)
    end_time: str | None = Field(default=None, pattern=SHIFTS.TIME_PATTERN)
    break_start_time: str | None = Field(default=None, pattern=SHIFTS.TIME_PATTERN)
    break_end_time: str | None = Field(default=None, pattern=SHIFTS.TIME_PATTERN)
    grace_period_minutes: int | None = Field(default=None, ge=0, le=LIMITS.MINUTES_MAX)
    minimum_working_hours: int | None = Field(default=None, ge=0, le=LIMITS.HOURS_MAX)
    status: str | None = None
