"""Time Management models: org setup, attendance inputs and requests."""

import datetime as dt
from typing import Any, ClassVar

from pydantic import Field

from src.core.artifacts.constants.default import TEXT
from src.db.models._base import Entity


class Department(Entity):
    id: str
    company_id: str
    name: str
    description: str | None = None
    status: str
    created_at: dt.datetime
    updated_at: dt.datetime


class Shift(Entity):
    id: str
    name: str
    start_time: str
    end_time: str
    break_start_time: str | None = None
    break_end_time: str | None = None
    grace_period_minutes: int = 0
    minimum_working_hours: int | None = None
    is_overnight: bool = False
    total_work_minutes: int = 0
    status: str
    company_id: str
    sub_company_id: str
    created_at: dt.datetime
    updated_at: dt.datetime


class Holiday(Entity):
    id: str
    name: str
    date: dt.date
    description: str | None = None
    status: str
    company_id: str
    sub_company_id: str
    year: int
    created_at: dt.datetime
    updated_at: dt.datetime


class Employee(Entity):
    id: str
    employee_code: str
    first_name: str
    last_name: str
    full_name: str
    email: str
    phone: str | None = None
    date_of_birth: dt.date | None = None
    address: str | None = None
    avatar_url: str | None = None
    department_id: str | None = None
    department: str = TEXT.EMPTY
    designation: str | None = None
    employee_type: str
    joining_date: dt.date
    status: str
    company_id: str
    company_name: str
    sub_company_id: str
    sub_company_name: str
    shift_id: str
    shift_name: str
    weekly_off: list[str] = []
    created_at: dt.datetime
    updated_at: dt.datetime


class AttendanceSettings(Entity):
    has_view: ClassVar[bool] = False
    id: str
    company_id: str
    late_grace_period_minutes: int
    early_out_threshold_minutes: int
    minimum_working_hours_enabled: bool
    overtime_threshold_minutes: int
    overtime_enabled: bool
    auto_absent: bool
    casual_leave_days: int
    sick_leave_days: int
    earned_leave_days: int


class ManualEntry(Entity):
    has_view: ClassVar[bool] = False
    id: str
    employee_id: str
    entry_date: dt.date
    punches: list[dict[str, Any]]
    reason: str
    source: str
    entered_by: str
    request_id: str | None = None
    creation_date: dt.datetime


class LeaveDay(Entity):
    has_view: ClassVar[bool] = False
    id: str
    employee_id: str
    leave_date: dt.date
    leave_type: str
    source: str
    request_id: str | None = None
    reason: str | None = None
    marked_by: str
    creation_date: dt.datetime


class Request(Entity):
    id: str
    type: str
    status: str
    employee_id: str
    employee_code: str
    employee_name: str
    department: str = TEXT.EMPTY
    company_id: str
    sub_company_id: str
    sub_company_name: str
    date: dt.date
    end_date: dt.date | None = None
    #: Last date the request covers (end date, else date); for "requests covering a date". Not in the API output.
    last_date: dt.date | None = Field(default=None, exclude=True)
    punches: list[dict[str, Any]] | None = None
    leave_type: str | None = None
    leave_days: int | None = None
    reason: str
    requested_by: str
    requested_by_id: str
    requested_by_role: str
    requested_at: dt.datetime
    reviewed_by: str | None = None
    review_comment: str | None = None
    reviewed_at: dt.datetime | None = None
