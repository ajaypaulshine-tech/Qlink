"""Document renumbering: journal vouchers, payments and receipts. The routes need `accounts:setup`; the service
then allows the company Admin only."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from src.app.api.accounts.access import Books, feature_books
from src.app.api.accounts.renumber import schemas as s
from src.app.api.accounts.renumber import service
from src.core.artifacts.constants.default import ACC_RENUMBER, ACCOUNTS, MODULES
from src.core.utils.metering import Meter

router = APIRouter(prefix=ACCOUNTS.PREFIX, tags=[ACC_RENUMBER.TAG])

SetupBooks = Annotated[Books, Depends(feature_books(MODULES.ACCOUNTS_ACCOUNTING, setup=True))]


@router.post(ACC_RENUMBER.PREVIEW_PATH)
async def preview(body: s.RenumberIn, books: SetupBooks) -> s.RenumberPlanOut:
    m = Meter(ACC_RENUMBER.METER_ROUTE_PREVIEW)
    try:
        return await service.preview(books, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_RENUMBER.APPLY_PATH)
async def apply(body: s.RenumberIn, books: SetupBooks) -> s.RenumberResultOut:
    m = Meter(ACC_RENUMBER.METER_ROUTE_APPLY)
    try:
        return await service.apply(books, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_RENUMBER.HISTORY_PATH)
async def history(
    books: SetupBooks, search: Annotated[str | None, Query(alias=ACC_RENUMBER.PARAM_SEARCH)] = None
) -> list[s.RenumberHistoryOut]:
    m = Meter(ACC_RENUMBER.METER_ROUTE_HISTORY)
    try:
        return await service.history(books, search)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
