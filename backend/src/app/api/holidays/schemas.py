"""Bodies of /holidays."""

import datetime as dt

from pydantic import Field

from src.core.artifacts.constants.default import LIMITS, STATE
from src.db.models._base import ApiModel


class HolidayIn(ApiModel):
    name: str = Field(min_length=1, max_length=LIMITS.NAME_MAX)
    date: dt.date
    description: str | None = Field(default=None, max_length=LIMITS.TEXT_MAX)
    status: str = STATE.ACTIVE
    sub_company_id: str


class HolidayPatch(ApiModel):
    name: str | None = Field(default=None, min_length=1, max_length=LIMITS.NAME_MAX)
    date: dt.date | None = None
    description: str | None = Field(default=None, max_length=LIMITS.TEXT_MAX)
    status: str | None = None
