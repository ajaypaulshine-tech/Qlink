"""Delivery notes (ACCOUNTS_API 6.6). They only document the hand-over: no ledger posting and no stock movement
(decision D5, stock left on the invoice). Lines carry code, names, unit and quantity; never prices."""

from decimal import Decimal

from src.app.api.accounts import engine
from src.app.api.accounts.access import Books
from src.app.api.accounts.sales import common
from src.app.api.accounts.sales import schemas as s
from src.core.artifacts.constants.default import ACC_SALES, ACCOUNTS, ACTION, COL, IDS
from src.core.exceptions import BadRequestError, ConflictError
from src.core.lib import db, query
from src.core.lib.money import ZERO
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models.accounts import AccDeliveryNote, AccDeliveryNoteLine, AccSalesInvoice, AccSalesInvoiceLine


async def _fetch(books: Books, note_id: str, tx: query.Runner = None) -> AccDeliveryNote:
    row = await query.fetch_one(AccDeliveryNote, common.company(books, query.eq(COL.ID, note_id)), tx=tx)
    if row is None:
        raise common.not_found(ACC_SALES.LABEL_DELIVERY)
    return row


async def _outs(books: Books, rows: list[AccDeliveryNote], tx: query.Runner = None) -> list[s.DeliveryNoteOut]:
    m = Meter(ACC_SALES.METER_DN_OUT)
    try:
        lines = await common.load_lines(books, AccDeliveryNoteLine, COL.DELIVERY_NOTE_ID, [r.id for r in rows], tx)
        return [s.DeliveryNoteOut.of(r, lines[r.id]) for r in rows]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _delivered(tx: query.Runner, books: Books, invoice_id: str) -> dict[str, Decimal]:
    """Quantity of each item already delivered against an invoice."""
    m = Meter(ACC_SALES.METER_DN_DELIVERED)
    try:
        rows = await tx.fetch_all(
            ACC_SALES.SQL_DELIVERED, dict(company_id=books.company_id, invoice_id=invoice_id),
            name=ACC_SALES.METER_DN_DELIVERED,
        )  # fmt: skip
        return {r[COL.ITEM_ID]: Decimal(r[COL.QTY]) for r in rows}
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def list_notes(books: Books, invoice_id: str | None, customer_id: str | None) -> list[s.DeliveryNoteOut]:
    m = Meter(ACC_SALES.METER_DN_LIST)
    try:
        rows = await query.fetch_all(
            AccDeliveryNote,
            common.company(books, query.eq_if(COL.INVOICE_ID, invoice_id), query.eq_if(COL.CUSTOMER_ID, customer_id)),
        )
        rows.sort(key=lambda r: (r.doc_date, r.number), reverse=True)
        return await _outs(books, rows)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def get_note(books: Books, note_id: str, tx: query.Runner = None) -> s.DeliveryNoteOut:
    m = Meter(ACC_SALES.METER_DN_GET)
    try:
        return (await _outs(books, [await _fetch(books, note_id, tx)], tx))[0]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def create_note(books: Books, body: s.DeliveryNoteIn) -> s.DeliveryNoteOut:
    m = Meter(ACC_SALES.METER_DN_CREATE)
    try:
        async with db.transaction() as tx:
            await common.lock_row(tx, books, ACC_SALES.SQL_LOCK_INVOICE, body.invoice_id, ACC_SALES.LABEL_INVOICE)
            inv = await query.fetch_one(
                AccSalesInvoice, common.company(books, query.eq(COL.ID, body.invoice_id)), tx=tx
            )
            if inv is None or inv.status != ACCOUNTS.POSTED:
                raise ConflictError(ACC_SALES.MSG_DN_ONLY_POSTED)
            done = await _delivered(tx, books, inv.id)
            wanted = [x for x in body.lines if x.qty > 0]
            if not wanted:
                raise BadRequestError(ACC_SALES.MSG_DN_NO_QTY)
            inv_lines = (await common.load_lines(books, AccSalesInvoiceLine, COL.SALES_INVOICE_ID, [inv.id], tx))[
                inv.id
            ]
            picked: list[AccSalesInvoiceLine] = []
            quantities: list[Decimal] = []
            for want in wanted:
                same = [x for x in inv_lines if x.item_id == want.item_id]
                if not same:
                    raise BadRequestError(ACC_SALES.MSG_DN_NOT_ON_INVOICE)
                left = sum((x.qty for x in same), ZERO) - done.get(want.item_id, ZERO)
                if want.qty > left:
                    raise ConflictError(
                        ACC_SALES.MSG_DN_OVER.format(
                            code=same[0].item_code, left=common.fmt_qty(left), uom=same[0].uom
                        ),
                        code=ACCOUNTS.CODE_OVER_DELIVERY,
                    )  # fmt: skip
                done[want.item_id] = done.get(want.item_id, ZERO) + want.qty
                picked.append(same[0])
                quantities.append(want.qty)
            number = await engine.next_number(tx, books, ACCOUNTS.DELIVERY_NOTE)
            note_id = new_id(IDS.ACC_DELIVERY_PREFIX)
            await query.insert(
                AccDeliveryNote,
                {
                    COL.ID: note_id, COL.COMPANY_ID: books.company_id, COL.NUMBER: number, COL.INVOICE_ID: inv.id,
                    COL.CUSTOMER_ID: inv.customer_id, COL.DOC_DATE: body.date,
                    COL.DELIVERY_ADDRESS: body.delivery_address, COL.NOTES: body.notes,
                },
                actor=books.actor,
                tx=tx,
            )  # fmt: skip
            for position, (src, qty) in enumerate(zip(picked, quantities, strict=True), start=1):
                await query.insert(
                    AccDeliveryNoteLine,
                    {
                        COL.ID: new_id(IDS.ACC_LINE_PREFIX), COL.COMPANY_ID: books.company_id,
                        COL.DELIVERY_NOTE_ID: note_id, COL.LINE_NO: position, COL.ITEM_ID: src.item_id,
                        COL.ITEM_CODE: src.item_code, COL.NAME_EN: src.name_en, COL.NAME_AR: src.name_ar,
                        COL.UOM: src.uom, COL.QTY: qty,
                    },
                    actor=books.actor,
                    tx=tx,
                )  # fmt: skip
            await common.log(
                books, ACTION.CREATED, ACC_SALES.TARGET_DELIVERY.format(number=number), tx,
                ACC_SALES.DETAIL_DELIVERY_FOR.format(number=inv.number),
            )  # fmt: skip
            return await get_note(books, note_id, tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
