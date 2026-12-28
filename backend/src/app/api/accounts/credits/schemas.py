"""Bodies and responses of applying credits (ACCOUNTS_API 8.5)."""

import datetime as dt
from decimal import Decimal

from pydantic import Field

from src.core.artifacts.constants.default import ACC_CREDITS, ACC_FX, CreditSourceName
from src.db.models._base import ApiModel


class AvailableCredit(ApiModel):
    source: CreditSourceName
    id: str
    number: str
    date: dt.date
    #: Unused, in KWD.
    available: Decimal
    #: The credit's currency and rate; it applies only to documents in the same currency.
    currency_code: str = ACC_FX.BASE
    exchange_rate: Decimal = Decimal(1)
    #: Unused, in the credit's currency (None for KWD credits).
    fx_available: Decimal | None = None


class ApplyCreditIn(ApiModel):
    source: CreditSourceName
    source_id: str
    document_id: str
    amount: Decimal = Field(max_digits=ACC_CREDITS.MAX_DIGITS, decimal_places=ACC_CREDITS.PLACES)
