"""The quotation's commercial header (attention to RFQ) is stored on invoices and returned with them."""

import datetime as dt
from decimal import Decimal

from src.app.api.accounts.sales import invoice_service
from src.app.api.accounts.sales import schemas as s
from src.db.models.accounts import AccSalesInvoice

DAY = dt.date(2026, 12, 26)


def _body(**kw):
    return s.InvoiceIn(customer_id="cus-1", date=DAY, due_date=DAY, lines=[], **kw)


def test_header_is_stored_and_blanks_become_null():
    values = invoice_service.commercial_of(
        _body(
            attention="Mona Al-Kandari",
            contact="",
            doc_title="Fire Alarm System - Block B",
            rfq_reference="KSG-FA-03",
            rfq_date=DAY,
            quote_by="Khalid",
        )  # fmt: skip
    )
    assert values == {
        "attention": "Mona Al-Kandari", "contact": None, "doc_title": "Fire Alarm System - Block B",
        "rfq_reference": "KSG-FA-03", "rfq_date": DAY, "quote_by": "Khalid",
    }  # fmt: skip


def test_header_is_returned_with_the_invoice():
    row = AccSalesInvoice(
        id="inv-1", company_id="cmp-1", customer_id="cus-1", doc_date=DAY, due_date=DAY,
        attention="Mona", contact="+965 2222 3333", doc_title="CCTV", rfq_reference="RFQ-9", rfq_date=DAY,
        quote_by="Khalid",
    )  # fmt: skip
    out = s.InvoiceOut.of(row, [], payment_status="UNPAID", balance=Decimal(0), cost=None, margin=False)
    assert (out.attention, out.contact, out.doc_title) == ("Mona", "+965 2222 3333", "CCTV")
    assert (out.rfq_reference, out.rfq_date, out.quote_by) == ("RFQ-9", DAY, "Khalid")
