"""Pieces every Sales document shares: customer and job checks, line snapshots and storage, row locks, log."""

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from src.app.api.accounts import engine
from src.app.api.accounts.access import Books
from src.app.api.accounts.sales import schemas as s
from src.app.api.accounts.setup import service as setup_service
from src.app.api.common import activity
from src.core.artifacts.constants.default import ACC_SALES, ACC_SETUP, ACCOUNTS, COL, IDS, MODULE_NAME, STATE
from src.core.exceptions import BadRequestError, NotFoundError
from src.core.lib import query
from src.core.lib.money import ZERO, line_amount
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models.accounts import AccCustomer, AccItem


@dataclass(frozen=True)
class LineData:
    """A validated document line with the item snapshot taken at save time."""

    item_id: str
    item_code: str
    name_en: str
    name_ar: str
    uom: str
    kind: str
    qty: Decimal
    rate: Decimal
    amount: Decimal
    est_unit_cost: Decimal


def company(books: Books, *conds: query.Cond | None) -> list[query.Cond | None]:
    """The company filter plus extra conditions. Pure."""
    return [query.eq(COL.COMPANY_ID, books.company_id), *conds]


def fmt_qty(value: Decimal) -> str:
    """A quantity without trailing zeros (`10`, `1.5`). Pure."""
    return format(value.normalize(), ACC_SALES.QTY_FORMAT)


def not_found(label: str) -> NotFoundError:
    """The 404 for a missing document. Pure."""
    return NotFoundError(ACC_SALES.MSG_NOT_FOUND.format(label=label))


async def log(books: Books, action: str, target: str, tx: query.Runner, details: str | None = None) -> None:
    """One activity-log entry in the caller's transaction (the recorder is metered)."""
    await activity.record(
        books.caller, action=action, module=MODULE_NAME.ACCOUNTS, target=target, details=details,
        company_id=books.company_id, tx=tx,
    )  # fmt: skip


async def get_customer(books: Books, customer_id: str, tx: query.Runner, *, active: bool = False) -> AccCustomer:
    """The customer (404 for another company's); with `active`, inactive customers are refused."""
    m = Meter(ACC_SALES.METER_CUSTOMER)
    try:
        row = await setup_service.get_party_row(books, ACC_SETUP.KIND_CUSTOMER, customer_id, tx)
        if active and row.status != STATE.ACTIVE:
            raise BadRequestError(ACC_SALES.MSG_CUSTOMER_INACTIVE.format(name=row.name))
        return row  # type: ignore[return-value]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def build_lines(tx: query.Runner, books: Books, inputs: list[s.LineIn]) -> list[LineData]:
    """Validates line inputs and snapshots item code, names and unit onto each line (spec 4, mock `buildLines`)."""
    m = Meter(ACC_SALES.METER_BUILD_LINES)
    try:
        if not inputs:
            raise BadRequestError(ACCOUNTS.MSG_NO_LINES)
        out: list[LineData] = []
        for position, entry in enumerate(inputs, start=1):
            item = await setup_service.get_item(books, entry.item_id, tx)
            if item.status != STATE.ACTIVE:
                raise BadRequestError(ACCOUNTS.MSG_ITEM_INACTIVE.format(code=item.code))
            if not entry.qty > 0:
                raise BadRequestError(ACCOUNTS.MSG_LINE_QTY.format(n=position))
            if entry.rate < 0:
                raise BadRequestError(ACCOUNTS.MSG_LINE_RATE.format(n=position))
            estimate = item.avg_cost if item.kind == ACCOUNTS.KIND_STOCK and item.avg_cost else item.purchase_price
            out.append(
                LineData(
                    item_id=item.id, item_code=item.code, name_en=item.name_en, name_ar=item.name_ar, uom=item.uom,
                    kind=item.kind, qty=entry.qty, rate=entry.rate, amount=line_amount(entry.qty, entry.rate),
                    est_unit_cost=estimate,
                )
            )  # fmt: skip
        return out
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def total_of(lines: list[LineData]) -> Decimal:
    """Document total: the sum of the rounded line amounts. Pure."""
    return sum((x.amount for x in lines), ZERO)


def net_of(lines: list[LineData], discount: Decimal) -> Decimal:
    """Lines total less the discount; 400 when the discount is larger. Pure, runs inside the caller's try."""
    gross = total_of(lines)
    if discount > gross:
        raise BadRequestError(ACC_SALES.MSG_DISCOUNT_OVER)
    return gross - discount


async def save_lines(
    tx: query.Runner, books: Books, model: type[query.Entity], fk_column: str, doc_id: str,
    lines: list[LineData], *, estimate: bool = False, unit_costs: dict[int, Decimal] | None = None,
) -> None:  # fmt: skip
    """Stores a document's lines (replace by calling `drop_lines` first)."""
    m = Meter(ACC_SALES.METER_SAVE_LINES)
    try:
        for position, line in enumerate(lines, start=1):
            values: dict[str, Any] = {
                COL.ID: new_id(IDS.ACC_LINE_PREFIX), COL.COMPANY_ID: books.company_id, fk_column: doc_id,
                COL.LINE_NO: position, COL.ITEM_ID: line.item_id, COL.ITEM_CODE: line.item_code,
                COL.NAME_EN: line.name_en, COL.NAME_AR: line.name_ar, COL.UOM: line.uom, COL.QTY: line.qty,
                COL.RATE: line.rate, COL.AMOUNT: line.amount,
            }  # fmt: skip
            if estimate:
                values[COL.EST_UNIT_COST] = line.est_unit_cost
            if unit_costs and position in unit_costs:
                values[COL.UNIT_COST] = unit_costs[position]
            await query.insert(model, values, actor=books.actor, tx=tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def drop_lines(tx: query.Runner, books: Books, model: type[query.Entity], fk_column: str, doc_id: str) -> None:
    """Soft-deletes a document's lines before they are rewritten."""
    m = Meter(ACC_SALES.METER_SAVE_LINES)
    try:
        await query.soft_delete(model, company(books, query.eq(fk_column, doc_id)), actor=books.actor, tx=tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def load_lines(
    books: Books, model: type[query.Entity], fk_column: str, doc_ids: list[str], tx: query.Runner = None
) -> dict[str, list[Any]]:
    """Lines of several documents, grouped by document id, in line order."""
    m = Meter(ACC_SALES.METER_LOAD_LINES)
    try:
        grouped: dict[str, list[Any]] = {doc_id: [] for doc_id in doc_ids}
        if not doc_ids:
            return grouped
        rows = await query.fetch_all(
            model, company(books, query.in_(fk_column, doc_ids)), order_by=[(COL.LINE_NO, False)], tx=tx
        )
        for row in rows:
            grouped[getattr(row, fk_column)].append(row)
        return grouped
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def lock_row(tx: query.Runner, books: Books, sql: str, row_id: str, label: str) -> None:
    """Locks a document row `FOR UPDATE` so two requests cannot post, cancel or pay it at once (404 if missing)."""
    m = Meter(ACC_SALES.METER_LOCK)
    try:
        found = await tx.fetch_value(sql, dict(id=row_id, company_id=books.company_id), name=ACC_SALES.METER_LOCK)
        if found is None:
            raise not_found(label)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def lock_items(tx: query.Runner, books: Books, item_ids: list[str]) -> dict[str, AccItem]:
    """Locks the items of a document in id order (no deadlocks between two documents) and returns them by id."""
    m = Meter(ACC_SALES.METER_LOCK_ITEMS)
    try:
        return {item_id: await engine.lock_item(tx, books, item_id) for item_id in sorted(set(item_ids))}
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def today() -> dt.date:
    """The business date today. Pure."""
    return dt.date.today()
