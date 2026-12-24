"""Employee and vehicle tags on expense lines: only the books' own employees and active vehicles may be used."""

from types import SimpleNamespace

import pytest

from src.app.api.accounts import engine
from src.core.exceptions import BadRequestError

BOOKS = SimpleNamespace(company_id="cmp-1")
CAR = SimpleNamespace(id="veh-1", code="12-34567", status="ACTIVE")
FUEL = SimpleNamespace(type="EXPENSE", name="Fuel")
PREPAID = SimpleNamespace(type="ASSET", name="Prepaid Expenses")


def _db(monkeypatch, *, employee: bool = True, vehicle: SimpleNamespace | None = CAR) -> list:
    asked = []

    async def exists(model, conds, tx=None):
        asked.append(conds)
        return employee

    async def fetch_one(model, conds, tx=None):
        asked.append(conds)
        return vehicle

    monkeypatch.setattr(engine.query, "exists", exists)
    monkeypatch.setattr(engine.query, "fetch_one", fetch_one)
    return asked


async def test_no_tags_reads_nothing(monkeypatch):
    asked = _db(monkeypatch)
    tags = await engine.expense_tags(None, BOOKS, FUEL, "", None, "Line 1")
    assert (tags.employee_id, tags.vehicle_id, asked) == (None, None, [])


async def test_both_tags_are_checked_in_the_books_company(monkeypatch):
    asked = _db(monkeypatch)
    tags = await engine.expense_tags(None, BOOKS, FUEL, "emp-1", "veh-1", "Line 1")
    assert (tags.employee_id, tags.vehicle_id) == ("emp-1", "veh-1")
    assert all("cmp-1" in repr(conds) for conds in asked)


async def test_unknown_employee_is_refused(monkeypatch):
    _db(monkeypatch, employee=False)
    with pytest.raises(BadRequestError, match="employee not found"):
        await engine.expense_tags(None, BOOKS, FUEL, "emp-x", None, "Line 2")


async def test_inactive_vehicle_is_refused(monkeypatch):
    _db(monkeypatch, vehicle=SimpleNamespace(id="veh-2", code="55-11111", status="INACTIVE"))
    with pytest.raises(BadRequestError, match="55-11111 is inactive"):
        await engine.expense_tags(None, BOOKS, FUEL, None, "veh-2", "Line 1")


async def test_non_expense_account_cannot_be_tagged(monkeypatch):
    asked = _db(monkeypatch)
    with pytest.raises(BadRequestError, match="Prepaid Expenses is not an expense account"):
        await engine.expense_tags(None, BOOKS, PREPAID, "emp-1", None, "Other account")
    assert asked == []


async def test_untagged_non_expense_line_is_fine(monkeypatch):
    _db(monkeypatch)
    tags = await engine.expense_tags(None, BOOKS, PREPAID, None, None, "Line 2")
    assert (tags.employee_id, tags.vehicle_id) == (None, None)
