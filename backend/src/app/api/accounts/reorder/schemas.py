"""Bodies and responses of reorder alerts. Quantities and money are `Decimal`: JSON strings with three places."""

import datetime as dt
from decimal import Decimal

from pydantic import Field

from src.core.artifacts.constants.default import ACC_REORDER, ACC_SETUP
from src.db.models._base import ApiModel


class LowStockItem(ApiModel):
    item_id: str
    code: str
    name_en: str
    uom: str
    stock_qty: Decimal
    on_order_qty: Decimal
    reorder_level: Decimal
    reorder_qty: Decimal | None = None
    suggested_qty: Decimal
    rate: Decimal
    vendor_id: str | None = None
    vendor_name: str | None = None


class OrderLineIn(ApiModel):
    item_id: str
    vendor_id: str
    qty: Decimal = Field(gt=0, max_digits=ACC_SETUP.MAX_DIGITS)
    rate: Decimal = Field(ge=0, max_digits=ACC_SETUP.MAX_DIGITS)


class OrdersIn(ApiModel):
    lines: list[OrderLineIn] = Field(max_length=ACC_REORDER.LINES_MAX)
    expected_date: dt.date | None = None


class CreatedOrder(ApiModel):
    id: str
    number: str
    vendor_id: str
    lines: int
