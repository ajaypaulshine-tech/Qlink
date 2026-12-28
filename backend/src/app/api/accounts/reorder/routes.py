"""Reorder alert routes (ACC_REORDER). The `accounts.reorder` feature is a paid add-on, off until switched on."""

from typing import Annotated

from fastapi import APIRouter, Depends, status

from src.app.api.accounts.access import Books, feature_books
from src.app.api.accounts.reorder import schemas as s
from src.app.api.accounts.reorder import service
from src.core.artifacts.constants.default import ACC_REORDER, ACCOUNTS, MODULES
from src.core.utils.metering import Meter

router = APIRouter(prefix=ACCOUNTS.PREFIX, tags=[ACC_REORDER.TAG])

ReorderBooks = Annotated[Books, Depends(feature_books(MODULES.ACCOUNTS_REORDER))]


@router.get(ACC_REORDER.LIST_PATH)
async def low_stock(books: ReorderBooks) -> list[s.LowStockItem]:
    m = Meter(ACC_REORDER.METER_LIST)
    try:
        return await service.low_stock(books)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_REORDER.ORDERS_PATH, status_code=status.HTTP_201_CREATED)
async def create_orders(body: s.OrdersIn, books: ReorderBooks) -> list[s.CreatedOrder]:
    m = Meter(ACC_REORDER.METER_ORDERS)
    try:
        return await service.create_orders(books, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
