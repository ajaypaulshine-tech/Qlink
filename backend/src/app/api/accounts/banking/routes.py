"""Banking: bank and cash accounts, vouchers, reconciliation (ACCOUNTS_API 8.1 - 8.3)."""

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from src.app.api.accounts.access import Books, feature_books
from src.app.api.accounts.banking import reconciliation, service
from src.app.api.accounts.banking import schemas as s
from src.app.api.accounts.setup.schemas import AccountOut
from src.core.artifacts.constants.default import ACC_BANKING, ACCOUNTS, MODULES, VoucherKindName
from src.core.utils.metering import Meter

router = APIRouter(prefix=ACCOUNTS.PREFIX, tags=[ACC_BANKING.TAG])

Banking = Annotated[Books, Depends(feature_books(MODULES.ACCOUNTS_BANKING))]
Accounting = Annotated[Books, Depends(feature_books(MODULES.ACCOUNTS_ACCOUNTING))]
AnyBooks = Annotated[Books, Depends(feature_books())]  # voucher cancel: the feature depends on the kind


@router.get(ACC_BANKING.BANK_ACCOUNTS_PATH)
async def list_bank_accounts(books: Banking) -> list[s.MoneyAccountView]:
    m = Meter(ACC_BANKING.METER_ACCOUNTS)
    try:
        return await service.list_money_accounts(books)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_BANKING.BANK_ACCOUNTS_PATH, status_code=status.HTTP_201_CREATED)
async def create_bank_account(body: s.BankAccountIn, books: Banking) -> AccountOut:
    m = Meter(ACC_BANKING.METER_CREATE_ACCOUNT)
    try:
        return await service.create_bank_account(books, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_BANKING.RECONCILIATION_PATH)
async def get_reconciliation(
    account_id: str, statement_date: Annotated[dt.date, Query(alias=ACC_BANKING.PARAM_STATEMENT_DATE)], books: Banking
) -> s.ReconciliationView:
    m = Meter(ACC_BANKING.METER_RECON_GET)
    try:
        return await reconciliation.get_reconciliation(books, account_id, statement_date)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.put(ACC_BANKING.RECONCILIATION_LINES_PATH, status_code=status.HTTP_204_NO_CONTENT)
async def set_cleared(account_id: str, body: s.ClearLinesIn, books: Banking) -> Response:
    m = Meter(ACC_BANKING.METER_RECON_SET)
    try:
        await reconciliation.set_cleared(books, account_id, body)
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_BANKING.VOUCHERS_PATH)
async def list_vouchers(
    books: Banking,
    kind: VoucherKindName | None = None,
    account_id: Annotated[str | None, Query(alias=ACC_BANKING.PARAM_ACCOUNT_ID)] = None,
    from_date: Annotated[dt.date | None, Query(alias=ACC_BANKING.PARAM_FROM)] = None,
    to_date: Annotated[dt.date | None, Query(alias=ACC_BANKING.PARAM_TO)] = None,
    search: str | None = None,
) -> list[s.VoucherOut]:
    m = Meter(ACC_BANKING.METER_LIST)
    try:
        return await service.list_vouchers(books, kind, account_id, from_date, to_date, search)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_BANKING.VOUCHER_PATH)
async def get_voucher(voucher_id: str, books: Banking) -> s.VoucherOut:
    m = Meter(ACC_BANKING.METER_GET)
    try:
        return await service.get_voucher(books, voucher_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_BANKING.VOUCHER_MONEY_PATH, status_code=status.HTTP_201_CREATED)
async def money_in_out(body: s.MoneyInOutIn, books: Banking) -> s.VoucherOut:
    m = Meter(ACC_BANKING.METER_MONEY)
    try:
        return await service.money_in_out(books, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_BANKING.VOUCHER_CONTRA_PATH, status_code=status.HTTP_201_CREATED)
async def contra(body: s.ContraIn, books: Banking) -> s.VoucherOut:
    m = Meter(ACC_BANKING.METER_CONTRA)
    try:
        return await service.contra(books, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_BANKING.VOUCHER_JOURNAL_PATH, status_code=status.HTTP_201_CREATED)
async def journal(body: s.JournalVoucherIn, books: Accounting) -> s.VoucherOut:
    m = Meter(ACC_BANKING.METER_JOURNAL)
    try:
        return await service.journal(books, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_BANKING.VOUCHER_CANCEL_PATH)
async def cancel_voucher(voucher_id: str, body: s.CancelIn, books: AnyBooks) -> s.VoucherOut:
    m = Meter(ACC_BANKING.METER_CANCEL)
    try:
        return await service.cancel_voucher(books, voucher_id, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
