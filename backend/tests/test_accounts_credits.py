"""Unused credit is applied to a new invoice or bill when it is posted (credits.auto_apply)."""

import datetime as dt
from decimal import Decimal

from src.app.api.accounts.credits import schemas as s
from src.app.api.accounts.credits import service as credits
from src.core.artifacts.constants.default import ACC_CREDITS, ACC_SETUP, ACCOUNTS


def _credit(source: str, credit_id: str, number: str, day: int, available: str) -> s.AvailableCredit:
    return s.AvailableCredit(
        source=source, id=credit_id, number=number, date=dt.date(2026, 12, day), available=Decimal(available)
    )


def _stub(monkeypatch, found: list[s.AvailableCredit]) -> list[dict]:
    """Replaces the database calls; returns the allocations auto_apply asked for."""
    allocations: list[dict] = []

    async def available(books, kind, party_id):
        return found

    async def lock(tx, books, model, row_id):
        return None

    async def allocate(tx, books, **kwargs):
        allocations.append(kwargs)

    monkeypatch.setattr(credits, "_available", available)
    monkeypatch.setattr(credits, "_lock", lock)
    monkeypatch.setattr(credits.engine, "allocate", allocate)
    return allocations


async def test_purchase_return_settles_next_bill(monkeypatch):
    allocations = _stub(monkeypatch, [_credit(ACC_CREDITS.SOURCE_PURCHASE_RETURN, "r3", "PR-0003", 1, "40")])
    applied = await credits.auto_apply(None, None, ACC_SETUP.KIND_VENDOR, "v1", "b5", Decimal("100"))
    assert allocations == [
        dict(
            payment_type=ACCOUNTS.ALLOC_PURCHASE_RETURN, payment_id="r3", document_type=ACCOUNTS.DOC_BILL,
            document_id="b5", amount=Decimal("40"), fx_amount=None,
        )
    ]  # fmt: skip
    assert "PR-0003" in applied


async def test_oldest_credit_first_and_never_more_than_outstanding(monkeypatch):
    allocations = _stub(
        monkeypatch,
        [
            _credit(ACC_CREDITS.SOURCE_PAYMENT, "p1", "VP-0001", 1, "30"),
            _credit(ACC_CREDITS.SOURCE_PURCHASE_RETURN, "r2", "PR-0002", 2, "50"),
            _credit(ACC_CREDITS.SOURCE_PURCHASE_RETURN, "r4", "PR-0004", 3, "20"),
        ],
    )
    await credits.auto_apply(None, None, ACC_SETUP.KIND_VENDOR, "v1", "b5", Decimal("60"))
    assert [(a["payment_id"], a["amount"]) for a in allocations] == [("p1", Decimal("30")), ("r2", Decimal("30"))]


async def test_customer_credit_note_settles_invoice(monkeypatch):
    allocations = _stub(monkeypatch, [_credit(ACC_CREDITS.SOURCE_CREDIT_NOTE, "c1", "CN-0001", 1, "15")])
    await credits.auto_apply(None, None, ACC_SETUP.KIND_CUSTOMER, "cu1", "i9", Decimal("15"))
    assert allocations[0]["document_type"] == ACCOUNTS.DOC_INVOICE
    assert allocations[0]["payment_type"] == ACCOUNTS.ALLOC_CREDIT_NOTE


async def test_nothing_to_apply(monkeypatch):
    allocations = _stub(monkeypatch, [])
    assert await credits.auto_apply(None, None, ACC_SETUP.KIND_VENDOR, "v1", "b5", Decimal("10")) is None
    assert allocations == []
