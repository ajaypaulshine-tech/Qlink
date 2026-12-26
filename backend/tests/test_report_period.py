"""A report range that ends before it starts is refused, instead of coming back as an empty report."""

import datetime as dt

import pytest

from src.app.api.accounts.ledger import service as ledger
from src.app.api.accounts.reports import service
from src.core.exceptions import BadRequestError

JAN, DEC = dt.date(2026, 1, 1), dt.date(2026, 12, 26)


@pytest.mark.parametrize("date_from, date_to", [(JAN, DEC), (DEC, DEC), (None, DEC), (JAN, None), (None, None)])
def test_ordered_or_open_ranges_pass(date_from, date_to):
    ledger.check_period(date_from, date_to)


def test_reversed_range_is_refused():
    with pytest.raises(BadRequestError, match="From date must be on or before the To date"):
        ledger.check_period(DEC, JAN)


@pytest.mark.parametrize(
    "call",
    [
        lambda: service.profit_and_loss(None, DEC, JAN),
        lambda: service.stock(None, DEC, JAN),
        lambda: service.analysis(None, "sales", "party", DEC, JAN),
        lambda: service.expense_tags(None, DEC, JAN),
        lambda: service.item_activity(None, "itm-1", DEC, JAN),
        lambda: ledger.trial_balance(None, DEC, JAN),
        lambda: ledger.entries(None, DEC, JAN, None, None),
    ],
)
async def test_every_range_report_checks_before_reading(call):
    # No books are passed: the check must run before anything touches the database.
    with pytest.raises(BadRequestError):
        await call()
