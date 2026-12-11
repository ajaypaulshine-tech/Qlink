"""Bodies and responses of /attendance (spec 6)."""

import datetime as dt

from pydantic import Field

from src.core.artifacts.constants.default import LEAVES, LIMITS, TEXT
from src.db.models._base import ApiModel


class PunchRecord(ApiModel):
    id: str
    employee_id: str
    employee_code: str
    employee_name: str
    device_id: str
    device_name: str
    punch_time: dt.datetime
    punch_type: str
    company_id: str
    sub_company_id: str
    date: dt.date


class AttendanceRecord(ApiModel):
    id: str
    employee_id: str
    employee_code: str
    employee_name: str
    department: str
    designation: str | None = None
    date: dt.date
    shift_id: str
    shift_name: str
    shift_start_time: str
    shift_end_time: str
    first_punch_in: dt.datetime | None = None
    last_punch_out: dt.datetime | None = None
    punch_records: list[PunchRecord] = []
    working_minutes: int = 0
    break_minutes: int = 0
    late_minutes: int = 0
    early_out_minutes: int = 0
    overtime_minutes: int = 0
    status: str
    company_id: str
    sub_company_id: str
    sub_company_name: str | None = None
    is_manual: bool | None = None
    manual_reason: str | None = None
    manual_source: str | None = None
    manual_by: str | None = None
    manual_at: dt.datetime | None = None
    leave_type: str | None = None
    leave_request_id: str | None = None
    leave_source: str | None = None
    leave_reason: str | None = None
    leave_marked_by: str | None = None
    leave_marked_at: dt.datetime | None = None


class DailyStats(ApiModel):
    total: int = 0
    present: int = 0
    absent: int = 0
    late: int = 0
    early_out: int = 0
    missing_punch: int = 0
    on_leave: int = 0
    holiday: int = 0
    weekly_off: int = 0
    overtime_minutes: int = 0


class DailyOut(ApiModel):
    records: list[AttendanceRecord]
    stats: DailyStats


class ManualPair(ApiModel):
    punch_in: str = TEXT.EMPTY
    punch_out: str = TEXT.EMPTY


class ManualIn(ApiModel):
    punches: list[ManualPair] = Field(min_length=1)
    reason: str = Field(min_length=1, max_length=LIMITS.TEXT_MAX)


class ManualOut(ApiModel):
    employee_id: str
    date: dt.date
    entries: list[ManualPair]
    reason: str
    source: str
    by: str
    at: dt.datetime


class LeaveMarkIn(ApiModel):
    leave_type: str = Field(pattern=LEAVES.TYPE_PATTERN)
    reason: str = Field(min_length=1, max_length=LIMITS.TEXT_MAX)
