"""Bodies and responses of document renumbering (journal vouchers, payments, receipts)."""

import datetime as dt
from decimal import Decimal

from pydantic import BaseModel, Field

from src.core.artifacts.constants.default import RenumberSeriesName
from src.db.models._base import ApiModel


class RenumberIn(ApiModel):
    doc_type: RenumberSeriesName
    #: Documents dated on or after this are renumbered, in date order; earlier ones keep their numbers.
    date_from: dt.date
    #: First new number; by default one more than the highest number used before `date_from`.
    start_number: int | None = Field(default=None, ge=1)


class RenumberDoc(BaseModel):
    """One document of the series, as SQL_DOCS returns it."""

    id: str
    source: str
    number: str
    doc_date: dt.date
    status: str
    amount: Decimal
    description: str | None = None


class RenumberRowOut(ApiModel):
    id: str
    source: str
    description: str | None = None
    doc_date: dt.date
    status: str
    amount: Decimal
    old_number: str
    new_number: str


class RenumberPlanOut(ApiModel):
    doc_type: str
    label: str
    prefix: str
    date_from: dt.date
    start_number: int
    #: Number the series will give the next new document after the run.
    next_number: int
    #: Documents whose number would change (the rest already have the right one).
    changed: int
    rows: list[RenumberRowOut]


class RenumberResultOut(ApiModel):
    run_id: str | None = None
    changed: int
    next_number: int


class RenumberHistoryOut(ApiModel):
    run_id: str
    doc_type: str
    source_id: str
    doc_date: dt.date
    old_number: str
    new_number: str
    created_by: str | None = None
    creation_date: dt.datetime | None = None
