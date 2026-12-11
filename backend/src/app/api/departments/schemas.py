"""Bodies of /departments."""

from pydantic import Field

from src.core.artifacts.constants.default import LIMITS, STATE
from src.db.models._base import ApiModel


class DepartmentIn(ApiModel):
    name: str = Field(min_length=1, max_length=LIMITS.NAME_MAX)
    description: str | None = Field(default=None, max_length=LIMITS.TEXT_MAX)
    status: str = STATE.ACTIVE
    company_id: str | None = None


class DepartmentPatch(ApiModel):
    name: str | None = Field(default=None, min_length=1, max_length=LIMITS.NAME_MAX)
    description: str | None = Field(default=None, max_length=LIMITS.TEXT_MAX)
    status: str | None = None
