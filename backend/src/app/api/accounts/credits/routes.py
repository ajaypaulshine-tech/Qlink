"""Applying credits (ACCOUNTS_API 8.5): unused receipts, payments, credit notes and purchase returns."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from src.app.api.accounts.access import Books, feature_books
from src.app.api.accounts.credits import schemas as s
from src.app.api.accounts.credits import service
from src.core.artifacts.constants.default import ACC_CREDITS, ACC_SETUP, ACCOUNTS, MODULES
from src.core.utils.metering import Meter

router = APIRouter(prefix=ACCOUNTS.PREFIX, tags=[ACC_CREDITS.TAG])

SalesBooks = Annotated[Books, Depends(feature_books(MODULES.ACCOUNTS_SALES))]
PurchaseBooks = Annotated[Books, Depends(feature_books(MODULES.ACCOUNTS_PURCHASES))]
AnyBooks = Annotated[Books, Depends(feature_books())]  # apply: the service checks sales or purchases by source


@router.get(ACC_CREDITS.CUSTOMER_CREDITS_PATH)
async def customer_credits(party_id: str, books: SalesBooks) -> list[s.AvailableCredit]:
    m = Meter(ACC_CREDITS.METER_CUSTOMER)
    try:
        return await service.credits_for(books, ACC_SETUP.KIND_CUSTOMER, party_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_CREDITS.VENDOR_CREDITS_PATH)
async def vendor_credits(party_id: str, books: PurchaseBooks) -> list[s.AvailableCredit]:
    m = Meter(ACC_CREDITS.METER_VENDOR)
    try:
        return await service.credits_for(books, ACC_SETUP.KIND_VENDOR, party_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_CREDITS.APPLY_PATH, status_code=status.HTTP_204_NO_CONTENT)
async def apply_credit(body: s.ApplyCreditIn, books: AnyBooks) -> Response:
    m = Meter(ACC_CREDITS.METER_APPLY)
    try:
        await service.apply_credit(books, body)
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
