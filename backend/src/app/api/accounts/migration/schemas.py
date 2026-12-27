"""Bodies and responses of the legacy data import (ACCOUNTS_API 12).

Rows are deliberately loose (every field optional, any type): a bad cell must come back as a row problem in
the check, never as a 422 that hides the other rows."""

from typing import Any

from src.db.models._base import ApiModel


class ImportRowIn(ApiModel):
    """One row of any import kind; each kind reads the fields it needs."""

    code: Any = None
    name: Any = None
    contact_person: Any = None
    phone: Any = None
    email: Any = None
    payment_terms_days: Any = None
    address: Any = None
    registration_no: Any = None
    opening_balance: Any = None
    name_en: Any = None
    name_ar: Any = None
    kind: Any = None
    uom: Any = None
    purchase_price: Any = None
    selling_price: Any = None
    opening_qty: Any = None
    opening_rate: Any = None
    party_code: Any = None
    number: Any = None
    date: Any = None
    due_date: Any = None
    amount: Any = None
    reference: Any = None
    item_code: Any = None
    qty: Any = None
    rate: Any = None
    debit: Any = None
    credit: Any = None
    status: Any = None
    invoice_number: Any = None


class ImportIn(ApiModel):
    rows: list[ImportRowIn]


class RowCheckOut(ApiModel):
    index: int
    errors: list[str]
    note: str | None = None


class ImportCheckOut(ApiModel):
    rows: list[RowCheckOut]
    valid: int
    invalid: int
    summary: str


class ImportResultOut(ApiModel):
    imported: int
