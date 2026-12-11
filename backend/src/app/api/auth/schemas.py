"""Request and response bodies of /auth."""

from pydantic import Field

from src.core.artifacts.constants.default import AUTH
from src.db.models._base import ApiModel


class LoginIn(ApiModel):
    email: str
    password: str


class ChangePasswordIn(ApiModel):
    current_password: str
    new_password: str = Field(min_length=AUTH.PASSWORD_MIN_LENGTH)


class AuthUser(ApiModel):
    """`user` of the login response and of /auth/me (spec 3)."""

    id: str
    email: str
    first_name: str
    last_name: str
    role: str
    company_id: str | None = None
    company_name: str | None = None
    sub_company_id: str | None = None
    sub_company_name: str | None = None
    is_active: bool


class LoginOut(ApiModel):
    token: str
    user: AuthUser
