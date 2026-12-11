"""Responses of /dashboard (spec 4.8)."""

import datetime as dt

from src.app.api.attendance.schemas import AttendanceRecord
from src.db.models._base import ApiModel


class TrendPoint(ApiModel):
    month: str
    companies: int


class Slice(ApiModel):
    name: str
    value: int
    color: str


class TopCompany(ApiModel):
    id: str
    name: str
    employees: int
    sub_companies: int


class RecentActivity(ApiModel):
    id: str
    action: str
    module: str
    target: str
    user_name: str
    date: dt.datetime


class SuperAdminDashboard(ApiModel):
    total_companies: int
    active_companies: int
    total_sub_companies: int
    total_employees: int
    total_users: int
    total_devices: int
    online_devices: int
    offline_devices: int
    company_trend: list[TrendPoint]
    device_status: list[Slice]
    top_companies: list[TopCompany]
    recent_activity: list[RecentActivity]


class DayPoint(ApiModel):
    date: str
    present: int
    absent: int
    late: int


class DepartmentAttendance(ApiModel):
    dept: str
    present: int
    total: int


class AdminDashboard(ApiModel):
    total_employees: int
    present_today: int
    absent_today: int
    late_today: int
    total_sub_companies: int
    total_devices: int
    attendance_trend: list[DayPoint]
    department_distribution: list[Slice]
    department_attendance: list[DepartmentAttendance]


class HrDashboard(ApiModel):
    total_employees: int
    present_today: int
    absent_today: int
    late_today: int
    early_out: int
    missing_punch: int
    on_leave: int
    holiday: int
    weekly_attendance: list[DayPoint]
    department_attendance: list[DepartmentAttendance]
    recent_attendance: list[AttendanceRecord]
