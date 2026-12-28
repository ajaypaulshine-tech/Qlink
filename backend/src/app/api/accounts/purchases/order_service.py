"""Purchase orders. Numbered when saved; they never post to the ledger or move stock. When the vendor's
invoice arrives, the order is converted into a draft bill carrying the same vendor, job and lines."""

import datetime as dt

from src.app.api.accounts import engine
from src.app.api.accounts.access import Books
from src.app.api.accounts.fx import documents as fxdocs
from src.app.api.accounts.fx.schemas import fx_fields, fx_line_fields
from src.app.api.accounts.purchases import schemas as s
from src.app.api.accounts.purchases import service as bills
from src.core.artifacts.constants.default import ACC_PURCHASES as P
from src.core.artifacts.constants.default import ACC_SETUP, ACCOUNTS, ACTION, COL, IDS
from src.core.exceptions import BadRequestError, ConflictError, NotFoundError
from src.core.lib import db, query
from src.core.lib.money import ZERO, round3
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models.accounts import AccPurchaseOrder, AccPurchaseOrderLine

#: Statuses after which an order is closed to edits, status changes and conversion.
_CLOSED = (P.PO_CONVERTED, P.PO_CANCELLED)


async def _fetch(books: Books, order_id: str, tx: query.Runner = None) -> AccPurchaseOrder:
    """The order, or 404 (also for another company's)."""
    row = await query.fetch_one(AccPurchaseOrder, bills._company(books, query.eq(COL.ID, order_id)), tx=tx)
    if row is None:
        raise NotFoundError(ACC_SETUP.MSG_NOT_FOUND.format(label=P.LABEL_ORDER))
    return row


def _open(row: AccPurchaseOrder) -> None:
    """409 when the order was converted or cancelled. Pure helper."""
    if row.status in _CLOSED:
        raise ConflictError(P.MSG_PO_LOCKED.format(status=row.status.lower()))


def _line_out(row: AccPurchaseOrderLine) -> s.LineOut:
    """Pure helper."""
    return s.LineOut(
        **fx_line_fields(row),
        id=row.id, item_id=row.item_id, item_code=row.item_code, name_en=row.name_en, name_ar=row.name_ar,
        uom=row.uom, qty=row.qty, rate=row.rate, amount=row.amount,
    )  # fmt: skip


async def _outs(books: Books, rows: list[AccPurchaseOrder], tx: query.Runner = None) -> list[s.OrderOut]:
    m = Meter(P.METER_PO_OUT)
    try:
        lines = await query.fetch_all(
            AccPurchaseOrderLine,
            bills._company(books, query.in_(COL.PURCHASE_ORDER_ID, [r.id for r in rows])),
            order_by=[(COL.LINE_NO, False)],
            tx=tx,
        )
        by_order: dict[str, list[s.LineOut]] = {}
        for line in lines:
            by_order.setdefault(line.purchase_order_id, []).append(_line_out(line))
        return [
            s.OrderOut(
                **fx_fields(r),
                id=r.id,
                number=r.number,
                vendor_id=r.vendor_id,
                date=r.doc_date,
                expected_date=r.expected_date,
                job_id=r.job_id,
                reference=r.reference,
                delivery_address=r.delivery_address,
                notes=r.notes,
                lines=by_order.get(r.id, []),
                total=r.total,
                status=r.status,
                bill_id=r.purchase_bill_id,
                created_at=r.creation_date,
                created_by=r.created_by,
            )  # fmt: skip
            for r in rows
        ]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _content(tx: query.Runner, books: Books, body: s.OrderIn) -> tuple[dict, list[dict], fxdocs.DocFx]:
    """Checks the form; returns the header values (KWD), the built lines and the order's currency."""
    m = Meter(P.METER_PO_CONTENT)
    try:
        vendor = await bills._vendor(books, body.vendor_id, tx, active=True)
        await engine.open_job(tx, books, body.job_id)
        if body.expected_date < body.date:
            raise BadRequestError(P.MSG_PO_EXPECTED_BEFORE)
        doc = await fxdocs.resolve(
            books, body.currency_code, body.exchange_rate, body.date, tx, default=vendor.currency_code
        )
        lines = await bills._item_lines(tx, books, fxdocs.lines_in_kwd(body.lines, doc))
        header = {
            COL.VENDOR_ID: body.vendor_id, COL.DOC_DATE: body.date, COL.EXPECTED_DATE: body.expected_date,
            COL.JOB_ID: body.job_id or None, COL.REFERENCE: body.reference,
            COL.DELIVERY_ADDRESS: body.delivery_address, COL.NOTES: body.notes,
            COL.TOTAL: round3(sum((x[COL.AMOUNT] for x in lines), ZERO)),
        }  # fmt: skip
        return header, lines, doc
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _save_lines(tx: query.Runner, books: Books, order_id: str, lines: list[dict]) -> None:
    """Replaces the order's lines. Thin: runs inside the caller's try."""
    await query.soft_delete(
        AccPurchaseOrderLine, bills._company(books, query.eq(COL.PURCHASE_ORDER_ID, order_id)),
        actor=books.actor, tx=tx,
    )  # fmt: skip
    for line in lines:
        await query.insert(
            AccPurchaseOrderLine,
            {COL.COMPANY_ID: books.company_id, COL.PURCHASE_ORDER_ID: order_id, **line},
            actor=books.actor,
            tx=tx,
        )


async def list_orders(books: Books, vendor_id: str | None, status: str | None, search: str | None) -> list[s.OrderOut]:
    m = Meter(P.METER_PO_LIST)
    try:
        rows = await query.fetch_all(
            AccPurchaseOrder,
            bills._company(
                books, query.eq_if(COL.VENDOR_ID, vendor_id), query.eq_if(COL.STATUS, status),
                query.search([COL.NUMBER, COL.REFERENCE], search),
            ),
        )  # fmt: skip
        rows.sort(key=lambda r: (r.doc_date, r.number), reverse=True)
        return await _outs(books, rows)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def get_order(books: Books, order_id: str, tx: query.Runner = None) -> s.OrderOut:
    m = Meter(P.METER_PO_GET)
    try:
        return (await _outs(books, [await _fetch(books, order_id, tx)], tx))[0]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def create_order(books: Books, body: s.OrderIn) -> s.OrderOut:
    m = Meter(P.METER_PO_CREATE)
    try:
        async with db.transaction() as tx:
            header, lines, doc = await _content(tx, books, body)
            number = await engine.next_number(tx, books, ACCOUNTS.PURCHASE_ORDER)
            order_id = new_id(IDS.ACC_PURCHASE_ORDER_PREFIX)
            await query.insert(
                AccPurchaseOrder,
                {
                    COL.ID: order_id,
                    COL.COMPANY_ID: books.company_id,
                    COL.NUMBER: number,
                    COL.STATUS: ACCOUNTS.DRAFT,
                    **header,
                },
                actor=books.actor,
                tx=tx,
            )
            await _save_lines(tx, books, order_id, lines)
            await _store_fx(tx, books, order_id, doc, body)
            await bills._log(
                books, ACTION.CREATED, P.TARGET_ORDER.format(number=number), tx,
                P.DETAIL_TOTAL.format(amount=header[COL.TOTAL]),
            )  # fmt: skip
            return await get_order(books, order_id, tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _store_fx(tx: query.Runner, books: Books, order_id: str, doc: fxdocs.DocFx, body: s.OrderIn) -> None:
    """Thin: runs inside the caller's try."""
    await fxdocs.store(
        tx, books, AccPurchaseOrder, order_id, doc, line_model=AccPurchaseOrderLine,
        fk_column=COL.PURCHASE_ORDER_ID, lines=body.lines,
    )  # fmt: skip


async def update_order(books: Books, order_id: str, body: s.OrderIn) -> s.OrderOut:
    m = Meter(P.METER_PO_UPDATE)
    try:
        async with db.transaction() as tx:
            row = await _fetch(books, order_id, tx)
            _open(row)
            header, lines, doc = await _content(tx, books, body)
            await query.update(AccPurchaseOrder, header, [query.eq(COL.ID, order_id)], actor=books.actor, tx=tx)
            await _save_lines(tx, books, order_id, lines)
            await _store_fx(tx, books, order_id, doc, body)
            await bills._log(books, ACTION.UPDATED, P.TARGET_ORDER.format(number=row.number), tx)
            return await get_order(books, order_id, tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def set_status(books: Books, order_id: str, status: str) -> s.OrderOut:
    m = Meter(P.METER_PO_STATUS)
    try:
        async with db.transaction() as tx:
            row = await _fetch(books, order_id, tx)
            _open(row)
            await query.update(
                AccPurchaseOrder, {COL.STATUS: status}, [query.eq(COL.ID, order_id)], actor=books.actor, tx=tx
            )
            await bills._log(
                books, ACTION.UPDATED, P.TARGET_ORDER.format(number=row.number), tx,
                P.DETAIL_MARKED.format(status=status.lower()),
            )  # fmt: skip
            return await get_order(books, order_id, tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def cancel_order(books: Books, order_id: str, reason: str) -> s.OrderOut:
    """The order is kept, marked cancelled (nothing posted, so there is nothing to reverse)."""
    m = Meter(P.METER_PO_CANCEL)
    try:
        async with db.transaction() as tx:
            row = await _fetch(books, order_id, tx)
            _open(row)
            clean = bills._reason(reason)
            await query.update(
                AccPurchaseOrder, {COL.STATUS: P.PO_CANCELLED}, [query.eq(COL.ID, order_id)], actor=books.actor, tx=tx
            )
            await bills._log(books, ACTION.CANCELLED, P.TARGET_ORDER.format(number=row.number), tx, clean)
            return await get_order(books, order_id, tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def convert_to_bill(books: Books, order_id: str) -> s.BillOut:
    """One click: a draft bill with the order's vendor, job and lines, dated today, due on the vendor's terms.
    The user adds the vendor's invoice number and posts it when the goods and invoice arrive."""
    m = Meter(P.METER_PO_CONVERT)
    try:
        async with db.transaction() as tx:
            row = await _fetch(books, order_id, tx)
            _open(row)
            vendor = await bills._vendor(books, row.vendor_id, tx, active=True)
            lines = await query.fetch_all(
                AccPurchaseOrderLine,
                bills._company(books, query.eq(COL.PURCHASE_ORDER_ID, row.id)),
                order_by=[(COL.LINE_NO, False)],
                tx=tx,
            )
            today = dt.date.today()
            # The bill keeps the order's currency and prices, at today's rate (the bill is what is booked).
            doc = fxdocs.of(row)
            bill_id, _total = await bills.insert_draft_bill(
                tx, books,
                s.BillIn(
                    vendor_id=row.vendor_id, date=today, due_date=today + dt.timedelta(days=vendor.payment_terms_days),
                    job_id=row.job_id, reference=row.number, notes=row.notes, currency_code=doc.code,
                    lines=[s.LineIn(item_id=x.item_id, qty=x.qty, rate=fxdocs.entered_rate(x, doc)) for x in lines],
                ),
            )  # fmt: skip
            await query.update(
                AccPurchaseOrder,
                {COL.STATUS: P.PO_CONVERTED, COL.PURCHASE_BILL_ID: bill_id},
                [query.eq(COL.ID, row.id)],
                actor=books.actor,
                tx=tx,
            )
            await bills._log(books, ACTION.CREATED, P.TARGET_BILL_FROM_ORDER.format(number=row.number), tx)
            return await bills._bill_view(books, bill_id, tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
