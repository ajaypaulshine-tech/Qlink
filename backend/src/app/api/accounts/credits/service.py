"""Applying unused credit to open documents after the fact (ACCOUNTS_API 8.5). No ledger posting: the money is
already on the party's account; this only records which invoice or bill it settles.
Mirrors the frontend mock's `credits.service.ts`.

    Customers: a receipt held on account, or a credit note's unused credit -> an open invoice.
    Vendors:   a payment held as an advance, or a purchase return's unused credit -> an open bill.
"""

from decimal import Decimal

from src.app.api.accounts import engine
from src.app.api.accounts.access import Books
from src.app.api.accounts.credits import schemas as s
from src.app.api.accounts.setup import service as setup_service
from src.app.api.common import activity, modules
from src.core.artifacts.constants.default import (
    ACC_CREDITS,
    ACC_SETUP,
    ACCOUNTS,
    ACTION,
    COL,
    MODULE_NAME,
    MODULES,
)
from src.core.exceptions import BadRequestError, ConflictError, NotFoundError
from src.core.lib import db, query
from src.core.lib.money import ZERO
from src.core.utils.metering import Meter
from src.db.models.accounts import (
    AccAllocation,
    AccCreditNote,
    AccPurchaseBill,
    AccPurchaseReturn,
    AccReceipt,
    AccSalesInvoice,
    AccVendorPayment,
)

#: source -> (allocation payment type, model, party column, number of the target document, "used" is allocations)
_CUSTOMER_SOURCES = (ACC_CREDITS.SOURCE_RECEIPT, ACC_CREDITS.SOURCE_CREDIT_NOTE)
_PAYMENT_TYPE = {
    ACC_CREDITS.SOURCE_RECEIPT: ACCOUNTS.ALLOC_RECEIPT,
    ACC_CREDITS.SOURCE_CREDIT_NOTE: ACCOUNTS.ALLOC_CREDIT_NOTE,
    ACC_CREDITS.SOURCE_PAYMENT: ACCOUNTS.ALLOC_VENDOR_PAYMENT,
    ACC_CREDITS.SOURCE_PURCHASE_RETURN: ACCOUNTS.ALLOC_PURCHASE_RETURN,
}
_SOURCE_MODEL: dict[str, type[query.Entity]] = {
    ACC_CREDITS.SOURCE_RECEIPT: AccReceipt,
    ACC_CREDITS.SOURCE_CREDIT_NOTE: AccCreditNote,
    ACC_CREDITS.SOURCE_PAYMENT: AccVendorPayment,
    ACC_CREDITS.SOURCE_PURCHASE_RETURN: AccPurchaseReturn,
}


async def _held_money(
    books: Books, model: type[AccReceipt] | type[AccVendorPayment], party_column: str, party_id: str, source: str
) -> list[s.AvailableCredit]:
    """Receipts / payments of the party minus what their live allocations already settled."""
    rows = await query.fetch_all(
        model,
        [
            query.eq(COL.COMPANY_ID, books.company_id),
            query.eq(party_column, party_id),
            query.eq(COL.STATUS, ACCOUNTS.POSTED),
        ],
    )
    if not rows:
        return []
    used = await query.fetch_all(
        AccAllocation,
        [
            query.eq(COL.COMPANY_ID, books.company_id),
            query.eq(COL.PAYMENT_TYPE, _PAYMENT_TYPE[source]),
            query.in_(COL.PAYMENT_ID, [r.id for r in rows]),
        ],
    )
    return [
        s.AvailableCredit(
            source=source,
            id=r.id,
            number=r.number,
            date=r.doc_date,
            available=r.amount - sum((a.amount for a in used if a.payment_id == r.id), ZERO),
        )
        for r in rows
    ]


async def _credit_documents(
    books: Books, model: type[AccCreditNote] | type[AccPurchaseReturn], party_column: str, party_id: str, source: str
) -> list[s.AvailableCredit]:
    """Credit notes / purchase returns of the party with unused credit (`total - allocated`)."""
    rows = await query.fetch_all(
        model,
        [
            query.eq(COL.COMPANY_ID, books.company_id),
            query.eq(party_column, party_id),
            query.eq(COL.STATUS, ACCOUNTS.POSTED),
        ],
    )
    return [
        s.AvailableCredit(source=source, id=r.id, number=r.number, date=r.doc_date, available=r.total - r.allocated)
        for r in rows
    ]


async def _available(books: Books, kind: str, party_id: str) -> list[s.AvailableCredit]:
    """Unused money and credit of a customer or vendor, oldest first."""
    m = Meter(ACC_CREDITS.METER_AVAILABLE)
    try:
        if kind == ACC_SETUP.KIND_CUSTOMER:
            found = await _held_money(books, AccReceipt, COL.CUSTOMER_ID, party_id, ACC_CREDITS.SOURCE_RECEIPT)
            found += await _credit_documents(
                books, AccCreditNote, COL.CUSTOMER_ID, party_id, ACC_CREDITS.SOURCE_CREDIT_NOTE
            )
        else:
            found = await _held_money(books, AccVendorPayment, COL.VENDOR_ID, party_id, ACC_CREDITS.SOURCE_PAYMENT)
            found += await _credit_documents(
                books, AccPurchaseReturn, COL.VENDOR_ID, party_id, ACC_CREDITS.SOURCE_PURCHASE_RETURN
            )
        return sorted((c for c in found if c.available > 0), key=lambda c: (c.date, c.number))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def credits_for(books: Books, kind: str, party_id: str) -> list[s.AvailableCredit]:
    m = Meter(ACC_CREDITS.METER_CUSTOMER if kind == ACC_SETUP.KIND_CUSTOMER else ACC_CREDITS.METER_VENDOR)
    try:
        await setup_service.get_party_row(books, kind, party_id)
        return await _available(books, kind, party_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _lock(tx: query.Runner, books: Books, model: type[query.Entity], row_id: str) -> None:
    """Locks a row `FOR UPDATE` so two applications cannot both spend the same credit."""
    m = Meter(ACC_CREDITS.METER_LOCK)
    try:
        await tx.fetch_one(
            ACC_CREDITS.SQL_LOCK_ROW.format(table=model.table_name()),
            dict(id=row_id, company_id=books.company_id),
            name=ACC_CREDITS.METER_LOCK,
        )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def auto_apply(
    tx: query.Runner, books: Books, kind: str, party_id: str, document_id: str, outstanding: Decimal
) -> str | None:
    """Settles a just-posted invoice (customer) or bill (vendor) from the party's unused credit, oldest first, inside
    the posting's transaction, so the document's status matches the party balance the ledger already nets.
    Returns what was applied, for the posting's activity-log line, or None when there was nothing to apply."""
    m = Meter(ACC_CREDITS.METER_AUTO_APPLY)
    try:
        customer_side = kind == ACC_SETUP.KIND_CUSTOMER
        candidates = await _available(books, kind, party_id)
        for credit in candidates:
            await _lock(tx, books, _SOURCE_MODEL[credit.source], credit.id)
        # Re-read once the sources are locked: another apply may have used some of them in between.
        applied: list[str] = []
        for credit in await _available(books, kind, party_id) if candidates else []:
            if outstanding <= 0:
                break
            amount = min(credit.available, outstanding)
            await engine.allocate(
                tx, books, payment_type=_PAYMENT_TYPE[credit.source], payment_id=credit.id,
                document_type=ACCOUNTS.DOC_INVOICE if customer_side else ACCOUNTS.DOC_BILL, document_id=document_id,
                amount=amount,
            )  # fmt: skip
            outstanding -= amount
            applied.append(ACC_CREDITS.DETAILS.format(amount=amount, credit=credit.number))
        return ACC_CREDITS.DETAILS_SEPARATOR.join(applied) or None
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def apply_credit(books: Books, body: s.ApplyCreditIn) -> None:
    """Settles `amount` of a credit against a posted invoice (customer side) or bill (vendor side)."""
    m = Meter(ACC_CREDITS.METER_APPLY)
    try:
        customer_side = body.source in _CUSTOMER_SOURCES
        await modules.assert_feature(
            books.caller, MODULES.ACCOUNTS_SALES if customer_side else MODULES.ACCOUNTS_PURCHASES
        )
        if body.amount <= 0:
            raise BadRequestError(ACC_CREDITS.MSG_AMOUNT)
        source_model = _SOURCE_MODEL[body.source]
        async with db.transaction() as tx:
            await _lock(tx, books, source_model, body.source_id)
            document_model = AccSalesInvoice if customer_side else AccPurchaseBill
            await _lock(tx, books, document_model, body.document_id)
            document = await query.fetch_one(
                document_model, [query.eq(COL.COMPANY_ID, books.company_id), query.eq(COL.ID, body.document_id)], tx=tx
            )
            if document is None:
                raise NotFoundError(
                    ACC_CREDITS.MSG_INVOICE_NOT_FOUND if customer_side else ACC_CREDITS.MSG_BILL_NOT_FOUND
                )
            if document.status != ACCOUNTS.POSTED:
                raise BadRequestError(ACC_CREDITS.MSG_CHOOSE_INVOICE if customer_side else ACC_CREDITS.MSG_CHOOSE_BILL)
            kind = ACC_SETUP.KIND_CUSTOMER if customer_side else ACC_SETUP.KIND_VENDOR
            party_id = document.customer_id if customer_side else document.vendor_id
            credit = next(
                (
                    c
                    for c in await _available(books, kind, party_id)
                    if c.id == body.source_id and c.source == body.source
                ),
                None,
            )
            if credit is None:
                raise BadRequestError(
                    ACC_CREDITS.MSG_NOT_AVAILABLE_CUSTOMER if customer_side else ACC_CREDITS.MSG_NOT_AVAILABLE_VENDOR
                )
            if body.amount > credit.available:
                raise ConflictError(
                    ACC_CREDITS.MSG_UNUSED.format(available=credit.available, number=credit.number),
                    code=ACC_CREDITS.CODE_OVER_APPLIED,
                )
            outstanding: Decimal = document.total - document.paid
            if body.amount > outstanding:
                raise ConflictError(
                    ACC_CREDITS.MSG_OUTSTANDING.format(number=document.number, balance=outstanding),
                    code=ACC_CREDITS.CODE_OVER_APPLIED,
                )
            await engine.allocate(
                tx,
                books,
                payment_type=_PAYMENT_TYPE[body.source],
                payment_id=body.source_id,
                document_type=ACCOUNTS.DOC_INVOICE if customer_side else ACCOUNTS.DOC_BILL,
                document_id=document.id,
                amount=body.amount,
            )
            target = (ACC_CREDITS.TARGET_INVOICE if customer_side else ACC_CREDITS.TARGET_BILL).format(
                number=document.number
            )
            await activity.record(
                books.caller,
                action=ACTION.UPDATED,
                module=MODULE_NAME.ACCOUNTS,
                target=target,
                details=ACC_CREDITS.DETAILS.format(amount=body.amount, credit=credit.number),
                company_id=books.company_id,
                tx=tx,
            )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
