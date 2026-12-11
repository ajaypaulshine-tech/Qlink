"""Bodies, filters and responses of /devices."""

import datetime as dt

from pydantic import Field

from src.app.api.common.schemas import ListParams
from src.core.artifacts.constants.default import LIMITS
from src.db.models._base import ApiModel
from src.db.models.device import Device


class DeviceListParams(ListParams):
    company_id: str | None = None
    sub_company_id: str | None = None


class DeviceIn(ApiModel):
    device_id: str = Field(min_length=1, max_length=LIMITS.NAME_MAX)
    name: str = Field(min_length=1, max_length=LIMITS.NAME_MAX)
    model_number: str | None = None
    serial_number: str = Field(min_length=1, max_length=LIMITS.NAME_MAX)
    mac_address: str = Field(min_length=1, max_length=LIMITS.CODE_MAX)
    firmware_version: str | None = None
    ip_address: str | None = None


class DevicePatch(ApiModel):
    device_id: str | None = Field(default=None, min_length=1, max_length=LIMITS.NAME_MAX)
    name: str | None = Field(default=None, min_length=1, max_length=LIMITS.NAME_MAX)
    model_number: str | None = None
    serial_number: str | None = Field(default=None, min_length=1, max_length=LIMITS.NAME_MAX)
    mac_address: str | None = Field(default=None, min_length=1, max_length=LIMITS.CODE_MAX)
    firmware_version: str | None = None
    ip_address: str | None = None
    status: str | None = None


class RegisteredDevice(Device):
    """Response of POST /devices: the device plus its secret, which is shown this once and never stored in clear."""

    secret: str


class AllocateIn(ApiModel):
    company_id: str
    sub_company_id: str
    notes: str | None = Field(default=None, max_length=LIMITS.TEXT_MAX)


class DeallocateIn(ApiModel):
    reason: str | None = Field(default=None, max_length=LIMITS.TEXT_MAX)


class DeviceStats(ApiModel):
    punches_today: int = 0
    punches_last7_days: int = 0
    unique_employees_today: int = 0
    last_punch: dt.datetime | None = None


class PunchLogParams(ListParams):
    start_date: dt.date | None = None
    end_date: dt.date | None = None


class DevicePunchLog(ApiModel):
    id: str
    employee_id: str | None = None
    employee_code: str
    employee_name: str
    punch_time: dt.datetime
    punch_type: str | None = None
    sub_company_id: str | None = None
