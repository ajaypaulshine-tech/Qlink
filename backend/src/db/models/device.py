"""Devices, their allocations and the raw punches they send."""

import datetime as dt
from typing import ClassVar

from src.core.artifacts.constants.default import QUERY
from src.db.models._base import Entity


class Device(Entity):
    id: str
    device_id: str
    name: str
    model_number: str | None = None
    serial_number: str
    mac_address: str
    firmware_version: str | None = None
    ip_address: str | None = None
    status: str
    company_id: str | None = None
    company_name: str | None = None
    sub_company_id: str | None = None
    sub_company_name: str | None = None
    last_seen: dt.datetime | None = None
    last_punch: dt.datetime | None = None
    allocated_at: dt.datetime | None = None
    created_at: dt.datetime
    updated_at: dt.datetime


class DeviceAllocation(Entity):
    id: str
    device_id: str
    device_name: str
    company_id: str
    company_name: str
    sub_company_id: str
    sub_company_name: str
    allocated_by: str
    allocated_at: dt.datetime
    deallocated_at: dt.datetime | None = None
    is_active: bool
    notes: str | None = None
    deallocated_by: str | None = None
    deallocation_reason: str | None = None


class Punch(Entity):
    """A raw device punch with the employee and device names joined in (view ATT_PUNCH_V)."""

    id: str
    employee_id: str | None = None
    employee_code: str
    employee_name: str
    device_id: str
    device_name: str
    punch_time: dt.datetime
    punch_type: str | None = None
    company_id: str | None = None
    sub_company_id: str | None = None
    applied: bool = True


class PunchRow(Entity):
    """The ATT_PUNCH table itself (no joins), for writes and for recomputing a day's IN / OUT."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = QUERY.PUNCH_TABLE
    id: str
    device_id: str
    company_id: str | None = None
    sub_company_id: str | None = None
    employee_code: str
    employee_id: str | None = None
    punch_time: dt.datetime
    punch_type: str | None = None
    verify_mode: str | None = None
    applied: bool = True
    direction_fixed: bool = False
