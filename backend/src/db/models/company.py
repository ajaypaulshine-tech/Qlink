"""Platform models: companies, sub companies, users, modules, activity log."""

import datetime as dt
from typing import Any, ClassVar

from src.core.artifacts.constants.default import QUERY
from src.db.models._base import Entity


class Company(Entity):
    id: str
    name: str
    code: str
    registration_number: str | None = None
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = None
    logo_url: str | None = None
    status: str
    sub_company_count: int = 0
    device_count: int = 0
    employee_count: int = 0
    created_at: dt.datetime
    updated_at: dt.datetime


class SubCompany(Entity):
    id: str
    company_id: str
    company_name: str
    name: str
    code: str
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = None
    logo_url: str | None = None
    status: str
    timezone: str
    working_days: list[str]
    employee_count: int = 0
    device_count: int = 0
    hr_count: int = 0
    created_at: dt.datetime
    updated_at: dt.datetime


class CompanyLogo(Entity):
    """The company's logo, read from the table: the views leave it out so lists stay small."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = QUERY.COMPANY_TABLE
    id: str
    name: str
    logo: str | None = None
    logo_url: str | None = None


class SubCompanyLogo(Entity):
    """The sub company's logo, read from the table like `CompanyLogo`."""

    has_view: ClassVar[bool] = False
    table: ClassVar[str | None] = QUERY.SUB_COMPANY_TABLE
    id: str
    company_id: str
    name: str
    logo: str | None = None
    logo_url: str | None = None


class User(Entity):
    """The account as the API shows it. The password hash is not in the view."""

    id: str
    first_name: str
    last_name: str
    full_name: str
    email: str
    phone: str | None = None
    username: str
    role: str
    company_id: str | None = None
    company_name: str | None = None
    sub_company_id: str | None = None
    sub_company_name: str | None = None
    status: str
    last_login: dt.datetime | None = None
    created_at: dt.datetime
    updated_at: dt.datetime


class CompanyModule(Entity):
    """Row of ATT_COMPANY_MODULE: the subscription JSON of one company."""

    has_view: ClassVar[bool] = False
    id: str
    company_id: str
    config: dict[str, Any]


class ActivityLog(Entity):
    id: str
    date: dt.datetime
    user_id: str | None = None
    user_name: str
    user_role: str
    action: str
    module: str
    target: str
    target_id: str | None = None
    details: str | None = None
    ip_address: str | None = None
    company_id: str | None = None
