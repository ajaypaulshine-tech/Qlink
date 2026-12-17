"""Password resets through /users: someone else's only; your own goes through change password."""

from types import SimpleNamespace

import pytest

from src.app.api.users import service as users
from src.app.api.users.schemas import UserPatch
from src.core.exceptions import ForbiddenError


async def test_admin_cannot_reset_their_own_password_here(monkeypatch):
    async def get_user(caller, user_id):
        return SimpleNamespace(id=user_id, full_name="Self", role="ADMIN", company_id="cmp-a")

    monkeypatch.setattr(users, "get_user", get_user)
    caller = SimpleNamespace(user_id="usr-1", actor="me@example.com")
    with pytest.raises(ForbiddenError):
        await users.update_user(caller, "usr-1", UserPatch(password="NewPass123"))
