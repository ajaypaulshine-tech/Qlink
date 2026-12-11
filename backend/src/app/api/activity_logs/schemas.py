"""Filters of /activity-logs."""

import datetime as dt

from src.app.api.common.schemas import ListParams


class ActivityListParams(ListParams):
    action: str | None = None
    module: str | None = None
    company_id: str | None = None
    user_id: str | None = None
    date_from: dt.date | None = None
    date_to: dt.date | None = None
