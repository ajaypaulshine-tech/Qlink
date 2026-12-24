"""Accounts masters: chart, customers, vendors, items, jobs, number series, settings (ACCOUNTS_API 6.1-6.3, 9.1, 9.4).
Everything needs `accounts:view` (reads) or `accounts:manage` (writes); setup screens need `accounts:setup`."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from src.app.api.accounts.access import Books, feature_books
from src.app.api.accounts.setup import schemas as s
from src.app.api.accounts.setup import service
from src.core.artifacts.constants.default import ACC_SETUP, ACCOUNTS, MODULES
from src.core.lib.cognitive import Translator
from src.core.utils.metering import Meter

router = APIRouter(prefix=ACCOUNTS.PREFIX, tags=[ACC_SETUP.TAG])

Accounting = Annotated[Books, Depends(feature_books(MODULES.ACCOUNTS_ACCOUNTING))]
AccountingSetup = Annotated[Books, Depends(feature_books(MODULES.ACCOUNTS_ACCOUNTING, setup=True))]
AnyBooks = Annotated[Books, Depends(feature_books())]
SalesBooks = Annotated[Books, Depends(feature_books(MODULES.ACCOUNTS_SALES))]
PurchaseBooks = Annotated[Books, Depends(feature_books(MODULES.ACCOUNTS_PURCHASES))]
InventoryBooks = Annotated[Books, Depends(feature_books(MODULES.ACCOUNTS_INVENTORY))]


# ── Chart ────────────────────────────────────────────────────────────────────


@router.get(ACC_SETUP.CHART_PATH)
async def list_chart(books: AnyBooks) -> list[s.AccountOut]:
    m = Meter(ACC_SETUP.METER_CHART_LIST)
    try:
        return await service.list_chart(books)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_SETUP.CHART_BALANCES_PATH)
async def chart_balances(
    books: AnyBooks, as_of: Annotated[str | None, Query(alias=ACC_SETUP.PARAM_AS_OF)] = None
) -> dict[str, str]:
    m = Meter(ACC_SETUP.METER_CHART_BALANCES)
    try:
        balances = await service.chart_balances(books, as_of)
        return {account_id: str(amount) for account_id, amount in balances.items()}
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_SETUP.CHART_PATH, status_code=status.HTTP_201_CREATED)
async def create_account(body: s.AccountIn, books: Accounting) -> s.AccountOut:
    m = Meter(ACC_SETUP.METER_CHART_CREATE)
    try:
        return await service.create_account(books, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.put(ACC_SETUP.CHART_ITEM_PATH)
async def update_account(account_id: str, body: s.AccountIn, books: Accounting) -> s.AccountOut:
    m = Meter(ACC_SETUP.METER_CHART_UPDATE)
    try:
        return await service.update_account(books, account_id, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.delete(ACC_SETUP.CHART_ITEM_PATH, status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(account_id: str, books: Accounting) -> Response:
    m = Meter(ACC_SETUP.METER_CHART_DELETE)
    try:
        await service.delete_account(books, account_id)
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Customers and vendors ────────────────────────────────────────────────────


@router.get(ACC_SETUP.CUSTOMERS_PATH)
async def list_customers(
    books: SalesBooks, search: str | None = None, status: str | None = None
) -> list[s.PartyWithBalance]:
    m = Meter(ACC_SETUP.METER_PARTY_LIST)
    try:
        return await service.list_parties(books, ACC_SETUP.KIND_CUSTOMER, search, status)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_SETUP.CUSTOMER_PATH)
async def get_customer(party_id: str, books: SalesBooks) -> s.PartyWithBalance:
    m = Meter(ACC_SETUP.METER_PARTY_GET)
    try:
        return await service.get_party(books, ACC_SETUP.KIND_CUSTOMER, party_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_SETUP.CUSTOMERS_PATH, status_code=status.HTTP_201_CREATED)
async def create_customer(body: s.PartyIn, books: SalesBooks) -> s.PartyOut:
    m = Meter(ACC_SETUP.METER_PARTY_CREATE)
    try:
        return await service.create_party(books, ACC_SETUP.KIND_CUSTOMER, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.put(ACC_SETUP.CUSTOMER_PATH)
async def update_customer(party_id: str, body: s.PartyIn, books: SalesBooks) -> s.PartyOut:
    m = Meter(ACC_SETUP.METER_PARTY_UPDATE)
    try:
        return await service.update_party(books, ACC_SETUP.KIND_CUSTOMER, party_id, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_SETUP.VENDORS_PATH)
async def list_vendors(
    books: PurchaseBooks, search: str | None = None, status: str | None = None
) -> list[s.PartyWithBalance]:
    m = Meter(ACC_SETUP.METER_PARTY_LIST)
    try:
        return await service.list_parties(books, ACC_SETUP.KIND_VENDOR, search, status)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_SETUP.VENDOR_PATH)
async def get_vendor(party_id: str, books: PurchaseBooks) -> s.PartyWithBalance:
    m = Meter(ACC_SETUP.METER_PARTY_GET)
    try:
        return await service.get_party(books, ACC_SETUP.KIND_VENDOR, party_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_SETUP.VENDORS_PATH, status_code=status.HTTP_201_CREATED)
async def create_vendor(body: s.PartyIn, books: PurchaseBooks) -> s.PartyOut:
    m = Meter(ACC_SETUP.METER_PARTY_CREATE)
    try:
        return await service.create_party(books, ACC_SETUP.KIND_VENDOR, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.put(ACC_SETUP.VENDOR_PATH)
async def update_vendor(party_id: str, body: s.PartyIn, books: PurchaseBooks) -> s.PartyOut:
    m = Meter(ACC_SETUP.METER_PARTY_UPDATE)
    try:
        return await service.update_party(books, ACC_SETUP.KIND_VENDOR, party_id, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Items ────────────────────────────────────────────────────────────────────


@router.get(ACC_SETUP.ITEMS_PATH)
async def list_items(
    books: InventoryBooks, search: str | None = None, kind: str | None = None, status: str | None = None
) -> list[s.ItemOut]:
    m = Meter(ACC_SETUP.METER_ITEM_LIST)
    try:
        return await service.list_items(books, search, kind, status)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_SETUP.ITEMS_PATH, status_code=status.HTTP_201_CREATED)
async def create_item(body: s.ItemIn, books: InventoryBooks) -> s.ItemOut:
    m = Meter(ACC_SETUP.METER_ITEM_CREATE)
    try:
        return await service.create_item(books, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_SETUP.ITEMS_TRANSLATE_PATH)
async def translate_item_names(body: s.TranslateIn, books: InventoryBooks, translator: Translator) -> s.TranslateOut:
    m = Meter(ACC_SETUP.METER_ITEM_TRANSLATE)
    try:
        return await service.translate_item_names(body, translator)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.put(ACC_SETUP.ITEM_PATH)
async def update_item(item_id: str, body: s.ItemIn, books: InventoryBooks) -> s.ItemOut:
    m = Meter(ACC_SETUP.METER_ITEM_UPDATE)
    try:
        return await service.update_item(books, item_id, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Jobs ─────────────────────────────────────────────────────────────────────


@router.get(ACC_SETUP.JOBS_PATH)
async def list_jobs(books: AnyBooks) -> list[s.JobOut]:
    m = Meter(ACC_SETUP.METER_JOB_LIST)
    try:
        return await service.list_jobs(books)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_SETUP.JOBS_PATH, status_code=status.HTTP_201_CREATED)
async def create_job(body: s.JobIn, books: AnyBooks) -> s.JobOut:
    m = Meter(ACC_SETUP.METER_JOB_SAVE)
    try:
        return await service.save_job(books, body, None)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.put(ACC_SETUP.JOB_PATH)
async def update_job(job_id: str, body: s.JobIn, books: AnyBooks) -> s.JobOut:
    m = Meter(ACC_SETUP.METER_JOB_SAVE)
    try:
        return await service.save_job(books, body, job_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Vehicles and employees (expense tags) ───────────────────────────────────


@router.get(ACC_SETUP.VEHICLES_PATH)
async def list_vehicles(books: AnyBooks) -> list[s.VehicleOut]:
    m = Meter(ACC_SETUP.METER_VEHICLE_LIST)
    try:
        return await service.list_vehicles(books)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_SETUP.VEHICLES_PATH, status_code=status.HTTP_201_CREATED)
async def create_vehicle(body: s.VehicleIn, books: AnyBooks) -> s.VehicleOut:
    m = Meter(ACC_SETUP.METER_VEHICLE_SAVE)
    try:
        return await service.save_vehicle(books, body, None)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.put(ACC_SETUP.VEHICLE_PATH)
async def update_vehicle(vehicle_id: str, body: s.VehicleIn, books: AnyBooks) -> s.VehicleOut:
    m = Meter(ACC_SETUP.METER_VEHICLE_SAVE)
    try:
        return await service.save_vehicle(books, body, vehicle_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_SETUP.EMPLOYEES_PATH)
async def list_employees(books: AnyBooks) -> list[s.EmployeeOut]:
    m = Meter(ACC_SETUP.METER_EMPLOYEE_LIST)
    try:
        return await service.list_employees(books)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Number series and settings ───────────────────────────────────────────────


@router.get(ACC_SETUP.SERIES_PATH)
async def list_series(books: AnyBooks) -> list[s.SeriesOut]:
    m = Meter(ACC_SETUP.METER_SERIES_LIST)
    try:
        return await service.list_series(books)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.put(ACC_SETUP.SERIES_ITEM_PATH)
async def update_series(doc_type: str, body: s.SeriesIn, books: AccountingSetup) -> s.SeriesOut:
    m = Meter(ACC_SETUP.METER_SERIES_UPDATE)
    try:
        return await service.update_series(books, doc_type, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_SETUP.SETTINGS_PATH)
async def get_settings(books: AnyBooks) -> s.SettingsOut:
    m = Meter(ACC_SETUP.METER_SETTINGS_GET)
    try:
        return await service.get_settings(books)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_SETUP.COMPANY_PATH)
async def get_print_company(books: AnyBooks) -> s.PrintCompanyOut:
    m = Meter(ACC_SETUP.METER_COMPANY_GET)
    try:
        return await service.print_company(books)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.patch(ACC_SETUP.SETTINGS_PATH)
async def update_settings(body: s.SettingsPatch, books: AccountingSetup) -> s.SettingsOut:
    m = Meter(ACC_SETUP.METER_SETTINGS_UPDATE)
    try:
        return await service.update_settings(books, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
