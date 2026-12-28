"""Employees and departments are shared by Time Management and Accounts: either module on is enough."""

from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest

from src.app.api.common import modules
from src.app.api.employees import service as employees
from src.core.artifacts.constants.default import EMPLOYEES, MODULES, STATE
from src.core.exceptions import BadRequestError, FeatureDisabledError

CALLER = SimpleNamespace(is_platform=False, company_id="cmp-1", actor="hr@example.com")


def _on(monkeypatch, *keys: str) -> None:
    async def feature_enabled(company_id, key):
        return key in keys

    monkeypatch.setattr(modules, "feature_enabled", feature_enabled)


@pytest.mark.parametrize("enabled", [(MODULES.TIME,), (MODULES.ACCOUNTS,), (MODULES.TIME, MODULES.ACCOUNTS)])
async def test_either_module_is_enough(monkeypatch, enabled):
    _on(monkeypatch, *enabled)
    await modules.assert_any_feature(CALLER, MODULES.ORGANISATION)


async def test_neither_module_is_refused(monkeypatch):
    _on(monkeypatch)
    with pytest.raises(FeatureDisabledError, match="Time Management or Accounts is not enabled"):
        await modules.assert_any_feature(CALLER, MODULES.ORGANISATION)


# An Accounts-only company cannot manage shifts, so an employee added without one gets the sub company's default.

SUB = SimpleNamespace(id="sub-1", company_id="cmp-1")
GENERAL = SimpleNamespace(id="sft-new", name=EMPLOYEES.DEFAULT_SHIFT_NAME, sub_company_id="sub-1", status=STATE.ACTIVE)


def _shifts(monkeypatch, existing: list) -> list:
    inserted: list = []

    async def fetch_all(model, conds, **kw):
        return existing

    async def fetch_one(model, conds, **kw):
        return GENERAL

    async def insert(model, values, **kw):
        inserted.append(values)

    async def record(*a, **kw):
        return None

    @asynccontextmanager
    async def transaction():
        yield None

    monkeypatch.setattr(employees.query, "fetch_all", fetch_all)
    monkeypatch.setattr(employees.query, "fetch_one", fetch_one)
    monkeypatch.setattr(employees.query, "insert", insert)
    monkeypatch.setattr(employees.activity, "record", record)
    monkeypatch.setattr(employees.db, "transaction", transaction)
    return inserted


async def test_accounts_only_uses_an_existing_shift(monkeypatch):
    _on(monkeypatch, MODULES.ACCOUNTS)
    day = SimpleNamespace(id="sft-day")
    inserted = _shifts(monkeypatch, [day])
    assert await employees._resolve_shift(CALLER, None, SUB) is day
    assert inserted == []


async def test_accounts_only_creates_the_general_shift(monkeypatch):
    _on(monkeypatch, MODULES.ACCOUNTS)
    inserted = _shifts(monkeypatch, [])
    assert await employees._resolve_shift(CALLER, None, SUB) is GENERAL
    (values,) = inserted
    assert values["name"] == EMPLOYEES.DEFAULT_SHIFT_NAME
    assert (values["start_time"], values["end_time"]) == (EMPLOYEES.DEFAULT_SHIFT_START, EMPLOYEES.DEFAULT_SHIFT_END)
    assert values["sub_company_id"] == SUB.id and values["company_id"] == SUB.company_id
    assert values["total_work_minutes"] == 8 * 60


async def test_time_still_requires_a_shift(monkeypatch):
    _on(monkeypatch, MODULES.TIME, MODULES.ACCOUNTS)
    _shifts(monkeypatch, [])
    with pytest.raises(BadRequestError, match=EMPLOYEES.MSG_SELECT_SHIFT):
        await employees._resolve_shift(CALLER, None, SUB)
