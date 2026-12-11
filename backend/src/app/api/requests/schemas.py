"""Bodies and filters of /requests."""

import datetime as dt

from pydantic import Field

from src.app.api.attendance.schemas import ManualPair
from src.app.api.common.schemas import ListParams
from src.core.artifacts.constants.default import LIMITS, REQ, TEXT
from src.db.models._base import ApiModel


class RequestListParams(ListParams):
    sub_company_id: str | None = None
    type: str | None = None
    employee_id: str | None = None
    date: dt.date | None = None


class RequestIn(ApiModel):
    type: str
    employee_id: str
    date: dt.date
    end_date: dt.date | None = None
    punches: list[ManualPair] | None = None
    leave_type: str | None = None
    reason: str = Field(min_length=1, max_length=LIMITS.TEXT_MAX)


class ReviewIn(ApiModel):
    decision: str = Field(pattern=REQ.DECISION_PATTERN)
    comment: str = Field(default=TEXT.EMPTY, max_length=LIMITS.TEXT_MAX)


class CancelIn(ApiModel):
    comment: str | None = Field(default=None, max_length=LIMITS.TEXT_MAX)
