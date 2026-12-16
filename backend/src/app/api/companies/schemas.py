"""Bodies of /companies and of the module subscription."""

from typing import Any

from pydantic import Field

from src.core.artifacts.constants.default import LIMITS, STATE
from src.db.models._base import ApiModel


class CompanyIn(ApiModel):
    name: str = Field(min_length=1, max_length=LIMITS.NAME_MAX)
    code: str = Field(min_length=1, max_length=LIMITS.CODE_MAX)
    registration_number: str | None = None
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = None
    status: str = STATE.ACTIVE


class CompanyPatch(ApiModel):
    """Every field optional: only what is sent changes."""

    name: str | None = Field(default=None, min_length=1, max_length=LIMITS.NAME_MAX)
    code: str | None = Field(default=None, min_length=1, max_length=LIMITS.CODE_MAX)
    registration_number: str | None = None
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = None
    status: str | None = None


class CompanyProfilePatch(ApiModel):
    """What a company Admin may change on their own company: contact details only. Name, code and status stay
    with the platform."""

    registration_number: str | None = Field(default=None, max_length=LIMITS.CODE_MAX)
    email: str | None = Field(default=None, max_length=LIMITS.NAME_MAX)
    phone: str | None = Field(default=None, max_length=LIMITS.CODE_MAX)
    address: str | None = Field(default=None, max_length=LIMITS.TEXT_MAX)
    city: str | None = Field(default=None, max_length=LIMITS.NAME_MAX)
    state: str | None = Field(default=None, max_length=LIMITS.NAME_MAX)
    country: str | None = Field(default=None, max_length=LIMITS.NAME_MAX)


class StatusIn(ApiModel):
    """`PATCH .../status` -- the TARGET status, so a retry is harmless (spec 2.8)."""

    status: str


class ModulesBody(ApiModel):
    """`{ time: { enabled, features: { "time.requests": false } }, accounts: {...} }`."""

    time: dict[str, Any] | None = None
    accounts: dict[str, Any] | None = None
