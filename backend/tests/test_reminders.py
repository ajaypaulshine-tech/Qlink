"""Payment reminders: open invoices grouped per customer, overdue days, and the repeat interval after a reminder."""

import datetime as dt
from decimal import Decimal
from types import SimpleNamespace

from src.app.api.accounts.reminders import service

TODAY = dt.date(2026, 12, 28)
CUSTOMERS = {
    "c1": SimpleNamespace(id="c1", code="C-1", name="Gulf Star", contact_person="Ali", phone="99887766"),
    "c2": SimpleNamespace(id="c2", code="C-2", name="Al Bahar", contact_person=None, phone=None),
}


def _inv(number, customer, due, total, paid="0"):
    return SimpleNamespace(
        id=number, number=number, customer_id=customer, doc_date=due - dt.timedelta(days=30), due_date=due,
        total=Decimal(total), paid=Decimal(paid),
    )  # fmt: skip


def _rem(customer, days_ago):
    return SimpleNamespace(
        customer_id=customer, sent_on=TODAY - dt.timedelta(days=days_ago), channel="WHATSAPP", creation_date=None
    )


INVOICES = [
    _inv("INV-1", "c1", TODAY - dt.timedelta(days=40), "500.000", "200.000"),
    _inv("INV-2", "c1", TODAY + dt.timedelta(days=2), "120.500"),
    _inv("INV-3", "c2", TODAY - dt.timedelta(days=5), "80.000"),
]


def test_customers_are_listed_most_overdue_first_with_their_balances():
    rows = service.build_list(INVOICES, CUSTOMERS, [], TODAY, 7)
    assert [r.code for r in rows] == ["C-1", "C-2"]
    first = rows[0]
    assert (first.total_due, first.overdue_amount) == (Decimal("420.500"), Decimal("300.000"))
    assert first.max_days_overdue == 40
    assert [i.days_overdue for i in first.invoices] == [40, -2]
    assert all(r.due_now for r in rows)


def test_a_customer_reminded_recently_waits_for_the_repeat_interval():
    rows = service.build_list(INVOICES, CUSTOMERS, [_rem("c1", 3), _rem("c1", 20)], TODAY, 7)
    assert [r.code for r in rows] == ["C-2", "C-1"]  # due-now customers come first
    held = rows[1]
    assert (held.due_now, held.reminder_count, held.last_reminded_on) == (False, 2, TODAY - dt.timedelta(days=3))
    assert service.build_list(INVOICES, CUSTOMERS, [_rem("c1", 7)], TODAY, 7)[0].due_now is True
