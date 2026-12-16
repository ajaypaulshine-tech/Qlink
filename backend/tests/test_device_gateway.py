"""A repeat tap is matched only inside the punching device's own sub company (device_gateway._near_duplicate)."""

import datetime as dt

from src.app.api.device_gateway import service as gateway
from src.core.artifacts.constants.default import COL


def _capture(monkeypatch) -> list[dict]:
    """Replaces query.exists; returns each call's conditions as {column: value}."""
    calls: list[dict] = []

    async def exists(model, conds, tx=None):
        calls.append({c.column: c.value for c in conds if c is not None})
        return False

    monkeypatch.setattr(gateway.query, "exists", exists)
    return calls


async def test_duplicate_check_stays_in_the_device_sub_company(monkeypatch):
    calls = _capture(monkeypatch)
    device = {COL.ID: "dev-a", COL.COMPANY_ID: "cmp-a", COL.SUB_COMPANY_ID: "sub-a"}
    await gateway._near_duplicate(device, "1", dt.datetime(2026, 12, 16, 9, 0), True)
    assert calls[0][COL.SUB_COMPANY_ID] == "sub-a"
    assert calls[0][COL.EMPLOYEE_CODE] == "1"
    assert COL.DEVICE_ID not in calls[0]


async def test_unallocated_device_only_matches_its_own_punches(monkeypatch):
    calls = _capture(monkeypatch)
    device = {COL.ID: "dev-x", COL.COMPANY_ID: None, COL.SUB_COMPANY_ID: None}
    await gateway._near_duplicate(device, "1", dt.datetime(2026, 12, 16, 9, 0), False)
    assert calls[0][COL.DEVICE_ID] == "dev-x"
    assert COL.SUB_COMPANY_ID not in calls[0]
