"""Payroll routes (ACC_PAYROLL). Reads need `accounts:view`; writes `accounts:manage` (settings: `accounts:setup`).
The `accounts.payroll` feature is a paid add-on, off until a Super Admin switches it on."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from src.app.api.accounts.access import Books, feature_books
from src.app.api.accounts.payroll import schemas as s
from src.app.api.accounts.payroll import service
from src.core.artifacts.constants.default import ACC_PAYROLL, ACCOUNTS, MODULES
from src.core.utils.metering import Meter

router = APIRouter(prefix=ACCOUNTS.PREFIX, tags=[ACC_PAYROLL.TAG])

PayrollBooks = Annotated[Books, Depends(feature_books(MODULES.ACCOUNTS_PAYROLL))]
PayrollSetup = Annotated[Books, Depends(feature_books(MODULES.ACCOUNTS_PAYROLL, setup=True))]


@router.get(ACC_PAYROLL.SETTINGS_PATH)
async def get_settings(books: PayrollBooks) -> s.SettingsOut:
    m = Meter(ACC_PAYROLL.METER_SETTINGS_GET)
    try:
        return await service.get_settings(books)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.put(ACC_PAYROLL.SETTINGS_PATH)
async def save_settings(body: s.SettingsIn, books: PayrollSetup) -> s.SettingsOut:
    m = Meter(ACC_PAYROLL.METER_SETTINGS_SAVE)
    try:
        return await service.save_settings(books, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_PAYROLL.PROFILES_PATH)
async def list_profiles(books: PayrollBooks) -> list[s.ProfileOut]:
    m = Meter(ACC_PAYROLL.METER_PROFILES)
    try:
        return await service.list_profiles(books)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.put(ACC_PAYROLL.PROFILE_PATH)
async def save_profile(employee_id: str, body: s.ProfileIn, books: PayrollBooks) -> s.ProfileOut:
    m = Meter(ACC_PAYROLL.METER_PROFILE_SAVE)
    try:
        return await service.save_profile(books, employee_id, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_PAYROLL.RUNS_PATH)
async def list_runs(books: PayrollBooks) -> list[s.RunOut]:
    m = Meter(ACC_PAYROLL.METER_RUNS)
    try:
        return await service.list_runs(books)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_PAYROLL.RUNS_PATH, status_code=status.HTTP_201_CREATED)
async def create_run(body: s.RunIn, books: PayrollBooks) -> s.RunDetail:
    m = Meter(ACC_PAYROLL.METER_RUN_CREATE)
    try:
        return await service.create_run(books, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_PAYROLL.RUN_PATH)
async def get_run(run_id: str, books: PayrollBooks) -> s.RunDetail:
    m = Meter(ACC_PAYROLL.METER_RUN_GET)
    try:
        return await service.get_run(books, run_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_PAYROLL.RUN_RECALCULATE_PATH)
async def recalculate(run_id: str, books: PayrollBooks) -> s.RunDetail:
    m = Meter(ACC_PAYROLL.METER_RUN_RECALCULATE)
    try:
        return await service.recalculate(books, run_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.put(ACC_PAYROLL.RUN_LINE_PATH)
async def update_line(run_id: str, line_id: str, body: s.LineIn, books: PayrollBooks) -> s.RunDetail:
    m = Meter(ACC_PAYROLL.METER_RUN_LINE)
    try:
        return await service.update_line(books, run_id, line_id, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_PAYROLL.RUN_POST_PATH)
async def post_run(run_id: str, body: s.PostIn, books: PayrollBooks) -> s.RunDetail:
    m = Meter(ACC_PAYROLL.METER_RUN_POST)
    try:
        return await service.post_run(books, run_id, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_PAYROLL.RUN_PAY_PATH)
async def pay_run(run_id: str, body: s.PayIn, books: PayrollBooks) -> s.RunDetail:
    m = Meter(ACC_PAYROLL.METER_RUN_PAY)
    try:
        return await service.pay_run(books, run_id, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_PAYROLL.RUN_CANCEL_PATH)
async def cancel_run(run_id: str, body: s.CancelIn, books: PayrollBooks) -> s.RunDetail:
    m = Meter(ACC_PAYROLL.METER_RUN_CANCEL)
    try:
        return await service.cancel_run(books, run_id, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.delete(ACC_PAYROLL.RUN_PATH, status_code=status.HTTP_204_NO_CONTENT)
async def delete_run(run_id: str, books: PayrollBooks) -> Response:
    m = Meter(ACC_PAYROLL.METER_RUN_DELETE)
    try:
        await service.delete_run(books, run_id)
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
