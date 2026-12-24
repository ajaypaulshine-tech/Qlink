"""Document headers: Accounts serves the caller's own company, so Accountants (kept out of /companies) print it too."""

from types import SimpleNamespace

import pytest

from src.app.api.accounts.setup import service
from src.core.exceptions import NotFoundError

COMPANY = SimpleNamespace(
    id="cmp-1", name="Al Sanabel", registration_number="CR-1", email="a@b.example", phone="+965 1",
    address="Block 1", city="Kuwait City", state=None, country="Kuwait",
)  # fmt: skip


async def test_reads_only_the_books_company(monkeypatch):
    asked = []

    async def fetch_one(model, conds, tx=None):
        asked.append(conds)
        return COMPANY

    monkeypatch.setattr(service.query, "fetch_one", fetch_one)
    out = await service.print_company(SimpleNamespace(company_id="cmp-1"))
    assert (out.name, out.phone, out.country) == ("Al Sanabel", "+965 1", "Kuwait")
    assert "cmp-1" in repr(asked[0])


async def test_missing_company_is_404(monkeypatch):
    async def fetch_one(model, conds, tx=None):
        return None

    monkeypatch.setattr(service.query, "fetch_one", fetch_one)
    with pytest.raises(NotFoundError):
        await service.print_company(SimpleNamespace(company_id="cmp-x"))
