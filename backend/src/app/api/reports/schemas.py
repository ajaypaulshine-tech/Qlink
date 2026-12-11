"""Body of POST /reports/attendance."""

import datetime as dt

from pydantic import Field

from src.core.artifacts.constants.default import ATT, REPORTS
from src.db.models._base import ApiModel


class ReportIn(ApiModel):
    type: str
    format: str = REPORTS.EXCEL
    date: dt.date | None = None
    month: int | None = Field(default=None, ge=ATT.MONTH_MIN, le=ATT.MONTH_MAX)
    year: int | None = None
    start_date: dt.date | None = None
    end_date: dt.date | None = None
    department: str | None = None
    sub_company_id: str | None = None
    employee_ids: list[str] | None = None
