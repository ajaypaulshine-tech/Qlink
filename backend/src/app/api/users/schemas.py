"""Bodies and filters of /users."""

from pydantic import Field

from src.app.api.common.schemas import ListParams
from src.core.artifacts.constants.default import LIMITS, STATE
from src.db.models._base import ApiModel


class UserListParams(ListParams):
    role: str | None = None
    company_id: str | None = None
    sub_company_id: str | None = None


class UserIn(ApiModel):
    first_name: str = Field(min_length=1, max_length=LIMITS.NAME_MAX)
    last_name: str = Field(min_length=1, max_length=LIMITS.NAME_MAX)
    email: str = Field(min_length=1, max_length=LIMITS.NAME_MAX)
    phone: str | None = None
    username: str = Field(min_length=1, max_length=LIMITS.CODE_MAX)
    password: str = Field(min_length=LIMITS.PASSWORD_MIN, max_length=LIMITS.NAME_MAX)
    role: str
    company_id: str | None = None
    sub_company_id: str | None = None
    status: str = STATE.ACTIVE


class ProfilePatch(ApiModel):
    """What a signed-in user may change about themselves: not role, organisation, status or sign-in name."""

    first_name: str | None = Field(default=None, min_length=1, max_length=LIMITS.NAME_MAX)
    last_name: str | None = Field(default=None, min_length=1, max_length=LIMITS.NAME_MAX)
    phone: str | None = None


class UserPatch(ApiModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=LIMITS.NAME_MAX)
    last_name: str | None = Field(default=None, min_length=1, max_length=LIMITS.NAME_MAX)
    email: str | None = Field(default=None, min_length=1, max_length=LIMITS.NAME_MAX)
    phone: str | None = None
    username: str | None = Field(default=None, min_length=1, max_length=LIMITS.CODE_MAX)
    password: str | None = Field(default=None, min_length=LIMITS.PASSWORD_MIN, max_length=LIMITS.NAME_MAX)
    status: str | None = None
