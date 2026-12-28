"""Reorder alerts: what is on order counts as stock, the suggested quantity, and item updates that leave the
reorder fields alone when a client does not send them."""

from decimal import Decimal
from types import SimpleNamespace

from src.app.api.accounts.reorder import service
from src.app.api.accounts.setup import schemas as setup

D = Decimal


def _item(level, stock, qty=None):
    level = None if level is None else D(level)
    return SimpleNamespace(reorder_level=level, reorder_qty=qty and D(qty), stock_qty=D(stock))


def test_an_item_is_listed_only_when_stock_plus_on_order_is_at_or_below_its_level():
    assert service.suggestion(_item(None, "0"), D(0)) is None
    assert service.suggestion(_item("10", "11"), D(0)) is None
    assert service.suggestion(_item("10", "4"), D(6)) is not None  # 4 in stock + 6 on order = the level
    assert service.suggestion(_item("10", "4"), D(7)) is None


def test_the_suggestion_is_the_reorder_quantity_or_a_refill_to_twice_the_level():
    assert service.suggestion(_item("10", "3", qty="50"), D(0)) == D("50.000")
    assert service.suggestion(_item("10", "3"), D(2)) == D("15.000")  # 20 - (3 + 2)
    assert service.suggestion(_item("0", "0"), D(0)) == D("1.000")  # never zero


def test_reorder_fields_left_out_of_an_item_request_are_not_sent_to_the_update():
    body = setup.ItemIn(code="CAM", name_en="Camera", name_ar="كاميرا", kind="STOCK")
    assert not body.model_fields_set & {"reorder_level", "reorder_qty", "preferred_vendor_id"}
    sent = setup.ItemIn(code="CAM", name_en="Camera", name_ar="كاميرا", kind="STOCK", reorderLevel="5")
    assert sent.model_fields_set & {"reorder_level", "reorder_qty", "preferred_vendor_id"} == {"reorder_level"}
