"""Item drill-down: purchases and sales of one item with averages; cost and margin only for users who may see them."""

import datetime as dt
from decimal import Decimal
from types import SimpleNamespace

import pytest

from src.app.api.accounts.reports import schemas as s
from src.app.api.accounts.reports import service
from src.core.exceptions import NotFoundError

ITEM = SimpleNamespace(id="itm-1", code="CAM-D4", name_en="Dome camera", name_ar="كاميرا", uom="pcs")


def _row(qty, amount, cost=None):
    return s.ItemActivityRowOut(
        date=dt.date(2026, 11, 1), doc_type="X", document_id="d", number="N", party_id="p", party_code="C",
        party_name="Party", qty=Decimal(qty), rate=Decimal(1), amount=Decimal(amount),
        cost=None if cost is None else Decimal(cost),
    )  # fmt: skip


@pytest.fixture
def data(monkeypatch):
    async def fetch_one(model, conds, tx=None):
        return ITEM

    async def fetch_all_as(model, sql, binds, name=None):
        if sql == service.ACC_REPORTS.SQL_ITEM_PURCHASES:
            return [_row("40", "730.000"), _row("-4", "-73.000")]
        return [_row("22", "561.000", "407.000"), _row("10", "260.000", "185.000")]

    monkeypatch.setattr(service.query, "fetch_one", fetch_one)
    monkeypatch.setattr(service.db, "fetch_all_as", fetch_all_as)


def _books(*perms):
    return SimpleNamespace(company_id="cmp-1", can=lambda p: p in perms)


async def test_totals_net_of_returns_and_averages(data):
    out = await service.item_activity(_books("accounts:viewMargin"), "itm-1", dt.date(2026, 9, 1), dt.date(2026, 12, 1))
    assert (out.purchased_qty, out.purchased_amount, out.avg_cost) == (
        Decimal(36),
        Decimal("657.000"),
        Decimal("18.250"),
    )
    assert (out.sold_qty, out.sold_amount, out.avg_price) == (Decimal(32), Decimal("821.000"), Decimal("25.656"))
    assert (out.cost, out.margin) == (Decimal("592.000"), Decimal("229.000"))


async def test_cost_hidden_without_margin_permission(data):
    out = await service.item_activity(_books(), "itm-1", dt.date(2026, 9, 1), dt.date(2026, 12, 1))
    assert out.cost is None and out.margin is None
    assert all(r.cost is None for r in out.sales)


async def test_unknown_item_is_404(monkeypatch):
    async def fetch_one(model, conds, tx=None):
        return None

    monkeypatch.setattr(service.query, "fetch_one", fetch_one)
    with pytest.raises(NotFoundError):
        await service.item_activity(_books(), "itm-x", dt.date(2026, 9, 1), dt.date(2026, 12, 1))
