"""A company's books are created the first time Accounts is used (ACCOUNTS_API 4.1):
settings, the default number series and the standard chart of accounts."""

from src.core.artifacts.constants.default import ACCOUNTS, COL, IDS, STATE
from src.core.lib import db, query
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models.accounts import AccAccount, AccNumberSeries, AccSettings

#: Companies whose books were found to exist, so later requests skip the check.
_ready: set[str] = set()


async def ensure_books(company_id: str, actor: str) -> None:
    m = Meter(ACCOUNTS.METER_SEED)
    try:
        if company_id in _ready:
            return
        if not await query.exists(AccSettings, [query.eq(COL.COMPANY_ID, company_id)]):
            await create_books(company_id, actor)
        else:
            await add_missing_series(company_id, actor)
            await add_missing_accounts(company_id, actor)
        _ready.add(company_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def add_missing_series(company_id: str, actor: str) -> None:
    """Gives a company created before a document type existed (e.g. purchase orders) its default series."""
    m = Meter(ACCOUNTS.METER_SEED_SERIES)
    try:
        have = {r.doc_type for r in await query.fetch_all(AccNumberSeries, [query.eq(COL.COMPANY_ID, company_id)])}
        for doc_type, label, prefix in ACCOUNTS.DEFAULT_SERIES:
            if doc_type in have:
                continue
            await query.insert(
                AccNumberSeries,
                dict(
                    id=new_id(IDS.ACC_SERIES_PREFIX), company_id=company_id, doc_type=doc_type, label=label,
                    prefix=prefix, next_number=1, padding=ACCOUNTS.DEFAULT_PADDING,
                ),
                actor=actor,
            )  # fmt: skip
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def add_missing_accounts(company_id: str, actor: str) -> None:
    """Gives books created before a system account existed (e.g. Sales Discounts) that account. A code the
    company already uses for something else is left alone; posting then names the missing account."""
    m = Meter(ACCOUNTS.METER_SEED_ACCOUNTS)
    try:
        rows = await query.fetch_all(AccAccount, [query.eq(COL.COMPANY_ID, company_id)])
        ids = {r.code: r.id for r in rows}
        keys = {r.system_key for r in rows if r.system_key}
        for row in rows:
            claim = ACCOUNTS.CLAIM_BY_CODE.get(row.code)
            if claim and claim not in keys and not row.system_key and row.type == _chart_type(row.code):
                await query.update(AccAccount, dict(system_key=claim), [query.eq(COL.ID, row.id)], actor=actor)
                keys.add(claim)
        for code, name, kind, parent, system_key, flags in ACCOUNTS.CHART:
            if not system_key or system_key in keys or code in ids or (parent and parent not in ids):
                continue
            ids[code] = new_id(IDS.ACC_ACCOUNT_PREFIX)
            await query.insert(
                AccAccount,
                dict(
                    id=ids[code], company_id=company_id, code=code, name=name, type=kind,
                    parent_id=ids[parent] if parent else None, is_group=ACCOUNTS.FLAG_GROUP in flags,
                    system_key=system_key, is_bank=ACCOUNTS.FLAG_BANK in flags, is_cash=ACCOUNTS.FLAG_CASH in flags,
                    is_trading=ACCOUNTS.FLAG_TRADING in flags, status=STATE.ACTIVE,
                ),
                actor=actor,
            )  # fmt: skip
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def _chart_type(code: str) -> str | None:
    """The account type the standard chart gives `code`. Pure, no I/O."""
    return next((kind for chart_code, _, kind, *_ in ACCOUNTS.CHART if chart_code == code), None)


async def create_books(company_id: str, actor: str) -> None:
    """Settings, series and chart in one transaction. A concurrent first request loses on the unique index."""
    m = Meter(ACCOUNTS.METER_SEED)
    try:
        async with db.transaction() as tx:
            await query.insert(
                AccSettings,
                dict(
                    id=new_id(IDS.ACC_SETTINGS_PREFIX),
                    company_id=company_id,
                    allow_negative_stock=False,
                    ageing_buckets=list(ACCOUNTS.DEFAULT_AGEING_BUCKETS),
                    fiscal_year_start_month=ACCOUNTS.DEFAULT_FISCAL_START_MONTH,
                ),
                actor=actor,
                tx=tx,
            )
            for doc_type, label, prefix in ACCOUNTS.DEFAULT_SERIES:
                await query.insert(
                    AccNumberSeries,
                    dict(
                        id=new_id(IDS.ACC_SERIES_PREFIX),
                        company_id=company_id,
                        doc_type=doc_type,
                        label=label,
                        prefix=prefix,
                        next_number=1,
                        padding=ACCOUNTS.DEFAULT_PADDING,
                    ),
                    actor=actor,
                    tx=tx,
                )
            ids: dict[str, str] = {}
            for code, name, kind, parent, system_key, flags in ACCOUNTS.CHART:
                ids[code] = new_id(IDS.ACC_ACCOUNT_PREFIX)
                await query.insert(
                    AccAccount,
                    dict(
                        id=ids[code],
                        company_id=company_id,
                        code=code,
                        name=name,
                        type=kind,
                        parent_id=ids[parent] if parent else None,
                        is_group=ACCOUNTS.FLAG_GROUP in flags,
                        system_key=system_key,
                        is_bank=ACCOUNTS.FLAG_BANK in flags,
                        is_cash=ACCOUNTS.FLAG_CASH in flags,
                        is_trading=ACCOUNTS.FLAG_TRADING in flags,
                        status=STATE.ACTIVE,
                    ),
                    actor=actor,
                    tx=tx,
                )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
