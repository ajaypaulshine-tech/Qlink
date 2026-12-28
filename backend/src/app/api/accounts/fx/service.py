"""Currencies and exchange rates. The books are in KWD; a rate is KWD for one unit of a currency from a date on, and a
document takes the latest rate on or before its date unless the user types another one.

    rate = await rate_on(books, "USD", day)        # Decimal, 1 for KWD
    kwd = to_kwd(fx_amount, rate)                  # rounded to fils
"""

import datetime as dt
from decimal import ROUND_HALF_UP, Decimal

from src.app.api.accounts.access import Books
from src.app.api.accounts.fx import schemas as s
from src.app.api.common import activity
from src.core.artifacts.constants.default import ACC_FX, ACTION, COL, IDS, MODULE_NAME, STATE
from src.core.exceptions import BadRequestError
from src.core.lib import db, query
from src.core.lib.money import round3
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models.accounts import AccCurrency, AccExchangeRate

ONE = Decimal(1)
RATE_QUANTUM = Decimal(ACC_FX.RATE_QUANTUM)


def is_base(code: str | None) -> bool:
    return not code or code == ACC_FX.BASE


def to_kwd(amount: Decimal, rate: Decimal) -> Decimal:
    """A document-currency amount in KWD, rounded half up to fils. Pure, no I/O."""
    return round3(amount * rate)


def clean_rate(rate: Decimal) -> Decimal:
    return rate.quantize(RATE_QUANTUM, rounding=ROUND_HALF_UP)


def _company(books: Books, *conds: query.Cond | None) -> list[query.Cond | None]:
    return [query.eq(COL.COMPANY_ID, books.company_id), *conds]


async def _log(books: Books, action: str, target: str, tx: query.Runner, details: str | None = None) -> None:
    await activity.record(
        books.caller, action=action, module=MODULE_NAME.ACCOUNTS, target=target, details=details,
        company_id=books.company_id, tx=tx,
    )  # fmt: skip


async def currency(books: Books, code: str, tx: query.Runner = None, *, active: bool = True) -> AccCurrency:
    """The company's currency `code`; 400 when it is not set up (or inactive, with `active`)."""
    m = Meter(ACC_FX.METER_CURRENCIES)
    try:
        row = await query.fetch_one(AccCurrency, _company(books, query.eq(COL.CODE, code)), tx=tx)
        if row is None:
            raise BadRequestError(ACC_FX.MSG_NOT_FOUND.format(code=code))
        if active and row.status != STATE.ACTIVE:
            raise BadRequestError(ACC_FX.MSG_INACTIVE.format(code=code))
        return row
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def rate_on(books: Books, code: str | None, day: dt.date, tx: query.Runner = None) -> Decimal:
    """KWD for one unit of `code` on `day`: the latest rate on or before it. 1 for KWD; 400 when there is none."""
    m = Meter(ACC_FX.METER_RATE_ON)
    try:
        if is_base(code):
            return ONE
        rows = await query.fetch_all(
            AccExchangeRate,
            _company(books, query.eq(COL.CURRENCY_CODE, code), query.lte(COL.RATE_DATE, day)),
            order_by=[(COL.RATE_DATE, True)],
            tx=tx,
        )
        if not rows:
            raise BadRequestError(ACC_FX.MSG_NO_RATE.format(code=code, date=day))
        return rows[0].rate
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def list_currencies(books: Books) -> list[s.CurrencyOut]:
    m = Meter(ACC_FX.METER_CURRENCIES)
    try:
        rows = await query.fetch_all(AccCurrency, _company(books), order_by=[(COL.CODE, False)])
        rates = await query.fetch_all(AccExchangeRate, _company(books), order_by=[(COL.RATE_DATE, True)])
        latest: dict[str, AccExchangeRate] = {}
        for rate in rates:
            latest.setdefault(rate.currency_code, rate)
        return [
            s.CurrencyOut(
                code=r.code, name=r.name, decimals=r.decimals, status=r.status,
                rate=latest[r.code].rate if r.code in latest else None,
                rate_date=latest[r.code].rate_date if r.code in latest else None,
            )
            for r in rows
        ]  # fmt: skip
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _put_rate(books: Books, code: str, day: dt.date, rate: Decimal, tx: query.Runner) -> None:
    """Sets the rate of `code` from `day` (replacing one typed for the same day)."""
    m = Meter(ACC_FX.METER_RATE_PUT)
    try:
        await query.soft_delete(
            AccExchangeRate, _company(books, query.eq(COL.CURRENCY_CODE, code), query.eq(COL.RATE_DATE, day)),
            actor=books.actor, tx=tx,
        )  # fmt: skip
        await query.insert(
            AccExchangeRate,
            dict(
                id=new_id(IDS.ACC_EXCHANGE_RATE_PREFIX), company_id=books.company_id, currency_code=code,
                rate_date=day, rate=clean_rate(rate),
            ),
            actor=books.actor,
            tx=tx,
        )  # fmt: skip
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def save_currency(books: Books, body: s.CurrencyIn) -> s.CurrencyOut:
    """Adds a currency or changes its name, decimals or status (the code is the key), with an optional rate."""
    m = Meter(ACC_FX.METER_CURRENCY_SAVE)
    try:
        if is_base(body.code):
            raise BadRequestError(ACC_FX.MSG_BASE)
        async with db.transaction() as tx:
            existing = await query.fetch_one(AccCurrency, _company(books, query.eq(COL.CODE, body.code)), tx=tx)
            values = dict(name=body.name.strip(), decimals=body.decimals, status=body.status)
            if existing:
                await query.update(AccCurrency, values, [query.eq(COL.ID, existing.id)], actor=books.actor, tx=tx)
                action = ACTION.UPDATED
            else:
                row = dict(values, id=new_id(IDS.ACC_CURRENCY_PREFIX), company_id=books.company_id, code=body.code)
                await query.insert(AccCurrency, row, actor=books.actor, tx=tx)
                action = ACTION.CREATED
            if body.rate is not None:
                await _put_rate(books, body.code, body.rate_date or dt.date.today(), body.rate, tx)
            await _log(books, action, ACC_FX.TARGET_CURRENCY.format(code=body.code), tx)
        return next(c for c in await list_currencies(books) if c.code == body.code)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def list_rates(books: Books, code: str) -> list[s.RateOut]:
    m = Meter(ACC_FX.METER_RATES)
    try:
        await currency(books, code, active=False)
        rows = await query.fetch_all(
            AccExchangeRate, _company(books, query.eq(COL.CURRENCY_CODE, code)), order_by=[(COL.RATE_DATE, True)]
        )
        return [s.RateOut.of(r) for r in rows]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def save_rate(books: Books, code: str, body: s.RateIn) -> list[s.RateOut]:
    """Sets the rate from a date. Documents already saved keep the rate they were booked at."""
    m = Meter(ACC_FX.METER_RATE_SAVE)
    try:
        async with db.transaction() as tx:
            await currency(books, code, tx, active=False)
            await _put_rate(books, code, body.date, body.rate, tx)
            details = ACC_FX.DETAILS_RATE.format(rate=clean_rate(body.rate))
            await _log(books, ACTION.UPDATED, ACC_FX.TARGET_RATE.format(code=code, date=body.date), tx, details)
        return await list_rates(books, code)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def get_rate_on(books: Books, code: str, day: dt.date) -> s.RateOut:
    """The rate a new document dated `day` would take (the form fills it in)."""
    m = Meter(ACC_FX.METER_RATE_ON)
    try:
        if is_base(code):
            return s.RateOut(currency_code=ACC_FX.BASE, date=day, rate=ONE)
        await currency(books, code)
        return s.RateOut(currency_code=code, date=day, rate=await rate_on(books, code, day))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
