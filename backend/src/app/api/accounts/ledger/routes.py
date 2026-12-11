"""Ledger reads (ACCOUNTS_API 9.2, 9.3): journal register, trial balance, account / party ledger, item ledger."""

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from src.app.api.accounts.access import Books, feature_books
from src.app.api.accounts.ledger import schemas as s
from src.app.api.accounts.ledger import service
from src.core.artifacts.constants.default import ACC_LEDGER, ACCOUNTS, MODULES
from src.core.utils.metering import Meter

router = APIRouter(prefix=ACCOUNTS.PREFIX, tags=[ACC_LEDGER.TAG])

Accounting = Annotated[Books, Depends(feature_books(MODULES.ACCOUNTS_ACCOUNTING))]
InventoryBooks = Annotated[Books, Depends(feature_books(MODULES.ACCOUNTS_INVENTORY))]
DateFrom = Annotated[dt.date | None, Query(alias=ACC_LEDGER.QUERY_FROM)]
DateTo = Annotated[dt.date | None, Query(alias=ACC_LEDGER.QUERY_TO)]


@router.get(ACC_LEDGER.ENTRIES_PATH)
async def list_entries(
    books: Accounting,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    doc_type: Annotated[str | None, Query(alias=ACC_LEDGER.QUERY_DOC_TYPE)] = None,
    search: str | None = None,
) -> list[s.EntryOut]:
    m = Meter(ACC_LEDGER.METER_ROUTE_ENTRIES)
    try:
        return await service.entries(books, date_from, date_to, doc_type, search)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_LEDGER.TRIAL_BALANCE_PATH)
async def trial_balance(books: Accounting, date_from: DateFrom = None, date_to: DateTo = None) -> s.TrialBalanceOut:
    m = Meter(ACC_LEDGER.METER_ROUTE_TRIAL_BALANCE)
    try:
        return await service.trial_balance(books, date_from, date_to)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_LEDGER.ACCOUNT_PATH)
async def account_ledger(
    books: Accounting,
    account_id: Annotated[str | None, Query(alias=ACC_LEDGER.QUERY_ACCOUNT_ID)] = None,
    customer_id: Annotated[str | None, Query(alias=ACC_LEDGER.QUERY_CUSTOMER_ID)] = None,
    vendor_id: Annotated[str | None, Query(alias=ACC_LEDGER.QUERY_VENDOR_ID)] = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
) -> s.AccountLedgerOut:
    m = Meter(ACC_LEDGER.METER_ROUTE_ACCOUNT)
    try:
        return await service.account_ledger(books, account_id, customer_id, vendor_id, date_from, date_to)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_LEDGER.ITEM_LEDGER_PATH)
async def item_ledger(item_id: str, books: InventoryBooks) -> list[s.MovementOut]:
    m = Meter(ACC_LEDGER.METER_ROUTE_ITEM)
    try:
        return await service.item_ledger(books, item_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
