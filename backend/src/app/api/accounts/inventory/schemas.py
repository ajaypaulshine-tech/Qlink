"""Bodies and responses of stock adjustments (ACCOUNTS_API 8.4)."""

import datetime as dt
from decimal import Decimal

from pydantic import Field

from src.core.artifacts.constants.default import ACC_INVENTORY
from src.db.models._base import ApiModel


class AdjustmentLineIn(ApiModel):
    item_id: str
    qty: Decimal = Field(max_digits=ACC_INVENTORY.MAX_DIGITS, decimal_places=ACC_INVENTORY.PLACES)
    unit_cost: Decimal | None = Field(
        default=None, max_digits=ACC_INVENTORY.MAX_DIGITS, decimal_places=ACC_INVENTORY.PLACES
    )


class AdjustmentIn(ApiModel):
    date: dt.date
    reason: str = Field(max_length=ACC_INVENTORY.REASON_MAX)
    notes: str | None = Field(default=None, max_length=ACC_INVENTORY.NOTES_MAX)
    lines: list[AdjustmentLineIn]


class CancelIn(ApiModel):
    reason: str = Field(max_length=ACC_INVENTORY.REASON_MAX)


class AdjustmentLineOut(ApiModel):
    id: str
    item_id: str
    item_code: str
    name_en: str
    name_ar: str
    uom: str
    qty: Decimal
    unit_cost: Decimal
    value: Decimal


class AdjustmentOut(ApiModel):
    id: str
    number: str
    date: dt.date
    reason: str
    notes: str | None = None
    lines: list[AdjustmentLineOut]
    total: Decimal
    status: str
    created_at: dt.datetime | None = None
    created_by: str | None = None
    cancelled_at: dt.datetime | None = None
    cancel_reason: str | None = None
