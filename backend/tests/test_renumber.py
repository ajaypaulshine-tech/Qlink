"""Renumbering: Admin only, never inside the locked period, date order, and continuing from earlier numbers."""

import datetime as dt
from decimal import Decimal
from types import SimpleNamespace

import pytest

from src.app.api.accounts.renumber import schemas as s
from src.app.api.accounts.renumber import service
from src.core.exceptions import BadRequestError, ForbiddenError

SERIES = SimpleNamespace(doc_type="BANK_RECEIPT", label="Bank Receipts", prefix="BR-", padding=5, next_number=9)


def _books(role="ADMIN"):
    return SimpleNamespace(caller=SimpleNamespace(role=role), company_id="cmp-1", actor="admin@example.com")


def _doc(number, day, source="RECEIPT", status="POSTED"):
    return s.RenumberDoc(
        id=f"id-{number}", source=source, number=number, doc_date=dt.date(2026, 11, day), status=status,
        amount=Decimal("10.000"),
    )  # fmt: skip


@pytest.fixture
def books_with(monkeypatch):
    def setup(docs, lock=None):
        async def get_settings(books, tx=None):
            return SimpleNamespace(lock_date=lock)

        async def docs_of(books, doc_type, tx):
            return docs

        monkeypatch.setattr(service.engine, "get_settings", get_settings)
        monkeypatch.setattr(service, "_docs", docs_of)

    return setup


async def test_accountant_cannot_renumber():
    body = s.RenumberIn(doc_type="BANK_RECEIPT", date_from=dt.date(2026, 11, 1))
    with pytest.raises(ForbiddenError):
        await service.preview(_books("ACCOUNTANT"), body)


async def test_numbers_follow_date_order_after_the_earlier_ones(books_with):
    # BR-00002 is dated before the start date and keeps its number; the rest are put in date order from BR-00003,
    # a Money in voucher and a cancelled receipt included.
    books_with([
        _doc("BR-00002", 1),
        _doc("BR-00007", 5, status="CANCELLED"),
        _doc("BR-00004", 9, source="MONEY_IN"),
        _doc("BR-00003", 12),
    ])  # fmt: skip
    plan = await service._plan(
        _books(), s.RenumberIn(doc_type="BANK_RECEIPT", date_from=dt.date(2026, 11, 2)), SERIES, None
    )
    assert [(r.old_number, r.new_number) for r in plan.rows] == [
        ("BR-00007", "BR-00003"), ("BR-00004", "BR-00004"), ("BR-00003", "BR-00005"),
    ]  # fmt: skip
    assert plan.changed == 2
    assert plan.next_number == 6


async def test_start_number_below_earlier_numbers_is_refused(books_with):
    books_with([_doc("BR-00010", 1), _doc("BR-00011", 5)])
    body = s.RenumberIn(doc_type="BANK_RECEIPT", date_from=dt.date(2026, 11, 2), start_number=5)
    with pytest.raises(BadRequestError):
        await service._plan(_books(), body, SERIES, None)


async def test_locked_period_is_refused(books_with):
    books_with([_doc("BR-00001", 5)], lock=dt.date(2026, 11, 30))
    body = s.RenumberIn(doc_type="BANK_RECEIPT", date_from=dt.date(2026, 11, 2))
    with pytest.raises(BadRequestError):
        await service._plan(_books(), body, SERIES, None)


def test_sequence_reads_only_this_series():
    assert service._sequence("BR-00042", "BR-") == 42
    assert service._sequence("AS-2291", "BR-") == 0
    assert service._sequence("BR-12A", "BR-") == 0
