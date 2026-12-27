"""Data import of history: paid (closed) invoices and old quotations. Neither posts to the ledger or touches a
customer's opening balance; a CONVERTED quotation is linked both ways to the invoice it became."""

import datetime as dt
from contextlib import asynccontextmanager
from decimal import Decimal
from types import SimpleNamespace

import pytest

from src.app.api.accounts.migration import schemas as s
from src.app.api.accounts.migration import service
from src.core.exceptions import BadRequestError
from src.db.models.accounts import AccQuotation, AccSalesInvoice

ITEMS = {
    "cam-dome-4mp": SimpleNamespace(
        id="itm-1", code="CAM-DOME-4MP", name_en="4MP Dome Camera", name_ar="كاميرا قبة", uom="pcs", kind="STOCK",
        selling_price=Decimal("18.750"), purchase_price=Decimal("12.500"),
    ),
}  # fmt: skip
CLOSED = service.ACC_MIGRATION.CLOSED_INVOICES
QUOTES = service.ACC_MIGRATION.QUOTATIONS


def _invoice(number="INV-9", customer="cus-1", quotation_id=None):
    return SimpleNamespace(id="inv-9", number=number, customer_id=customer, quotation_id=quotation_id)


def _ctx(invoices=(), quotation_numbers=(), opening=Decimal(0), series=None):
    series = series or {}
    return service.Context(
        customers=[SimpleNamespace(id="cus-1", code="C-1001", name="Gulf Star", opening_balance=opening)],
        vendors=[], items=ITEMS, accounts=[], invoice_numbers={i.number.lower() for i in invoices},
        invoices={i.number.lower(): i for i in invoices}, quotation_numbers=set(quotation_numbers), bill_refs=set(),
        series=series,
        today=dt.date(2026, 12, 24),
    )  # fmt: skip


def _inv(number="OLD-1", **cells):
    head = dict(party_code="C-1001", number=number, date="2025-03-01", due_date="2025-04-01")
    return s.ImportRowIn(**{**head, **cells})


def _qt(number="QT-OLD-1", **cells):
    head = dict(party_code="C-1001", number=number, date="2025-02-01", due_date="2025-03-01", status="ACCEPTED")
    return s.ImportRowIn(**{**head, "item_code": "CAM-DOME-4MP", "qty": "2", **cells})


# ── Closed invoices: checks ──────────────────────────────────────────────────


def test_closed_invoice_is_paid_in_full_and_summed_by_its_total():
    result = service._run_checks(_ctx(), CLOSED, [_inv(item_code="CAM-DOME-4MP", qty="4"), _inv("OLD-2", amount="50")])
    assert result.invalid == 0
    assert result.summary == "2 documents, 125.000 KWD"
    assert result.rows[0].note == (
        "Paid in full in the old system: no amount due and no ledger entry; 1 item line(s), total 75.000 KWD"
    )


def test_closed_invoice_amount_must_match_its_lines_and_leaves_the_opening_balance_alone():
    ctx = _ctx(opening=Decimal("300"))
    result = service._run_checks(ctx, CLOSED, [_inv(item_code="CAM-DOME-4MP", qty="4", amount="70")])
    assert result.rows[0].errors == [
        "Amount 70.000 KWD differs from the item total 75.000 KWD; leave it blank or match it"
    ]
    ok = service._run_checks(ctx, CLOSED, [_inv(amount="10")])
    assert "Replaces" not in (ok.rows[0].note or "")


def test_closed_invoice_number_already_in_the_books_is_refused():
    result = service._run_checks(_ctx(invoices=[_invoice("OLD-1")]), CLOSED, [_inv(amount="10")])
    assert result.rows[0].errors == ["Invoice OLD-1 already exists"]


# ── Unique numbers ───────────────────────────────────────────────────────────


OPEN = service.ACC_MIGRATION.OPEN_INVOICES


@pytest.mark.parametrize("kind", [OPEN, CLOSED])
def test_an_invoice_number_used_twice_without_lines_is_reported_on_the_repeat(kind):
    result = service._run_checks(_ctx(), kind, [_inv(amount="10"), _inv("OLD-2", amount="5"), _inv(amount="10")])
    assert result.rows[2].errors == [
        "Number OLD-1 is already used on row 2, with other documents in between; keep one document's rows "
        "together, or give each document its own number"
    ]
    side_by_side = service._run_checks(_ctx(), kind, [_inv(amount="10"), _inv(amount="10")])
    assert side_by_side.rows[1].errors == ["Number OLD-1 is already used on row 2; each document needs its own number"]
    assert side_by_side.invalid == 1


def test_a_quotation_number_reused_further_down_is_reported():
    result = service._run_checks(_ctx(), QUOTES, [_qt(), _qt("QT-2"), _qt()])
    assert result.rows[2].errors[0].startswith("Number QT-OLD-1 is already used on row 2, with other documents")


def test_numbers_strata_will_still_issue_are_refused():
    series = {
        "SALES_INVOICE": SimpleNamespace(prefix="INV-", next_number=21),
        "QUOTATION": SimpleNamespace(prefix="QT-", next_number=12),
    }
    ctx = _ctx(series=series)
    clash = service._run_checks(ctx, CLOSED, [_inv("inv-00021", amount="5")])
    assert clash.rows[0].errors == [
        "inv-00021 is in Strata's own INV- numbering, which will give it to a new document later; change it in the file"
    ]
    assert service._run_checks(ctx, OPEN, [_inv("INV-00020", amount="5")]).invalid == 0  # already behind the series
    assert service._run_checks(ctx, CLOSED, [_inv("INV-2025-0198", amount="5")]).invalid == 0  # old system's format
    assert service._run_checks(ctx, QUOTES, [_qt("QT-00012")]).rows[0].errors[0].startswith("QT-00012 is in Strata's")


# ── Quotations: checks ───────────────────────────────────────────────────────


def test_quotation_rows_sharing_a_number_are_one_quotation():
    rows = [_qt(), s.ImportRowIn(number="QT-OLD-1", item_code="CAM-DOME-4MP", qty="1", rate="20")]
    result = service._run_checks(_ctx(), QUOTES, rows)
    assert result.invalid == 0
    assert result.summary == "1 documents, 57.500 KWD"
    assert result.rows[0].note == "2 item line(s), total 57.500 KWD"


@pytest.mark.parametrize(
    "cells, error",
    [
        (dict(status="DRAFT"), "Status must be SENT, ACCEPTED, REJECTED or CONVERTED"),
        (dict(status="CONVERTED"), "A CONVERTED quotation needs the invoice_number it became"),
        (dict(invoice_number="INV-9"), "invoice_number is only for CONVERTED quotations"),
        (
            dict(status="CONVERTED", invoice_number="INV-404"),
            "Invoice INV-404 not found for this customer; import or post it first",
        ),
        (dict(due_date="2025-01-01"), "valid_until is before the date"),
        (dict(date="2027-01-01", due_date="2027-02-01"), "Date cannot be in the future"),
        (dict(number=""), "Quotation number is required"),
    ],
)  # fmt: skip
def test_quotation_header_problems(cells, error):
    result = service._run_checks(_ctx(invoices=[_invoice()]), QUOTES, [_qt(**cells)])
    assert result.rows[0].errors == [error]


def test_converted_quotation_links_to_its_invoice_once():
    ctx = _ctx(invoices=[_invoice()])
    ok = service._run_checks(ctx, QUOTES, [_qt(status="converted", invoice_number="inv-9")])
    assert ok.invalid == 0 and ok.rows[0].note.endswith("Linked to invoice INV-9")
    both = [_qt(status="CONVERTED", invoice_number="INV-9"), _qt("QT-2", status="CONVERTED", invoice_number="INV-9")]
    twice = service._run_checks(ctx, QUOTES, both)
    assert [r.errors for r in twice.rows] == [["Invoice INV-9 is on more than one quotation in the file"]] * 2
    taken = service._run_checks(
        _ctx(invoices=[_invoice(quotation_id="quo-1")]), QUOTES, [_qt(status="CONVERTED", invoice_number="INV-9")]
    )
    assert taken.rows[0].errors == ["Invoice INV-9 is already linked to a quotation"]


def test_quotation_needs_an_item_on_every_row_and_a_new_number():
    result = service._run_checks(_ctx(quotation_numbers={"qt-old-1"}), QUOTES, [_qt(), _qt(item_code="")])
    assert result.rows[0].errors == ["Quotation QT-OLD-1 already exists"]
    assert result.rows[1].errors == ["Every row needs an item_code: a quotation lists what was offered"]


# ── Writes ───────────────────────────────────────────────────────────────────


@pytest.fixture
def books_db(monkeypatch):
    """The books in memory: what was inserted, updated and posted."""
    seen = SimpleNamespace(inserted=[], updated=[], lines=[], posted=[], cleared=[])
    ctx_holder = {}

    async def context(books, tx):
        return ctx_holder["ctx"]

    async def insert(model, row, actor, tx=None):
        seen.inserted.append((model, row))

    async def update(model, values, conds, actor, tx=None):
        seen.updated.append((model, values, conds[0].value))

    async def fetch_all(model, conds=(), order_by=(), tx=None):
        return ctx_holder["ctx"].customers

    async def save_lines(tx, books, model, fk, doc_id, lines, **kw):
        seen.lines.append((model, doc_id, lines))

    async def post(*a, **kw):
        seen.posted.append(kw)

    async def clear(tx, books, party, customer, accounts):
        seen.cleared.append(party.id)

    async def system_accounts(books, tx=None):
        keys = ("OPENING_EQUITY", "RECEIVABLES", "PAYABLES")
        return {k: SimpleNamespace(id=k.lower()) for k in keys}

    async def record(caller, **kw):
        pass

    @asynccontextmanager
    async def transaction():
        yield None

    monkeypatch.setattr(service, "_context", context)
    monkeypatch.setattr(service, "_clear_party_opening", clear)
    monkeypatch.setattr(service.query, "insert", insert)
    monkeypatch.setattr(service.query, "update", update)
    monkeypatch.setattr(service.query, "fetch_all", fetch_all)
    monkeypatch.setattr(service.sales_common, "save_lines", save_lines)
    monkeypatch.setattr(service.engine, "post", post)
    monkeypatch.setattr(service.engine, "system_accounts", system_accounts)
    monkeypatch.setattr(service.activity, "record", record)
    monkeypatch.setattr(service.db, "transaction", transaction)
    seen.use = lambda ctx: ctx_holder.update(ctx=ctx)
    return seen


BOOKS = SimpleNamespace(company_id="cmp-1", actor="acc@x", caller=None)


async def test_closed_invoice_import_writes_a_paid_invoice_and_posts_nothing(books_db, monkeypatch):
    books_db.use(_ctx(opening=Decimal("300")))
    monkeypatch.setattr(service.query, "fetch_all", _fetch_with_items)
    out = await service.run_import(BOOKS, CLOSED, [_inv(item_code="CAM-DOME-4MP", qty="4")])
    assert out.imported == 1
    model, row = books_db.inserted[0]
    assert model is AccSalesInvoice
    assert (row["total"], row["paid"]) == (Decimal("75.000"), Decimal("75.000"))
    assert (row["is_opening"], row["status"]) == (True, "POSTED")
    assert row["notes"] == "Imported paid invoice (old system)"
    assert books_db.posted == [] and books_db.cleared == []


async def _fetch_with_items(model, conds=(), order_by=(), tx=None):
    if model.__name__ == "AccItem":
        return list(ITEMS.values())
    return [SimpleNamespace(id="cus-1", code="C-1001", name="Gulf Star", opening_balance=Decimal("300"))]


async def test_quotation_import_keeps_its_status_and_links_a_converted_one(books_db):
    books_db.use(_ctx(invoices=[_invoice()]))
    rows = [_qt(status="CONVERTED", invoice_number="INV-9", rate="20"), _qt("QT-2", status="REJECTED")]
    out = await service.run_import(BOOKS, QUOTES, rows)
    assert out.imported == 2
    quotes = [row for model, row in books_db.inserted if model is AccQuotation]
    assert [(q["number"], q["status"], q["invoice_id"], q["total"]) for q in quotes] == [
        ("QT-OLD-1", "CONVERTED", "inv-9", Decimal("40.000")),
        ("QT-2", "REJECTED", None, Decimal("37.500")),
    ]
    assert quotes[0]["notes"] == "Imported quotation (old system)"
    assert books_db.updated == [(AccSalesInvoice, {"quotation_id": quotes[0]["id"]}, "inv-9")]
    assert books_db.posted == []


async def test_a_file_with_problems_writes_nothing(books_db):
    books_db.use(_ctx())
    with pytest.raises(BadRequestError):
        await service.run_import(BOOKS, QUOTES, [_qt(status="DRAFT")])
    assert books_db.inserted == []
