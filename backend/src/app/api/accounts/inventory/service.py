"""Stock adjustments: count corrections, damage, samples (ACCOUNTS_API 8.4).
Mirrors the frontend mock's `adjustments.service.ts`.

    Stock added:   Dr Inventory / Cr Stock adjustments   (at the given cost, default average cost)
    Stock removed: Dr Stock adjustments / Cr Inventory   (at the average cost)
"""

import datetime as dt
from decimal import Decimal

from src.app.api.accounts import engine
from src.app.api.accounts.access import Books
from src.app.api.accounts.inventory import schemas as s
from src.app.api.common import activity
from src.core.artifacts.constants.default import ACC_INVENTORY, ACCOUNTS, ACTION, COL, IDS, MODULE_NAME, TEXT
from src.core.exceptions import BadRequestError, ConflictError, NotFoundError
from src.core.lib import db, query
from src.core.lib.money import ZERO, line_amount
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models.accounts import AccItem, AccStockAdjustment, AccStockAdjustmentLine


def _company(books: Books, *conds: query.Cond | None) -> list[query.Cond | None]:
    return [query.eq(COL.COMPANY_ID, books.company_id), *conds]


async def _views(tx: query.Runner, books: Books, rows: list[AccStockAdjustment]) -> list[s.AdjustmentOut]:
    m = Meter(ACC_INVENTORY.METER_VIEWS)
    try:
        if not rows:
            return []
        lines = await query.fetch_all(
            AccStockAdjustmentLine,
            _company(books, query.in_(COL.STOCK_ADJUSTMENT_ID, [r.id for r in rows])),
            order_by=[(COL.LINE_NO, False)],
            tx=tx,
        )
        return [
            s.AdjustmentOut(
                id=r.id,
                number=r.number,
                date=r.doc_date,
                reason=r.reason,
                notes=r.notes,
                total=r.total,
                lines=[
                    s.AdjustmentLineOut(
                        id=x.id,
                        item_id=x.item_id,
                        item_code=x.item_code,
                        name_en=x.name_en,
                        name_ar=x.name_ar,
                        uom=x.uom,
                        qty=x.qty,
                        unit_cost=x.unit_cost,
                        value=x.value,
                    )
                    for x in lines
                    if x.stock_adjustment_id == r.id
                ],
                status=r.status,
                created_at=r.creation_date,
                created_by=r.created_by,
                cancelled_at=r.cancelled_at,
                cancel_reason=r.cancel_reason,
            )
            for r in rows
        ]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _get_row(tx: query.Runner, books: Books, adjustment_id: str) -> AccStockAdjustment:
    row = await query.fetch_one(AccStockAdjustment, _company(books, query.eq(COL.ID, adjustment_id)), tx=tx)
    if row is None:
        raise NotFoundError(ACC_INVENTORY.MSG_NOT_FOUND)
    return row


async def list_adjustments(books: Books, item_id: str | None) -> list[s.AdjustmentOut]:
    m = Meter(ACC_INVENTORY.METER_LIST)
    try:
        ids: list[str] | None = None
        if item_id:
            hits = await query.fetch_all(AccStockAdjustmentLine, _company(books, query.eq(COL.ITEM_ID, item_id)))
            ids = sorted({x.stock_adjustment_id for x in hits})
            if not ids:
                return []
        rows = await query.fetch_all(
            AccStockAdjustment,
            _company(books, query.in_(COL.ID, ids) if ids is not None else None),
            order_by=[(COL.DOC_DATE, True), (COL.NUMBER, True)],
        )
        return await _views(None, books, rows)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def get_adjustment(books: Books, adjustment_id: str) -> s.AdjustmentOut:
    m = Meter(ACC_INVENTORY.METER_GET)
    try:
        return (await _views(None, books, [await _get_row(None, books, adjustment_id)]))[0]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _apply_line(
    tx: query.Runner, books: Books, item: AccItem, line: s.AdjustmentLineIn, meta: engine.MovementMeta
) -> tuple[Decimal, Decimal]:
    """Moves one item's stock; returns (unit cost, signed value)."""
    m = Meter(ACC_INVENTORY.METER_APPLY_LINE)
    try:
        if item.kind != ACCOUNTS.KIND_STOCK:
            raise BadRequestError(ACC_INVENTORY.MSG_SERVICE.format(code=item.code))
        if line.qty > 0:
            unit_cost = line.unit_cost if line.unit_cost is not None else (item.avg_cost or item.purchase_price)
            if unit_cost < 0:
                raise BadRequestError(ACC_INVENTORY.MSG_COST_NEGATIVE.format(code=item.code))
            await engine.stock_in(tx, books, item, line.qty, unit_cost, meta)
            return unit_cost, line_amount(line.qty, unit_cost)
        _, unit_cost = await engine.stock_out(tx, books, item, -line.qty, meta)
        return unit_cost, -line_amount(-line.qty, unit_cost)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def create_adjustment(books: Books, body: s.AdjustmentIn) -> s.AdjustmentOut:
    m = Meter(ACC_INVENTORY.METER_CREATE)
    try:
        async with db.transaction() as tx:
            await engine.assert_open_period(tx, books, body.date)
            reason = body.reason.strip()
            if len(reason) < ACC_INVENTORY.REASON_MIN:
                raise BadRequestError(ACC_INVENTORY.MSG_REASON)
            inputs = [x for x in body.lines if x.qty != 0]
            if not inputs:
                raise BadRequestError(ACC_INVENTORY.MSG_NO_CHANGE)
            if len({x.item_id for x in inputs}) != len(inputs):
                raise BadRequestError(ACC_INVENTORY.MSG_DUPLICATE)
            adjustment_id = new_id(IDS.ACC_ADJUSTMENT_PREFIX)
            number = await engine.next_number(tx, books, ACCOUNTS.STOCK_ADJUSTMENT)
            meta = engine.MovementMeta(
                date=body.date,
                doc_type=ACCOUNTS.STOCK_ADJUSTMENT,
                source_id=adjustment_id,
                number=number,
                party_name=reason,
            )
            locked = {
                x.item_id: await engine.lock_item(tx, books, x.item_id) for x in sorted(inputs, key=lambda y: y.item_id)
            }
            await query.insert(
                AccStockAdjustment,
                dict(
                    id=adjustment_id,
                    company_id=books.company_id,
                    number=number,
                    doc_date=body.date,
                    reason=reason,
                    notes=(body.notes or TEXT.EMPTY).strip() or None,
                    total=ZERO,
                    status=ACCOUNTS.POSTED,
                ),
                actor=books.actor,
                tx=tx,
            )
            added = removed = ZERO
            for position, line in enumerate(inputs, start=1):
                item = locked[line.item_id]
                unit_cost, value = await _apply_line(tx, books, item, line, meta)
                added += max(value, ZERO)
                removed += max(-value, ZERO)
                await query.insert(
                    AccStockAdjustmentLine,
                    dict(
                        id=new_id(IDS.ACC_LINE_PREFIX),
                        company_id=books.company_id,
                        stock_adjustment_id=adjustment_id,
                        line_no=position,
                        item_id=item.id,
                        item_code=item.code,
                        name_en=item.name_en,
                        name_ar=item.name_ar,
                        uom=item.uom,
                        qty=line.qty,
                        unit_cost=unit_cost,
                        value=value,
                    ),
                    actor=books.actor,
                    tx=tx,
                )
            net = added - removed
            if net != 0:
                accounts = await engine.system_accounts(books, tx=tx)
                inventory = accounts[ACCOUNTS.SYS_INVENTORY].id
                adjust = accounts[ACCOUNTS.SYS_STOCK_ADJUSTMENT].id
                await engine.post(
                    tx,
                    books,
                    date=body.date,
                    doc_type=ACCOUNTS.STOCK_ADJUSTMENT,
                    source_id=adjustment_id,
                    number=number,
                    narration=ACC_INVENTORY.NARRATION.format(reason=reason),
                    lines=[
                        engine.EntryLine(account_id=inventory, debit=max(net, ZERO), credit=max(-net, ZERO)),
                        engine.EntryLine(account_id=adjust, debit=max(-net, ZERO), credit=max(net, ZERO)),
                    ],
                )
            await query.update(
                AccStockAdjustment, dict(total=net), [query.eq(COL.ID, adjustment_id)], actor=books.actor, tx=tx
            )
            await activity.record(
                books.caller,
                action=ACTION.CREATED,
                module=MODULE_NAME.ACCOUNTS,
                target=ACC_INVENTORY.TARGET.format(number=number),
                details=ACC_INVENTORY.DETAILS.format(reason=reason, total=net),
                company_id=books.company_id,
                tx=tx,
            )
            return (await _views(tx, books, [await _get_row(tx, books, adjustment_id)]))[0]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def cancel_adjustment(books: Books, adjustment_id: str, body: s.CancelIn) -> s.AdjustmentOut:
    """Additions leave at their cost, removals come back at theirs, and the entry is reversed."""
    m = Meter(ACC_INVENTORY.METER_CANCEL)
    try:
        async with db.transaction() as tx:
            row = await _get_row(tx, books, adjustment_id)
            if row.status != ACCOUNTS.POSTED:
                raise ConflictError(ACC_INVENTORY.MSG_ONLY_POSTED)
            reason = body.reason.strip()
            if len(reason) < ACCOUNTS.CANCEL_REASON_MIN:
                raise BadRequestError(ACC_INVENTORY.MSG_CANCEL_REASON)
            today = dt.date.today()
            await engine.assert_open_period(tx, books, today)
            meta = engine.MovementMeta(
                date=today,
                doc_type=ACCOUNTS.STOCK_ADJUSTMENT,
                source_id=row.id,
                number=ACC_INVENTORY.CANCELLED_SUFFIX.format(number=row.number),
                party_name=row.reason,
            )
            lines = await query.fetch_all(
                AccStockAdjustmentLine,
                _company(books, query.eq(COL.STOCK_ADJUSTMENT_ID, row.id)),
                order_by=[(COL.LINE_NO, False)],
                tx=tx,
            )
            locked = {
                x.item_id: await engine.lock_item(tx, books, x.item_id) for x in sorted(lines, key=lambda y: y.item_id)
            }
            for line in lines:
                item = locked[line.item_id]
                if line.qty > 0:
                    await engine.stock_out_at_cost(tx, books, item, line.qty, line.unit_cost, meta)
                else:
                    await engine.stock_in(tx, books, item, -line.qty, line.unit_cost, meta)
            await engine.reverse_entries(tx, books, row.id, row.number)
            await query.update(
                AccStockAdjustment,
                dict(status=ACCOUNTS.CANCELLED, cancelled_at=dt.datetime.now(dt.UTC), cancel_reason=reason),
                [query.eq(COL.ID, row.id)],
                actor=books.actor,
                tx=tx,
            )
            await activity.record(
                books.caller,
                action=ACTION.CANCELLED,
                module=MODULE_NAME.ACCOUNTS,
                target=ACC_INVENTORY.TARGET.format(number=row.number),
                details=reason,
                company_id=books.company_id,
                tx=tx,
            )
            return (await _views(tx, books, [await _get_row(tx, books, row.id)]))[0]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
