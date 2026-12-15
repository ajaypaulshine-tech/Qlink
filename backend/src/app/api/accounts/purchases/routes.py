"""Purchases: bills, purchase returns, vendor payments (ACCOUNTS_API 7). Thin: parse, call the service, return."""

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from src.app.api.accounts.access import Books, feature_books
from src.app.api.accounts.purchases import order_service, service
from src.app.api.accounts.purchases import schemas as s
from src.core.artifacts.constants.default import ACC_PURCHASES as P
from src.core.artifacts.constants.default import ACCOUNTS, MODULES
from src.core.utils.metering import Meter

router = APIRouter(prefix=ACCOUNTS.PREFIX, tags=[P.TAG])

PurchaseBooks = Annotated[Books, Depends(feature_books(MODULES.ACCOUNTS_PURCHASES))]
DateFrom = Annotated[dt.date | None, Query(alias=P.ALIAS_FROM)]
DateTo = Annotated[dt.date | None, Query(alias=P.ALIAS_TO)]
PostFlag = Annotated[bool, Query(alias=P.QUERY_POST)]


# ── Bills ────────────────────────────────────────────────────────────────────


@router.get(P.BILLS_PATH)
async def list_bills(
    books: PurchaseBooks, vendor_id: str | None = None, status: str | None = None, job_id: str | None = None,
    search: str | None = None, date_from: DateFrom = None, date_to: DateTo = None,
) -> list[s.BillOut]:  # fmt: skip
    m = Meter(P.METER_LIST_BILLS)
    try:
        return await service.list_bills(books, vendor_id, status, job_id, search, date_from, date_to)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(P.BILL_PATH)
async def get_bill(bill_id: str, books: PurchaseBooks) -> s.BillOut:
    m = Meter(P.METER_GET_BILL)
    try:
        return await service.get_bill(books, bill_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(P.BILLS_PATH, status_code=status.HTTP_201_CREATED)
async def create_bill(body: s.BillIn, books: PurchaseBooks, post: PostFlag = False) -> s.BillOut:
    m = Meter(P.METER_CREATE_BILL)
    try:
        return await service.create_bill(books, body, post)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.put(P.BILL_PATH)
async def update_bill(bill_id: str, body: s.BillIn, books: PurchaseBooks, post: PostFlag = False) -> s.BillOut:
    m = Meter(P.METER_UPDATE_BILL)
    try:
        return await service.update_bill(books, bill_id, body, post)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(P.BILL_POST_PATH)
async def post_bill(bill_id: str, books: PurchaseBooks) -> s.BillOut:
    m = Meter(P.METER_POST_BILL)
    try:
        return await service.post_bill(books, bill_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.delete(P.BILL_PATH, status_code=status.HTTP_204_NO_CONTENT)
async def delete_bill(bill_id: str, books: PurchaseBooks) -> Response:
    m = Meter(P.METER_DELETE_BILL)
    try:
        await service.delete_bill(books, bill_id)
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(P.BILL_CANCEL_PATH)
async def cancel_bill(bill_id: str, body: s.CancelIn, books: PurchaseBooks) -> s.BillOut:
    m = Meter(P.METER_CANCEL_BILL)
    try:
        return await service.cancel_bill(books, bill_id, body.reason)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(P.OPEN_BILLS_PATH)
async def open_bills(vendor_id: str, books: PurchaseBooks) -> list[s.OpenDocumentOut]:
    m = Meter(P.METER_OPEN_BILLS)
    try:
        return await service.open_bills(books, vendor_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Purchase returns ─────────────────────────────────────────────────────────


@router.get(P.RETURNS_PATH)
async def list_returns(
    books: PurchaseBooks, vendor_id: str | None = None, bill_id: str | None = None
) -> list[s.ReturnOut]:
    m = Meter(P.METER_LIST_RETURNS)
    try:
        return await service.list_returns(books, vendor_id, bill_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(P.RETURN_PATH)
async def get_return(return_id: str, books: PurchaseBooks) -> s.ReturnOut:
    m = Meter(P.METER_GET_RETURN)
    try:
        return await service.get_return(books, return_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(P.RETURNS_PATH, status_code=status.HTTP_201_CREATED)
async def create_return(body: s.ReturnIn, books: PurchaseBooks) -> s.ReturnOut:
    m = Meter(P.METER_CREATE_RETURN)
    try:
        return await service.create_return(books, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(P.RETURN_CANCEL_PATH)
async def cancel_return(return_id: str, body: s.CancelIn, books: PurchaseBooks) -> s.ReturnOut:
    m = Meter(P.METER_CANCEL_RETURN)
    try:
        return await service.cancel_return(books, return_id, body.reason)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Vendor payments ──────────────────────────────────────────────────────────


@router.get(P.PAYMENTS_PATH)
async def list_payments(
    books: PurchaseBooks, vendor_id: str | None = None, date_from: DateFrom = None, date_to: DateTo = None
) -> list[s.PaymentOut]:
    m = Meter(P.METER_LIST_PAYMENTS)
    try:
        return await service.list_payments(books, vendor_id, date_from, date_to)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(P.PAYMENT_PATH)
async def get_payment(payment_id: str, books: PurchaseBooks) -> s.PaymentOut:
    m = Meter(P.METER_GET_PAYMENT)
    try:
        return await service.get_payment(books, payment_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(P.PAYMENTS_PATH, status_code=status.HTTP_201_CREATED)
async def create_payment(body: s.PaymentIn, books: PurchaseBooks) -> s.PaymentOut:
    m = Meter(P.METER_CREATE_PAYMENT)
    try:
        return await service.create_payment(books, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(P.PAYMENT_CANCEL_PATH)
async def cancel_payment(payment_id: str, body: s.CancelIn, books: PurchaseBooks) -> s.PaymentOut:
    m = Meter(P.METER_CANCEL_PAYMENT)
    try:
        return await service.cancel_payment(books, payment_id, body.reason)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Purchase orders ──────────────────────────────────────────────────────────


@router.get(P.ORDERS_PATH)
async def list_orders(
    books: PurchaseBooks, vendor_id: str | None = None, status: str | None = None, search: str | None = None
) -> list[s.OrderOut]:
    m = Meter(P.METER_PO_LIST)
    try:
        return await order_service.list_orders(books, vendor_id, status, search)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(P.ORDER_PATH)
async def get_order(order_id: str, books: PurchaseBooks) -> s.OrderOut:
    m = Meter(P.METER_PO_GET)
    try:
        return await order_service.get_order(books, order_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(P.ORDERS_PATH, status_code=status.HTTP_201_CREATED)
async def create_order(body: s.OrderIn, books: PurchaseBooks) -> s.OrderOut:
    m = Meter(P.METER_PO_CREATE)
    try:
        return await order_service.create_order(books, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.put(P.ORDER_PATH)
async def update_order(order_id: str, body: s.OrderIn, books: PurchaseBooks) -> s.OrderOut:
    m = Meter(P.METER_PO_UPDATE)
    try:
        return await order_service.update_order(books, order_id, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(P.ORDER_STATUS_PATH)
async def set_order_status(order_id: str, body: s.OrderStatusIn, books: PurchaseBooks) -> s.OrderOut:
    m = Meter(P.METER_PO_STATUS)
    try:
        return await order_service.set_status(books, order_id, body.status)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(P.ORDER_CANCEL_PATH)
async def cancel_order(order_id: str, body: s.CancelIn, books: PurchaseBooks) -> s.OrderOut:
    m = Meter(P.METER_PO_CANCEL)
    try:
        return await order_service.cancel_order(books, order_id, body.reason)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(P.ORDER_CONVERT_PATH)
async def convert_order(order_id: str, books: PurchaseBooks) -> s.BillOut:
    m = Meter(P.METER_PO_CONVERT)
    try:
        return await order_service.convert_to_bill(books, order_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
