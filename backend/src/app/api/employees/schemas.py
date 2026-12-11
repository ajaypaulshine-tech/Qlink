"""Bodies and filters of /employees."""

import datetime as dt

from pydantic import Field

from src.app.api.common.schemas import ListParams
from src.core.artifacts.constants.default import EMPLOYEES, LIMITS, STATE
from src.db.models._base import ApiModel


class EmployeeListParams(ListParams):
    company_id: str | None = None
    sub_company_id: str | None = None
    department: str | None = None
    shift_id: str | None = None


class EmployeeIn(ApiModel):
    employee_code: str = Field(min_length=1, max_length=LIMITS.CODE_MAX)
    first_name: str = Field(min_length=1, max_length=LIMITS.NAME_MAX)
    last_name: str = Field(min_length=1, max_length=LIMITS.NAME_MAX)
    email: str = Field(min_length=1, max_length=LIMITS.NAME_MAX)
    phone: str | None = None
    date_of_birth: dt.date | None = None
    address: str | None = Field(default=None, max_length=LIMITS.TEXT_MAX)
    department: str | None = None
    designation: str | None = None
    employee_type: str = EMPLOYEES.TYPE_FULL_TIME
    joining_date: dt.date
    status: str = STATE.ACTIVE
    sub_company_id: str
    shift_id: str | None = None
    weekly_off: list[str] | None = None


class EmployeePatch(ApiModel):
    employee_code: str | None = Field(default=None, min_length=1, max_length=LIMITS.CODE_MAX)
    first_name: str | None = Field(default=None, min_length=1, max_length=LIMITS.NAME_MAX)
    last_name: str | None = Field(default=None, min_length=1, max_length=LIMITS.NAME_MAX)
    email: str | None = Field(default=None, min_length=1, max_length=LIMITS.NAME_MAX)
    phone: str | None = None
    date_of_birth: dt.date | None = None
    address: str | None = Field(default=None, max_length=LIMITS.TEXT_MAX)
    department: str | None = None
    designation: str | None = None
    employee_type: str | None = None
    joining_date: dt.date | None = None
    status: str | None = None
    sub_company_id: str | None = None
    shift_id: str | None = None
    weekly_off: list[str] | None = None


class ShiftIn(ApiModel):
    shift_id: str
