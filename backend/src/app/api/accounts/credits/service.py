"""Applying unused credit to open documents after the fact (ACCOUNTS_API 8.5). No ledger posting: the money is
already on the party's account; this only records which invoice or bill it settles.
Mirrors the frontend mock's `credits.service.ts`.

    Customers: a receipt held on account, or a credit note's unused credit -> an open invoice.
    Vendors:   a payment held as an advance, or a purchase return's unused credit -> an open bill.
"""

from decimal import Decimal
from types import SimpleNamespace
from typing import Any

from src.app.api.accounts import engine
from src.app.api.accounts.access import Books
from src.app.api.accounts.credits import schemas as s
from src.app.api.accounts.fx import documents as fxdocs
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
from src.core.lib.money import ZERO, round3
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
    return [_credit(source, r, r.amount - sum((a.amount for a in used if a.payment_id == r.id), ZERO)) for r in rows]


def _credit(source: str, row: Any, available: Decimal) -> s.AvailableCredit:
    """An unused credit with its currency. Its foreign amount is the KWD left at the rate it was booked. Pure."""
    doc = fxdocs.of(row)
    return s.AvailableCredit(
        source=source, id=row.id, number=row.number, date=row.doc_date, available=available,
        currency_code=doc.code, exchange_rate=doc.rate,
        fx_available=round3(available / doc.rate) if doc.foreign else None,
    )  # fmt: skip


def _fits(credit: s.AvailableCredit, document: Any) -> bool:
    """A credit settles documents in its own currency only. Pure, no I/O."""
    return credit.currency_code == fxdocs.of(document).code


def _amounts(credit: s.AvailableCredit, document: Any, wanted: Decimal) -> tuple[Decimal, Decimal | None]:
    """(KWD, foreign) to allocate when `wanted` (in the document's currency) of `credit` settles `document`. A foreign
    document is cleared at the rate it was booked; the credit gives up no more KWD than it has. Pure, no I/O."""
    if not fxdocs.of(document).foreign:
        return min(wanted, credit.available, document.total - document.paid), None
    fx_amount = min(wanted, credit.fx_available or ZERO, fxdocs.open_fx(document))
    return min(fxdocs.kwd_share(document, fx_amount), credit.available), fx_amount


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
    return [_credit(source, r, r.total - r.allocated) for r in rows]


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
    tx: query.Runner,
    books: Books,
    kind: str,
    party_id: str,
    document_id: str,
    outstanding: Decimal,
    document: Any = None,
) -> str | None:
    """Settles a just-posted invoice (customer) or bill (vendor) from the party's unused credit, oldest first, inside
    the posting's transaction, so the document's status matches the party balance the ledger already nets.
    `document` (the posted row) lets a foreign-currency document take credit in its own currency only; without it
    the document is treated as KWD. Returns what was applied, for the posting's activity-log line, or None."""
    m = Meter(ACC_CREDITS.METER_AUTO_APPLY)
    try:
        customer_side = kind == ACC_SETUP.KIND_CUSTOMER
        doc = fxdocs.of(document) if document is not None else fxdocs.KWD
        candidates = [c for c in await _available(books, kind, party_id) if c.currency_code == doc.code]
        for credit in candidates:
            await _lock(tx, books, _SOURCE_MODEL[credit.source], credit.id)
        # Re-read once the sources are locked: another apply may have used some of them in between.
        fresh = (
            [c for c in await _available(books, kind, party_id) if c.currency_code == doc.code] if candidates else []
        )
        # What is still open, kept here as credits are applied (no re-read of the document).
        state = SimpleNamespace(
            total=document.total if document is not None else outstanding,
            paid=document.paid if document is not None else ZERO,
            fx_total=getattr(document, COL.FX_TOTAL, None), fx_paid=getattr(document, COL.FX_PAID, ZERO),
            exchange_rate=doc.rate, currency_code=doc.code,
        )  # fmt: skip
        if document is not None:
            state.paid = state.total - outstanding
        applied: list[str] = []
        for credit in fresh:
            if outstanding <= 0:
                break
            wanted = fxdocs.open_fx(state) if doc.foreign else outstanding
            amount, fx_amount = _amounts(credit, state, wanted)
            if amount <= 0:
                continue
            await engine.allocate(
                tx, books, payment_type=_PAYMENT_TYPE[credit.source], payment_id=credit.id,
                document_type=ACCOUNTS.DOC_INVOICE if customer_side else ACCOUNTS.DOC_BILL, document_id=document_id,
                amount=amount, fx_amount=fx_amount,
            )  # fmt: skip
            outstanding -= amount
            state.paid += amount
            state.fx_paid += fx_amount or ZERO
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
            if credit is None or not _fits(credit, document):
                raise BadRequestError(
                    ACC_CREDITS.MSG_NOT_AVAILABLE_CUSTOMER if customer_side else ACC_CREDITS.MSG_NOT_AVAILABLE_VENDOR
                )
            # A foreign document takes `amount` in its own currency.
            foreign = fxdocs.of(document).foreign
            available = credit.fx_available or ZERO if foreign else credit.available
            if body.amount > available:
                raise ConflictError(
                    ACC_CREDITS.MSG_UNUSED.format(available=available, number=credit.number),
                    code=ACC_CREDITS.CODE_OVER_APPLIED,
                )
            outstanding: Decimal = fxdocs.open_fx(document) if foreign else document.total - document.paid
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
                amount=_amounts(credit, document, body.amount)[0],
                fx_amount=_amounts(credit, document, body.amount)[1],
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
