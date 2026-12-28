"""Customer receipts (ACCOUNTS_API 6.8). Posted when saved: Dr Cash or Bank / Cr Receivables (customer). Allocations
mark invoices paid or partially paid through `engine.allocate`; the rest stays on account (decision D11)."""

import datetime as dt
from decimal import Decimal

from src.app.api.accounts import engine
from src.app.api.accounts.access import Books
from src.app.api.accounts.fx import documents as fxdocs
from src.app.api.accounts.sales import common
from src.app.api.accounts.sales import schemas as s
from src.core.artifacts.constants.default import ACC_SALES, ACCOUNTS, ACTION, COL, IDS, TEXT
from src.core.exceptions import BadRequestError, ConflictError, NotFoundError
from src.core.lib import db, query
from src.core.lib.money import ZERO
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models.accounts import AccAccount, AccAllocation, AccReceipt, AccSalesInvoice


async def _fetch(books: Books, receipt_id: str, tx: query.Runner = None) -> AccReceipt:
    row = await query.fetch_one(AccReceipt, common.company(books, query.eq(COL.ID, receipt_id)), tx=tx)
    if row is None:
        raise common.not_found(ACC_SALES.LABEL_RECEIPT)
    return row


async def _outs(books: Books, rows: list[AccReceipt], tx: query.Runner = None) -> list[s.ReceiptOut]:
    m = Meter(ACC_SALES.METER_RC_OUT)
    try:
        ids = [r.id for r in rows]
        matched: dict[str, list[s.AllocationOut]] = {i: [] for i in ids}
        if ids:
            allocations = await query.fetch_all(
                AccAllocation,
                common.company(
                    books, query.eq(COL.PAYMENT_TYPE, ACCOUNTS.ALLOC_RECEIPT), query.in_(COL.PAYMENT_ID, ids)
                ),
                order_by=[(COL.CREATION_DATE, False)],
                tx=tx,
            )
            invoice_ids = sorted({a.document_id for a in allocations})
            numbers: dict[str, str | None] = {}
            if invoice_ids:
                found = await query.fetch_all(
                    AccSalesInvoice, common.company(books, query.in_(COL.ID, invoice_ids)), tx=tx
                )
                numbers = {i.id: i.number for i in found}
            for a in allocations:
                matched[a.payment_id].append(
                    s.AllocationOut(
                        document_id=a.document_id,
                        document_number=numbers.get(a.document_id) or TEXT.EMPTY,
                        amount=a.amount,
                        fx_amount=a.fx_amount,
                        narration=a.narration,
                    )
                )
        return [s.ReceiptOut.of(r, matched[r.id]) for r in rows]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def list_receipts(
    books: Books, customer_id: str | None, date_from: dt.date | None, date_to: dt.date | None
) -> list[s.ReceiptOut]:
    m = Meter(ACC_SALES.METER_RC_LIST)
    try:
        rows = await query.fetch_all(
            AccReceipt,
            common.company(
                books, query.eq_if(COL.CUSTOMER_ID, customer_id), query.gte_if(COL.DOC_DATE, date_from),
                query.lte_if(COL.DOC_DATE, date_to),
            ),
        )  # fmt: skip
        rows.sort(key=lambda r: (r.doc_date, r.number), reverse=True)
        return await _outs(books, rows)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def get_receipt(books: Books, receipt_id: str, tx: query.Runner = None) -> s.ReceiptOut:
    m = Meter(ACC_SALES.METER_RC_GET)
    try:
        return (await _outs(books, [await _fetch(books, receipt_id, tx)], tx))[0]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _resolve_allocations(
    tx: query.Runner,
    books: Books,
    customer_id: str,
    amount: Decimal,
    wanted: list[s.ReceiptAllocationIn],
    doc: fxdocs.DocFx = fxdocs.KWD,
) -> list[tuple[AccSalesInvoice, Decimal]]:
    """The invoices a receipt is matched to, locked and checked: the customer's, posted, and not over-paid. Amounts
    are in the receipt's currency; a foreign receipt pays invoices in its currency, checked against their foreign
    balance."""
    m = Meter(ACC_SALES.METER_RC_RESOLVE)
    try:
        merged: dict[str, Decimal] = {}
        for a in wanted:
            if a.amount > 0:
                merged[a.document_id] = merged.get(a.document_id, ZERO) + a.amount
        allocated = sum(merged.values(), ZERO)
        if allocated > amount:
            raise BadRequestError(ACC_SALES.MSG_RC_OVER_AMOUNT.format(allocated=allocated))
        resolved: list[tuple[AccSalesInvoice, Decimal]] = []
        for document_id in sorted(merged):
            await common.lock_row(tx, books, ACC_SALES.SQL_LOCK_INVOICE, document_id, ACC_SALES.LABEL_INVOICE)
            inv = await query.fetch_one(AccSalesInvoice, common.company(books, query.eq(COL.ID, document_id)), tx=tx)
            if inv is None:
                raise common.not_found(ACC_SALES.LABEL_INVOICE)
            label = inv.number or ACC_SALES.DRAFT_INVOICE_NUMBER
            if inv.customer_id != customer_id:
                raise BadRequestError(ACC_SALES.MSG_RC_OTHER_CUSTOMER.format(number=label))
            if inv.status != ACCOUNTS.POSTED:
                raise BadRequestError(ACC_SALES.MSG_RC_NOT_POSTED.format(number=label))
            fxdocs.check_same_currency(doc, inv, label)
            balance = fxdocs.open_fx(inv) if doc.foreign else inv.total - inv.paid
            if merged[document_id] > balance:
                raise BadRequestError(ACC_SALES.MSG_RC_OUTSTANDING.format(number=label, balance=balance))
            resolved.append((inv, merged[document_id]))
        return resolved
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _gain_lines(tx: query.Runner, books: Books, gain: Decimal) -> list[engine.EntryLine]:
    """Realised exchange gain (credit) or loss (debit) of a foreign receipt. Thin: runs inside the caller's try."""
    if not gain:
        return []
    account = await engine.fx_account(tx, books, ACCOUNTS.SYS_FX_REALISED)
    return [engine.EntryLine(account, credit=gain) if gain > 0 else engine.EntryLine(account, debit=-gain)]


async def create_receipt(books: Books, body: s.ReceiptIn) -> s.ReceiptOut:
    m = Meter(ACC_SALES.METER_RC_CREATE)
    try:
        async with db.transaction() as tx:
            customer = await common.get_customer(books, body.customer_id, tx)
            await engine.assert_open_period(tx, books, body.date)
            if not body.amount > 0:
                raise BadRequestError(ACC_SALES.MSG_RC_AMOUNT)
            account = await query.fetch_one(AccAccount, common.company(books, query.eq(COL.ID, body.account_id)), tx=tx)
            if account is None:
                raise NotFoundError(ACCOUNTS.MSG_ACCOUNT_NOT_FOUND)
            if body.method == ACCOUNTS.METHOD_CASH and not account.is_cash:
                raise BadRequestError(ACC_SALES.MSG_RC_CASH)
            if body.method == ACCOUNTS.METHOD_BANK and not account.is_bank:
                raise BadRequestError(ACC_SALES.MSG_RC_BANK)
            doc = await fxdocs.resolve(
                books, body.currency_code, body.exchange_rate, body.date, tx, default=customer.currency_code
            )
            resolved = await _resolve_allocations(tx, books, customer.id, body.amount, body.allocations, doc)
            # Foreign receipt: invoices are cleared at the rates they were booked at, the bank at today's rate.
            shares = [fxdocs.kwd_share(inv, fx) if doc.foreign else fx for inv, fx in resolved]
            money = fxdocs.split(doc, body.amount, shares, sum((fx for _, fx in resolved), ZERO))
            gain = money.bank - money.party

            doc_type = ACCOUNTS.CASH_RECEIPT if body.method == ACCOUNTS.METHOD_CASH else ACCOUNTS.BANK_RECEIPT
            number = await engine.next_number(tx, books, doc_type)
            receipt_id = new_id(IDS.ACC_RECEIPT_PREFIX)
            await query.insert(
                AccReceipt,
                {
                    COL.ID: receipt_id, COL.COMPANY_ID: books.company_id, COL.NUMBER: number,
                    COL.CUSTOMER_ID: customer.id, COL.DOC_DATE: body.date, COL.METHOD: body.method,
                    COL.ACCOUNT_ID: account.id, COL.AMOUNT: money.party, COL.REFERENCE: body.reference,
                    COL.NOTES: body.notes, COL.STATUS: ACCOUNTS.POSTED,
                },
                actor=books.actor,
                tx=tx,
            )  # fmt: skip
            accounts = await engine.system_accounts(books, tx=tx)
            narration = (
                ACC_SALES.NARRATION_RECEIPT_REF.format(name=customer.name, reference=body.reference)
                if body.reference
                else ACC_SALES.NARRATION_RECEIPT.format(name=customer.name)
            )
            await engine.post(
                tx, books, date=body.date, doc_type=doc_type, source_id=receipt_id, number=number,
                narration=narration,
                lines=[
                    engine.EntryLine(account.id, debit=money.bank),
                    engine.EntryLine(
                        accounts[ACCOUNTS.SYS_RECEIVABLES].id, credit=money.party, customer_id=customer.id
                    ),
                    *await _gain_lines(tx, books, gain),
                ],
            )  # fmt: skip
            await fxdocs.store(tx, books, AccReceipt, receipt_id, doc, fx_total=body.amount)
            if gain:
                await query.update(
                    AccReceipt, {COL.FX_GAIN: gain}, [query.eq(COL.ID, receipt_id)], actor=books.actor, tx=tx
                )
            narrations = engine.allocation_narrations(body.allocations)
            for (inv, fx_amount), share in zip(resolved, shares, strict=True):
                await engine.allocate(
                    tx, books, payment_type=ACCOUNTS.ALLOC_RECEIPT, payment_id=receipt_id,
                    document_type=ACCOUNTS.DOC_INVOICE, document_id=inv.id, amount=share,
                    narration=narrations.get(inv.id), fx_amount=fx_amount if doc.foreign else None, date=body.date,
                )  # fmt: skip
            await common.log(
                books, ACTION.CREATED, ACC_SALES.TARGET_RECEIPT.format(number=number), tx,
                ACC_SALES.DETAIL_PARTY_TOTAL.format(party=customer.name, total=money.bank),
            )  # fmt: skip
            return await get_receipt(books, receipt_id, tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def cancel_receipt(books: Books, receipt_id: str, reason: str) -> s.ReceiptOut:
    m = Meter(ACC_SALES.METER_RC_CANCEL)
    try:
        async with db.transaction() as tx:
            await common.lock_row(tx, books, ACC_SALES.SQL_LOCK_RECEIPT, receipt_id, ACC_SALES.LABEL_RECEIPT)
            row = await _fetch(books, receipt_id, tx)
            if row.status != ACCOUNTS.POSTED:
                raise ConflictError(ACC_SALES.MSG_RC_CANCEL)
            clean = reason.strip()
            if len(clean) < ACCOUNTS.CANCEL_REASON_MIN:
                raise BadRequestError(ACC_SALES.MSG_REASON)
            if await _reconciled(tx, books, row):
                raise ConflictError(ACC_SALES.MSG_RECONCILED, code=ACCOUNTS.CODE_RECONCILED)
            await engine.reverse_entries(tx, books, row.id, row.number)
            await engine.release_allocations(tx, books, payment_type=ACCOUNTS.ALLOC_RECEIPT, payment_id=row.id)
            await query.update(
                AccReceipt,
                {COL.STATUS: ACCOUNTS.CANCELLED, COL.CANCELLED_AT: dt.datetime.now(dt.UTC), COL.CANCEL_REASON: clean},
                [query.eq(COL.ID, row.id)],
                actor=books.actor,
                tx=tx,
            )
            await common.log(books, ACTION.CANCELLED, ACC_SALES.TARGET_RECEIPT.format(number=row.number), tx, clean)
            return await get_receipt(books, receipt_id, tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _reconciled(tx: query.Runner, books: Books, row: AccReceipt) -> bool:
    """True when the receipt's bank line is ticked off on a bank reconciliation."""
    m = Meter(ACC_SALES.METER_RC_RECONCILED)
    try:
        found = await tx.fetch_value(
            ACC_SALES.SQL_RECONCILED,
            dict(company_id=books.company_id, source_id=row.id, account_id=row.account_id),
            name=ACC_SALES.METER_RC_RECONCILED,
        )
        return found is not None
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
