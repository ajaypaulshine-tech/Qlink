"""Reorder alerts: active stock items whose stock plus what is already on open purchase orders (DRAFT or SENT) is at
or below their reorder level, with a suggested quantity, and draft purchase orders made from them, one per vendor."""

import datetime as dt
from decimal import Decimal

from src.app.api.accounts.access import Books
from src.app.api.accounts.purchases import order_service
from src.app.api.accounts.purchases import schemas as po
from src.app.api.accounts.reorder import schemas as s
from src.app.api.common import modules
from src.core.artifacts.constants.default import ACC_PURCHASES, ACC_REORDER, ACCOUNTS, COL, MODULES, STATE
from src.core.exceptions import BadRequestError
from src.core.lib import query
from src.core.lib.money import ZERO, round3
from src.core.utils.metering import Meter
from src.db.models.accounts import AccItem, AccPurchaseOrder, AccPurchaseOrderLine, AccVendor


def _company(books: Books, *conds: query.Cond | None) -> list[query.Cond | None]:
    return [query.eq(COL.COMPANY_ID, books.company_id), *conds]


async def _on_order(books: Books) -> dict[str, Decimal]:
    """Quantity of each item on purchase orders not yet billed or cancelled."""
    m = Meter(ACC_REORDER.METER_ON_ORDER)
    try:
        orders = await query.fetch_all(
            AccPurchaseOrder, _company(books, query.in_(COL.STATUS, (ACCOUNTS.DRAFT, ACC_PURCHASES.PO_SENT)))
        )
        if not orders:
            return {}
        lines = await query.fetch_all(AccPurchaseOrderLine, [query.in_(COL.PURCHASE_ORDER_ID, [o.id for o in orders])])
        result: dict[str, Decimal] = {}
        for line in lines:
            result[line.item_id] = result.get(line.item_id, ZERO) + line.qty
        return result
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def suggestion(item: AccItem, on_order: Decimal) -> Decimal | None:
    """How much to order, or None when stock + on order is still above the reorder level. Without a reorder quantity,
    enough to get back to twice the level. Pure, no I/O."""
    if item.reorder_level is None:
        return None
    available = item.stock_qty + on_order
    if available > item.reorder_level:
        return None
    if item.reorder_qty:
        return round3(item.reorder_qty)
    refill = item.reorder_level * ACC_REORDER.REFILL_TIMES - available
    return round3(max(refill, Decimal(1)))


async def low_stock(books: Books) -> list[s.LowStockItem]:
    m = Meter(ACC_REORDER.METER_LIST)
    try:
        items = await query.fetch_all(
            AccItem,
            _company(books, query.eq(COL.KIND, ACCOUNTS.KIND_STOCK), query.eq(COL.STATUS, STATE.ACTIVE),
                     query.not_null(COL.REORDER_LEVEL)),
            order_by=[(COL.CODE, False)],
        )  # fmt: skip
        on_order = await _on_order(books)
        vendors = {v.id: v for v in await query.fetch_all(AccVendor, _company(books))}
        result: list[s.LowStockItem] = []
        for item in items:
            ordered = on_order.get(item.id, ZERO)
            qty = suggestion(item, ordered)
            if qty is None:
                continue
            vendor = vendors.get(item.preferred_vendor_id) if item.preferred_vendor_id else None
            result.append(
                s.LowStockItem(
                    item_id=item.id, code=item.code, name_en=item.name_en, uom=item.uom, stock_qty=item.stock_qty,
                    on_order_qty=ordered, reorder_level=item.reorder_level, reorder_qty=item.reorder_qty,
                    suggested_qty=qty, rate=item.purchase_price or item.avg_cost,
                    vendor_id=vendor.id if vendor else None, vendor_name=vendor.name if vendor else None,
                )
            )  # fmt: skip
        return result
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def create_orders(books: Books, body: s.OrdersIn) -> list[s.CreatedOrder]:
    """One draft purchase order per vendor from the picked lines. Each order is saved on its own, like one made by
    hand, so they can be edited and sent as usual."""
    m = Meter(ACC_REORDER.METER_ORDERS)
    try:
        await modules.assert_feature(books.caller, MODULES.ACCOUNTS_PURCHASES)
        if not body.lines:
            raise BadRequestError(ACC_REORDER.MSG_NO_LINES)
        today = dt.date.today()
        expected = body.expected_date or today + dt.timedelta(days=ACC_REORDER.EXPECTED_DAYS)
        by_vendor: dict[str, list[s.OrderLineIn]] = {}
        for line in body.lines:
            by_vendor.setdefault(line.vendor_id, []).append(line)
        created: list[s.CreatedOrder] = []
        for vendor_id, lines in by_vendor.items():
            order = await order_service.create_order(
                books,
                po.OrderIn(
                    vendor_id=vendor_id, date=today, expected_date=expected,
                    notes=ACC_REORDER.NOTES.format(date=today),
                    lines=[po.LineIn(item_id=x.item_id, qty=x.qty, rate=x.rate) for x in lines],
                ),
            )  # fmt: skip
            created.append(s.CreatedOrder(id=order.id, number=order.number, vendor_id=vendor_id, lines=len(lines)))
        return created
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
