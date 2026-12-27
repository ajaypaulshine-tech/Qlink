"""Data import: open invoices and bills with item lines (rows sharing a number make one document, the lines set the
total and the amount column is what is still due), and customers with every field of the customer form."""

import datetime as dt
from decimal import Decimal
from types import SimpleNamespace

from src.app.api.accounts.migration import schemas as s
from src.app.api.accounts.migration import service

ITEMS = {
    "cam-dome-4mp": SimpleNamespace(
        id="itm-1", code="CAM-DOME-4MP", name_en="4MP Dome Camera", name_ar="كاميرا قبة", uom="pcs", kind="STOCK",
        selling_price=Decimal("18.750"), purchase_price=Decimal("12.500"),
    ),
    "srv-install": SimpleNamespace(
        id="itm-2", code="SRV-INSTALL", name_en="Camera installation", name_ar="تركيب كاميرا", uom="job",
        kind="SERVICE", selling_price=Decimal("15.000"), purchase_price=Decimal(0),
    ),
}  # fmt: skip


def _ctx(invoice_numbers=()):
    return service.Context(
        customers=[SimpleNamespace(id="cus-1", code="C-1001", opening_balance=Decimal(0))],
        vendors=[SimpleNamespace(id="ven-1", code="V-2001", opening_balance=Decimal(0))],
        items=ITEMS, accounts=[], invoice_numbers=set(invoice_numbers), invoices={}, quotation_numbers=set(), series={},
        bill_refs=set(), today=dt.date(2026, 12, 24),
    )  # fmt: skip


def _row(number="INV-1", **cells):
    head = dict(party_code="C-1001", date="2026-11-20", due_date="2026-12-20")
    return s.ImportRowIn(number=number, **{**head, **cells})


def _check(rows, ctx=None):
    return service._run_checks(ctx or _ctx(), service.ACC_MIGRATION.OPEN_INVOICES, rows)


def test_rows_with_one_number_make_one_invoice_totalled_from_its_lines():
    rows = [
        _row(item_code="CAM-DOME-4MP", qty="4", rate="18.750"),
        s.ImportRowIn(number="INV-1", item_code="srv-install", qty="1"),  # header left blank, rate from the item
    ]
    result = _check(rows)
    assert result.invalid == 0
    assert service._doc_amounts(ITEMS, rows, [0, 1], True) == (Decimal("90.000"), Decimal("90.000"))
    assert result.summary == "1 documents, 90.000 KWD"
    assert result.rows[0].note == "2 item line(s), total 90.000 KWD"


def test_amount_below_the_line_total_was_paid_in_the_old_system():
    result = _check([_row(item_code="CAM-DOME-4MP", qty="4", rate="18.750", amount="50.000")])
    assert result.invalid == 0
    assert result.rows[0].note == "1 item line(s), total 75.000 KWD; 25.000 KWD was paid in the old system"


def test_amount_above_the_line_total_is_refused():
    result = _check([_row(item_code="CAM-DOME-4MP", qty="1", rate="10.000", amount="12.000")])
    assert result.rows[0].errors == ["Amount due 12.000 KWD is more than the item total 10.000 KWD"]


def test_unknown_item_bad_qty_and_a_changed_header_are_reported_on_their_rows():
    rows = [
        _row(item_code="CAM-DOME-4MP", qty="2"),
        _row(item_code="NOPE", qty="0", date="2026-11-21"),
        s.ImportRowIn(number="INV-1"),
    ]
    result = _check(rows)
    assert result.rows[0].errors == []
    assert result.rows[1].errors == [
        "date differs from row 2, which has the same number: one number is one document",
        "Item NOPE not found; import it first", "Quantity must be more than zero",
    ]  # fmt: skip
    assert result.rows[2].errors == ["This document has more than one row, so every row needs an item_code"]


def test_without_item_columns_the_old_one_row_per_invoice_format_still_works():
    result = _check([_row(amount="1,250.500"), _row("INV-2", amount="640")])
    assert result.invalid == 0
    assert result.summary == "2 documents, 1890.500 KWD"
    assert _check([_row()]).rows[0].errors == ["Amount must be more than zero"]


def test_bill_lines_group_by_vendor_and_default_to_the_purchase_price():
    rows = [
        _row("BT/1", party_code="V-2001", item_code="CAM-DOME-4MP", qty="10"),
        s.ImportRowIn(party_code="V-2001", number="BT/1", item_code="CAM-DOME-4MP", qty="2", rate="12.000"),
    ]
    result = service._run_checks(_ctx(), service.ACC_MIGRATION.OPEN_BILLS, rows)
    assert result.invalid == 0
    assert result.summary == "1 documents, 149.000 KWD"


def test_customer_rows_take_address_registration_and_opening_balance():
    row = s.ImportRowIn(
        code="C-1003", name="Gulf Star", payment_terms_days="30", address="Shuwaikh, Block 1",
        registration_no="CR 445566", opening_balance="-1,200.500",
    )  # fmt: skip
    result = service._run_checks(_ctx(), service.ACC_MIGRATION.CUSTOMERS, [row])
    assert result.invalid == 0
    assert result.rows[0].note == "Opening balance -1200.500 KWD posted against Opening Balance Equity"
    bad = s.ImportRowIn(code="C-1004", name="Bad", payment_terms_days="30", opening_balance="lots")
    assert service._run_checks(_ctx(), service.ACC_MIGRATION.CUSTOMERS, [bad]).rows[0].errors == [
        "Opening balance must be a number"
    ]
