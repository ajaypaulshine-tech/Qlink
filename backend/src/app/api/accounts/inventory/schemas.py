"""Bodies and responses of stock adjustments (ACCOUNTS_API 8.4) and material issues to jobs."""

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


class IssueLineIn(ApiModel):
    """A stock item (`item_id`, leaves the store at average cost) or a custom item (no `item_id`: `description`,
    `uom` and either `unit_cost` or `value`, the cost to the job)."""

    item_id: str | None = None
    description: str | None = Field(default=None, max_length=ACC_INVENTORY.CUSTOM_NAME_MAX)
    uom: str | None = Field(default=None, max_length=ACC_INVENTORY.UOM_MAX)
    qty: Decimal = Field(gt=0, max_digits=ACC_INVENTORY.MAX_DIGITS, decimal_places=ACC_INVENTORY.PLACES)
    unit_cost: Decimal | None = Field(
        default=None, ge=0, max_digits=ACC_INVENTORY.MAX_DIGITS, decimal_places=ACC_INVENTORY.PLACES
    )
    value: Decimal | None = Field(
        default=None, ge=0, max_digits=ACC_INVENTORY.MAX_DIGITS, decimal_places=ACC_INVENTORY.PLACES
    )


class IssueIn(ApiModel):
    date: dt.date
    job_id: str
    issued_to: str | None = Field(default=None, max_length=ACC_INVENTORY.ISSUED_TO_MAX)
    notes: str | None = Field(default=None, max_length=ACC_INVENTORY.NOTES_MAX)
    #: Credited for custom lines; defaults to Direct Job Expenses, which moves the cost onto the job.
    cost_account_id: str | None = None
    lines: list[IssueLineIn]


class IssueLineOut(ApiModel):
    id: str
    item_id: str | None = None
    item_code: str | None = None
    name_en: str
    name_ar: str | None = None
    uom: str
    qty: Decimal
    unit_cost: Decimal
    value: Decimal
    custom: bool


class IssueOut(ApiModel):
    id: str
    number: str
    date: dt.date
    job_id: str
    issued_to: str | None = None
    notes: str | None = None
    cost_account_id: str | None = None
    lines: list[IssueLineOut]
    total: Decimal
    status: str
    created_at: dt.datetime | None = None
    created_by: str | None = None
    cancelled_at: dt.datetime | None = None
    cancel_reason: str | None = None
