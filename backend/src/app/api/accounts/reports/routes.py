"""Accounts reports (ACCOUNTS_API 10): `GET /reports/{name}?format=json|pdf|xlsx|csv` and the dashboard.
Same query, same numbers: JSON for the screen, the other formats stream a file."""

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from src.app.api.accounts.access import AccountsBooks, Books, feature_books
from src.app.api.accounts.ledger import service as ledger
from src.app.api.accounts.reports import schemas as s
from src.app.api.accounts.reports import service
from src.app.api.accounts.reports.delivery import deliver
from src.app.api.accounts.reports.printing import print_document
from src.core.artifacts.constants.default import (
    ACC_REPORTS,
    ACCOUNTS,
    MODULES,
    AgeingSideName,
    AnalysisByName,
    AnalysisSideName,
    PnlLayoutName,
)
from src.core.utils.metering import Meter

router = APIRouter(prefix=ACCOUNTS.PREFIX, tags=[ACC_REPORTS.TAG])

ReportBooks = Annotated[Books, Depends(feature_books(MODULES.ACCOUNTS_REPORTS))]
Format = Annotated[str, Query(alias=ACC_REPORTS.QUERY_FORMAT)]
DateFrom = Annotated[dt.date, Query(alias=ACC_REPORTS.KEY_FROM)]
DateTo = Annotated[dt.date, Query(alias=ACC_REPORTS.KEY_TO)]


@router.get(ACC_REPORTS.DASHBOARD_PATH)
async def dashboard(books: AccountsBooks) -> s.DashboardOut:
    m = Meter(ACC_REPORTS.METER_ROUTE_DASHBOARD)
    try:
        return await service.dashboard(books)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_REPORTS.TRIAL_BALANCE_PATH, response_model=None)
async def trial_balance(
    books: ReportBooks,
    date_to: DateTo,
    date_from: Annotated[dt.date | None, Query(alias=ACC_REPORTS.KEY_FROM)] = None,
    fmt: Format = ACC_REPORTS.FORMAT_JSON,
) -> Response:
    m = Meter(ACC_REPORTS.METER_ROUTE_TRIAL_BALANCE)
    try:
        return deliver(await ledger.trial_balance(books, date_from, date_to), fmt, ACC_REPORTS.EXPORT_TRIAL_BALANCE)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_REPORTS.PNL_PATH, response_model=None)
async def profit_and_loss(
    books: ReportBooks,
    date_from: DateFrom,
    date_to: DateTo,
    fmt: Format = ACC_REPORTS.FORMAT_JSON,
    layout: Annotated[PnlLayoutName, Query(alias=ACC_REPORTS.QUERY_LAYOUT)] = ACC_REPORTS.LAYOUT_VERTICAL,
) -> Response:
    m = Meter(ACC_REPORTS.METER_ROUTE_PNL)
    try:
        out = await service.profit_and_loss(books, date_from, date_to)
        return deliver(out, fmt, ACC_REPORTS.EXPORT_PNL, layout)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_REPORTS.BALANCE_SHEET_PATH, response_model=None)
async def balance_sheet(
    books: ReportBooks,
    as_of: Annotated[dt.date, Query(alias=ACC_REPORTS.QUERY_AS_OF)],
    fmt: Format = ACC_REPORTS.FORMAT_JSON,
) -> Response:
    m = Meter(ACC_REPORTS.METER_ROUTE_BALANCE_SHEET)
    try:
        return deliver(await service.balance_sheet(books, as_of), fmt, ACC_REPORTS.EXPORT_BALANCE_SHEET)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_REPORTS.AGEING_PATH, response_model=None)
async def ageing(
    books: ReportBooks,
    as_of: Annotated[dt.date, Query(alias=ACC_REPORTS.QUERY_AS_OF)],
    side: Annotated[AgeingSideName, Query()] = ACC_REPORTS.SIDE_CUSTOMERS,
    fmt: Format = ACC_REPORTS.FORMAT_JSON,
) -> Response:
    m = Meter(ACC_REPORTS.METER_ROUTE_AGEING)
    try:
        return deliver(await service.ageing(books, side, as_of), fmt, ACC_REPORTS.EXPORT_AGEING)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_REPORTS.ANALYSIS_PATH, response_model=None)
async def analysis(
    books: ReportBooks,
    date_from: DateFrom,
    date_to: DateTo,
    side: AnalysisSideName = ACC_REPORTS.SIDE_SALES,
    by: AnalysisByName = ACC_REPORTS.BY_PARTY,
    fmt: Format = ACC_REPORTS.FORMAT_JSON,
) -> Response:
    m = Meter(ACC_REPORTS.METER_ROUTE_ANALYSIS)
    try:
        return deliver(
            await service.analysis(books, side, by, date_from, date_to), fmt, ACC_REPORTS.EXPORT_ANALYSIS, side
        )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_REPORTS.STOCK_PATH, response_model=None)
async def stock(
    books: ReportBooks, date_from: DateFrom, date_to: DateTo, fmt: Format = ACC_REPORTS.FORMAT_JSON
) -> Response:
    m = Meter(ACC_REPORTS.METER_ROUTE_STOCK)
    try:
        return deliver(await service.stock(books, date_from, date_to), fmt, ACC_REPORTS.EXPORT_STOCK)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_REPORTS.JOBS_PATH, response_model=None)
async def job_costing(books: ReportBooks, fmt: Format = ACC_REPORTS.FORMAT_JSON) -> Response:
    m = Meter(ACC_REPORTS.METER_ROUTE_JOBS)
    try:
        return deliver(await service.job_costing(books), fmt, ACC_REPORTS.EXPORT_JOBS)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_REPORTS.JOB_PATH)
async def job_detail(job_id: str, books: ReportBooks) -> s.JobDetailOut:
    m = Meter(ACC_REPORTS.METER_ROUTE_JOB_DETAIL)
    try:
        return await service.job_detail(books, job_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_REPORTS.EXPENSE_TAGS_PATH)
async def expense_tags(books: ReportBooks, date_from: DateFrom, date_to: DateTo) -> list[s.ExpenseTagLineOut]:
    m = Meter(ACC_REPORTS.METER_ROUTE_EXPENSE_TAGS)
    try:
        return await service.expense_tags(books, date_from, date_to)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_REPORTS.ITEM_ACTIVITY_PATH)
async def item_activity(item_id: str, books: ReportBooks, date_from: DateFrom, date_to: DateTo) -> s.ItemActivityOut:
    m = Meter(ACC_REPORTS.METER_ROUTE_ITEM_ACTIVITY)
    try:
        return await service.item_activity(books, item_id, date_from, date_to)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_REPORTS.DAY_BOOK_PATH, response_model=None)
async def day_book(
    books: ReportBooks,
    date_from: Annotated[dt.date | None, Query(alias=ACC_REPORTS.KEY_FROM)] = None,
    date_to: Annotated[dt.date | None, Query(alias=ACC_REPORTS.KEY_TO)] = None,
    fmt: Format = ACC_REPORTS.FORMAT_JSON,
) -> Response:
    m = Meter(ACC_REPORTS.METER_ROUTE_DAY_BOOK)
    try:
        entries = await ledger.entries(books, date_from, date_to, None, None)
        names = {a.id: a.name for a in await ledger.chart(books)}
        return deliver(entries, fmt, ACC_REPORTS.EXPORT_DAY_BOOK, names)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_REPORTS.PRINT_PATH, response_model=None)
async def print_route(
    doc_type: str, doc_id: str, books: AccountsBooks, fmt: Format = ACC_REPORTS.FORMAT_PDF
) -> Response:
    m = Meter(ACC_REPORTS.METER_ROUTE_PRINT)
    try:
        return await print_document(books, doc_type, doc_id, fmt)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
