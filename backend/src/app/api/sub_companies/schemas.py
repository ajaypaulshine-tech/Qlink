"""Bodies and filters of /sub-companies."""

from pydantic import Field

from src.app.api.common.schemas import ListParams
from src.core.artifacts.constants.default import LIMITS, STATE, SUB_COMPANIES, WEEKDAY
from src.db.models._base import ApiModel


class SubCompanyListParams(ListParams):
    company_id: str | None = None


class SubCompanyIn(ApiModel):
    company_id: str
    name: str = Field(min_length=1, max_length=LIMITS.NAME_MAX)
    code: str = Field(min_length=1, max_length=LIMITS.CODE_MAX)
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = None
    status: str = STATE.ACTIVE
    timezone: str = SUB_COMPANIES.DEFAULT_TIMEZONE
    working_days: list[str] = list(WEEKDAY.DEFAULT_WORKING)


class SubCompanyPatch(ApiModel):
    company_id: str | None = None
    name: str | None = Field(default=None, min_length=1, max_length=LIMITS.NAME_MAX)
    code: str | None = Field(default=None, min_length=1, max_length=LIMITS.CODE_MAX)
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = None
    status: str | None = None
    timezone: str | None = None
    working_days: list[str] | None = None
