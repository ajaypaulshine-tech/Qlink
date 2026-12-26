"""Sales: quotations, invoices, delivery notes, credit notes, receipts (ACCOUNTS_API 6.4-6.8). Feature `accounts.sales`.
Routes are thin; cost and margin fields are dropped (`response_model_exclude_none`) unless the caller may see them."""

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from src.app.api.accounts.access import Books, feature_books
from src.app.api.accounts.sales import (
    credit_note_service,
    delivery_service,
    invoice_service,
    quotation_service,
    receipt_service,
)
from src.app.api.accounts.sales import schemas as s
from src.core.artifacts.constants.default import ACC_SALES, ACCOUNTS, MODULES
from src.core.utils.metering import Meter

router = APIRouter(prefix=ACCOUNTS.PREFIX, tags=[ACC_SALES.TAG])

SalesBooks = Annotated[Books, Depends(feature_books(MODULES.ACCOUNTS_SALES))]
CustomerQ = Annotated[str | None, Query(alias=ACC_SALES.Q_CUSTOMER_ID)]
InvoiceQ = Annotated[str | None, Query(alias=ACC_SALES.Q_INVOICE_ID)]
JobQ = Annotated[str | None, Query(alias=ACC_SALES.Q_JOB_ID)]
FromQ = Annotated[dt.date | None, Query(alias=ACC_SALES.Q_FROM)]
ToQ = Annotated[dt.date | None, Query(alias=ACC_SALES.Q_TO)]
PostQ = Annotated[bool, Query(alias=ACC_SALES.Q_POST)]
ProformaQ = Annotated[bool, Query(alias=ACC_SALES.Q_PROFORMA)]

NO_NULLS = dict(response_model_exclude_none=True)


# ── Quotations ───────────────────────────────────────────────────────────────


@router.get(ACC_SALES.QUOTATIONS_PATH, **NO_NULLS)
async def list_quotations(
    books: SalesBooks, customer_id: CustomerQ = None, status: str | None = None, search: str | None = None
) -> list[s.QuotationOut]:
    m = Meter(ACC_SALES.METER_QT_LIST)
    try:
        return await quotation_service.list_quotations(books, customer_id, status, search)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_SALES.QUOTATION_PATH, **NO_NULLS)
async def get_quotation(quotation_id: str, books: SalesBooks) -> s.QuotationOut:
    m = Meter(ACC_SALES.METER_QT_GET)
    try:
        return await quotation_service.get_quotation(books, quotation_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_SALES.QUOTATIONS_PATH, status_code=status.HTTP_201_CREATED, **NO_NULLS)
async def create_quotation(body: s.QuotationIn, books: SalesBooks) -> s.QuotationOut:
    m = Meter(ACC_SALES.METER_QT_CREATE)
    try:
        return await quotation_service.create_quotation(books, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.put(ACC_SALES.QUOTATION_PATH, **NO_NULLS)
async def update_quotation(quotation_id: str, body: s.QuotationIn, books: SalesBooks) -> s.QuotationOut:
    m = Meter(ACC_SALES.METER_QT_UPDATE)
    try:
        return await quotation_service.update_quotation(books, quotation_id, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_SALES.QUOTATION_STATUS_PATH, **NO_NULLS)
async def set_quotation_status(quotation_id: str, body: s.QuotationStatusIn, books: SalesBooks) -> s.QuotationOut:
    m = Meter(ACC_SALES.METER_QT_STATUS)
    try:
        return await quotation_service.set_status(books, quotation_id, body.status)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_SALES.QUOTATION_CONVERT_PATH, **NO_NULLS)
async def convert_quotation(quotation_id: str, books: SalesBooks, proforma: ProformaQ = False) -> s.InvoiceOut:
    m = Meter(ACC_SALES.METER_QT_CONVERT)
    try:
        return await quotation_service.convert_to_invoice(books, quotation_id, proforma)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Invoices ─────────────────────────────────────────────────────────────────


@router.get(ACC_SALES.INVOICES_PATH, **NO_NULLS)
async def list_invoices(
    books: SalesBooks, customer_id: CustomerQ = None, job_id: JobQ = None, status: str | None = None,
    search: str | None = None, date_from: FromQ = None, date_to: ToQ = None,
) -> list[s.InvoiceOut]:  # fmt: skip
    m = Meter(ACC_SALES.METER_INV_LIST)
    try:
        return await invoice_service.list_invoices(books, customer_id, status, job_id, search, date_from, date_to)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_SALES.INVOICE_PATH, **NO_NULLS)
async def get_invoice(invoice_id: str, books: SalesBooks) -> s.InvoiceOut:
    m = Meter(ACC_SALES.METER_INV_GET)
    try:
        return await invoice_service.get_invoice(books, invoice_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_SALES.INVOICES_PATH, status_code=status.HTTP_201_CREATED, **NO_NULLS)
async def create_invoice(body: s.InvoiceIn, books: SalesBooks, post: PostQ = False) -> s.InvoiceOut:
    m = Meter(ACC_SALES.METER_INV_CREATE)
    try:
        return await invoice_service.create_invoice(books, body, post)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.put(ACC_SALES.INVOICE_PATH, **NO_NULLS)
async def update_invoice(invoice_id: str, body: s.InvoiceIn, books: SalesBooks, post: PostQ = False) -> s.InvoiceOut:
    m = Meter(ACC_SALES.METER_INV_UPDATE)
    try:
        return await invoice_service.update_invoice(books, invoice_id, body, post)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_SALES.INVOICE_POST_PATH, **NO_NULLS)
async def post_invoice(invoice_id: str, books: SalesBooks) -> s.InvoiceOut:
    m = Meter(ACC_SALES.METER_INV_POST)
    try:
        return await invoice_service.post_invoice(books, invoice_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.delete(ACC_SALES.INVOICE_PATH, status_code=status.HTTP_204_NO_CONTENT)
async def delete_invoice(invoice_id: str, books: SalesBooks) -> Response:
    m = Meter(ACC_SALES.METER_INV_DELETE)
    try:
        await invoice_service.delete_draft(books, invoice_id)
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_SALES.INVOICE_CANCEL_PATH, **NO_NULLS)
async def cancel_invoice(invoice_id: str, body: s.CancelIn, books: SalesBooks) -> s.InvoiceOut:
    m = Meter(ACC_SALES.METER_INV_CANCEL)
    try:
        return await invoice_service.cancel_invoice(books, invoice_id, body.reason)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_SALES.OPEN_INVOICES_PATH)
async def open_invoices(customer_id: str, books: SalesBooks) -> list[s.OpenInvoiceOut]:
    m = Meter(ACC_SALES.METER_INV_OPEN)
    try:
        return await invoice_service.open_for_customer(books, customer_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_SALES.INVOICE_REMAINING_PATH)
async def delivery_remaining(invoice_id: str, books: SalesBooks) -> list[s.DeliveryRemainingOut]:
    m = Meter(ACC_SALES.METER_INV_REMAINING)
    try:
        return await invoice_service.delivery_remaining(books, invoice_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Delivery notes ───────────────────────────────────────────────────────────


@router.get(ACC_SALES.DELIVERY_NOTES_PATH, **NO_NULLS)
async def list_delivery_notes(
    books: SalesBooks, invoice_id: InvoiceQ = None, customer_id: CustomerQ = None
) -> list[s.DeliveryNoteOut]:
    m = Meter(ACC_SALES.METER_DN_LIST)
    try:
        return await delivery_service.list_notes(books, invoice_id, customer_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_SALES.DELIVERY_NOTE_PATH, **NO_NULLS)
async def get_delivery_note(note_id: str, books: SalesBooks) -> s.DeliveryNoteOut:
    m = Meter(ACC_SALES.METER_DN_GET)
    try:
        return await delivery_service.get_note(books, note_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_SALES.DELIVERY_NOTES_PATH, status_code=status.HTTP_201_CREATED, **NO_NULLS)
async def create_delivery_note(body: s.DeliveryNoteIn, books: SalesBooks) -> s.DeliveryNoteOut:
    m = Meter(ACC_SALES.METER_DN_CREATE)
    try:
        return await delivery_service.create_note(books, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Credit notes ─────────────────────────────────────────────────────────────


@router.get(ACC_SALES.CREDIT_NOTES_PATH, **NO_NULLS)
async def list_credit_notes(
    books: SalesBooks, customer_id: CustomerQ = None, invoice_id: InvoiceQ = None
) -> list[s.CreditNoteOut]:
    m = Meter(ACC_SALES.METER_CN_LIST)
    try:
        return await credit_note_service.list_notes(books, customer_id, invoice_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_SALES.CREDIT_NOTE_PATH, **NO_NULLS)
async def get_credit_note(note_id: str, books: SalesBooks) -> s.CreditNoteOut:
    m = Meter(ACC_SALES.METER_CN_GET)
    try:
        return await credit_note_service.get_note(books, note_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_SALES.CREDIT_NOTES_PATH, status_code=status.HTTP_201_CREATED, **NO_NULLS)
async def create_credit_note(body: s.CreditNoteIn, books: SalesBooks) -> s.CreditNoteOut:
    m = Meter(ACC_SALES.METER_CN_CREATE)
    try:
        return await credit_note_service.create_note(books, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_SALES.CREDIT_NOTE_CANCEL_PATH, **NO_NULLS)
async def cancel_credit_note(note_id: str, body: s.CancelIn, books: SalesBooks) -> s.CreditNoteOut:
    m = Meter(ACC_SALES.METER_CN_CANCEL)
    try:
        return await credit_note_service.cancel_note(books, note_id, body.reason)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Receipts ─────────────────────────────────────────────────────────────────


@router.get(ACC_SALES.RECEIPTS_PATH, **NO_NULLS)
async def list_receipts(
    books: SalesBooks, customer_id: CustomerQ = None, date_from: FromQ = None, date_to: ToQ = None
) -> list[s.ReceiptOut]:
    m = Meter(ACC_SALES.METER_RC_LIST)
    try:
        return await receipt_service.list_receipts(books, customer_id, date_from, date_to)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_SALES.RECEIPT_PATH, **NO_NULLS)
async def get_receipt(receipt_id: str, books: SalesBooks) -> s.ReceiptOut:
    m = Meter(ACC_SALES.METER_RC_GET)
    try:
        return await receipt_service.get_receipt(books, receipt_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_SALES.RECEIPTS_PATH, status_code=status.HTTP_201_CREATED, **NO_NULLS)
async def create_receipt(body: s.ReceiptIn, books: SalesBooks) -> s.ReceiptOut:
    m = Meter(ACC_SALES.METER_RC_CREATE)
    try:
        return await receipt_service.create_receipt(books, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_SALES.RECEIPT_CANCEL_PATH, **NO_NULLS)
async def cancel_receipt(receipt_id: str, body: s.CancelIn, books: SalesBooks) -> s.ReceiptOut:
    m = Meter(ACC_SALES.METER_RC_CANCEL)
    try:
        return await receipt_service.cancel_receipt(books, receipt_id, body.reason)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
