"""Bodies and responses of currencies, exchange rates and revaluation. Rates are `Decimal` (KWD for one unit)."""

import datetime as dt
from decimal import Decimal
from typing import Self

from pydantic import Field

from src.core.artifacts.constants.default import ACC_FX, STATE, ActiveStateName
from src.db.models._base import ApiModel
from src.db.models.accounts import AccExchangeRate, AccFxRevaluation, AccFxRevaluationLine

_RATE = dict(gt=0, max_digits=ACC_FX.RATE_DIGITS, decimal_places=ACC_FX.RATE_PLACES)


class CurrencyIn(ApiModel):
    code: str = Field(pattern=ACC_FX.CODE_PATTERN)
    name: str = Field(min_length=1, max_length=ACC_FX.NAME_MAX)
    decimals: int = Field(default=ACC_FX.DEFAULT_DECIMALS, ge=0, le=ACC_FX.DECIMALS_MAX)
    status: ActiveStateName = STATE.ACTIVE
    #: Optional: a rate from `rate_date` (default today), added with the currency.
    rate: Decimal | None = Field(default=None, **_RATE)
    rate_date: dt.date | None = None


class CurrencyOut(ApiModel):
    code: str
    name: str
    decimals: int
    status: str
    #: Latest rate and its date (None until a rate is added).
    rate: Decimal | None = None
    rate_date: dt.date | None = None


class RateIn(ApiModel):
    date: dt.date
    rate: Decimal = Field(**_RATE)


class RateOut(ApiModel):
    currency_code: str
    date: dt.date
    rate: Decimal
    created_by: str | None = None

    @classmethod
    def of(cls, row: AccExchangeRate) -> Self:
        return cls(currency_code=row.currency_code, date=row.rate_date, rate=row.rate, created_by=row.created_by)


class RevaluationIn(ApiModel):
    period_end: dt.date
    #: Month-end rate per currency; a currency left out takes the rate table's rate on `period_end`.
    rates: dict[str, Decimal] = {}


class RevaluationLineOut(ApiModel):
    doc_type: str
    doc_id: str
    doc_number: str
    party_name: str
    currency_code: str
    fx_balance: Decimal
    book_balance: Decimal
    closing_rate: Decimal
    revalued_balance: Decimal
    difference: Decimal

    @classmethod
    def of(cls, row: AccFxRevaluationLine, party_name: str) -> Self:
        return cls.model_validate(dict(row.model_dump(), party_name=party_name))


class RevaluationOut(ApiModel):
    id: str | None = None
    period_end: dt.date
    number: str | None = None
    status: str | None = None
    total_difference: Decimal
    document_count: int
    created_at: dt.datetime | None = None
    lines: list[RevaluationLineOut] = []

    @classmethod
    def of(cls, row: AccFxRevaluation, lines: list[RevaluationLineOut]) -> Self:
        return cls(
            id=row.id, period_end=row.period_end, number=row.number, status=row.status,
            total_difference=row.total_difference, document_count=row.document_count, created_at=row.creation_date,
            lines=lines,
        )  # fmt: skip


class FxIn(ApiModel):
    """Currency of a new or changed document. Left out: the party's currency (KWD unless set); rate left out: the
    rate table's on the document date."""

    currency_code: str | None = Field(default=None, pattern=ACC_FX.CODE_PATTERN)
    exchange_rate: Decimal | None = Field(default=None, **_RATE)


class FxOut(ApiModel):
    """Currency of a saved document; foreign amounts are None for KWD documents."""

    currency_code: str = ACC_FX.BASE
    exchange_rate: Decimal = Decimal(1)
    fx_total: Decimal | None = None
    fx_discount: Decimal | None = None
    fx_paid: Decimal | None = None
    fx_gain: Decimal | None = None


class FxLineOut(ApiModel):
    fx_rate: Decimal | None = None
    fx_amount: Decimal | None = None


def fx_fields(row: object) -> dict:
    """The FxOut fields of a document row (any of them it lacks stay default). Pure, no I/O."""
    names = FxOut.model_fields
    return {name: getattr(row, name) for name in names if getattr(row, name, None) is not None}


def fx_line_fields(row: object) -> dict:
    return {name: getattr(row, name, None) for name in FxLineOut.model_fields}


class RevaluationCancelIn(ApiModel):
    reason: str = Field(min_length=ACC_FX.REASON_MIN, max_length=ACC_FX.REASON_MAX)
