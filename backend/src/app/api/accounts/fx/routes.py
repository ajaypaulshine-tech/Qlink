"""Currency, exchange-rate and revaluation routes (ACC_FX). The `accounts.multicurrency` feature is a paid add-on,
off until switched on. Reads need `accounts:view`; currencies and rates need `accounts:setup`."""

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from src.app.api.accounts.access import Books, feature_books
from src.app.api.accounts.fx import revaluation, service
from src.app.api.accounts.fx import schemas as s
from src.core.artifacts.constants.default import ACC_FX, ACCOUNTS, MODULES
from src.core.utils.metering import Meter

router = APIRouter(prefix=ACCOUNTS.PREFIX, tags=[ACC_FX.TAG])

FxBooks = Annotated[Books, Depends(feature_books(MODULES.ACCOUNTS_MULTI_CURRENCY))]
FxSetup = Annotated[Books, Depends(feature_books(MODULES.ACCOUNTS_MULTI_CURRENCY, setup=True))]


@router.get(ACC_FX.CURRENCIES_PATH)
async def list_currencies(books: FxBooks) -> list[s.CurrencyOut]:
    m = Meter(ACC_FX.METER_CURRENCIES)
    try:
        return await service.list_currencies(books)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.put(ACC_FX.CURRENCIES_PATH)
async def save_currency(body: s.CurrencyIn, books: FxSetup) -> s.CurrencyOut:
    m = Meter(ACC_FX.METER_CURRENCY_SAVE)
    try:
        return await service.save_currency(books, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_FX.RATES_PATH)
async def list_rates(code: str, books: FxBooks) -> list[s.RateOut]:
    m = Meter(ACC_FX.METER_RATES)
    try:
        return await service.list_rates(books, code)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_FX.RATES_PATH)
async def save_rate(code: str, body: s.RateIn, books: FxSetup) -> list[s.RateOut]:
    m = Meter(ACC_FX.METER_RATE_SAVE)
    try:
        return await service.save_rate(books, code, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_FX.RATE_ON_PATH)
async def rate_on(code: str, books: FxBooks, day: Annotated[dt.date, Query(alias=ACC_FX.PARAM_DATE)]) -> s.RateOut:
    m = Meter(ACC_FX.METER_RATE_ON)
    try:
        return await service.get_rate_on(books, code, day)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_FX.REVALUATIONS_PATH)
async def list_revaluations(books: FxBooks) -> list[s.RevaluationOut]:
    m = Meter(ACC_FX.METER_REVALUATIONS)
    try:
        return await revaluation.list_all(books)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_FX.REVALUATION_PREVIEW_PATH)
async def preview_revaluation(body: s.RevaluationIn, books: FxBooks) -> s.RevaluationOut:
    m = Meter(ACC_FX.METER_REVALUATION_PREVIEW)
    try:
        return await revaluation.preview(books, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_FX.REVALUATIONS_PATH)
async def post_revaluation(body: s.RevaluationIn, books: FxBooks) -> s.RevaluationOut:
    m = Meter(ACC_FX.METER_REVALUATION_POST)
    try:
        return await revaluation.post(books, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_FX.REVALUATION_PATH)
async def get_revaluation(revaluation_id: str, books: FxBooks) -> s.RevaluationOut:
    m = Meter(ACC_FX.METER_REVALUATION_GET)
    try:
        return await revaluation.get(books, revaluation_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_FX.REVALUATION_CANCEL_PATH)
async def cancel_revaluation(revaluation_id: str, body: s.RevaluationCancelIn, books: FxBooks) -> s.RevaluationOut:
    m = Meter(ACC_FX.METER_REVALUATION_CANCEL)
    try:
        return await revaluation.cancel(books, revaluation_id, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
