"""Bodies and responses of payment reminders. Money is `Decimal`: JSON strings with three places."""

import datetime as dt
from decimal import Decimal

from pydantic import Field

from src.core.artifacts.constants.default import ACC_REMINDERS, ReminderChannelName
from src.db.models._base import ApiModel


class SettingsIn(ApiModel):
    days_before: int = Field(ge=0, le=ACC_REMINDERS.DAYS_MAX)
    repeat_days: int = Field(ge=1, le=ACC_REMINDERS.DAYS_MAX)
    #: Empty = the standard text.
    message: str | None = Field(default=None, max_length=ACC_REMINDERS.MESSAGE_MAX)


class SettingsOut(ApiModel):
    days_before: int
    repeat_days: int
    message: str
    default_message: str


class DueInvoice(ApiModel):
    id: str
    number: str
    doc_date: dt.date
    due_date: dt.date
    balance: Decimal
    #: Negative while not yet due.
    days_overdue: int


class DueCustomer(ApiModel):
    customer_id: str
    code: str
    name: str
    contact_person: str | None = None
    phone: str | None = None
    total_due: Decimal
    overdue_amount: Decimal
    max_days_overdue: int
    invoices: list[DueInvoice]
    last_reminded_on: dt.date | None = None
    last_channel: str | None = None
    reminder_count: int = 0
    #: True when never reminded, or the repeat interval has passed since the last reminder.
    due_now: bool


class ReminderList(ApiModel):
    as_of: dt.date
    customers: list[DueCustomer]


class ReminderIn(ApiModel):
    customer_id: str
    channel: ReminderChannelName
    note: str | None = Field(default=None, max_length=ACC_REMINDERS.NOTE_MAX)
