"""Legacy migration (ACCOUNTS_API 12): masters and balances brought over at cut-over, plus history (paid invoices and
old quotations) that carries no balance. Every row is checked first; the import re-checks and applies all rows in ONE
transaction."""

import datetime as dt
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from src.app.api.accounts import engine
from src.app.api.accounts.access import Books
from src.app.api.accounts.migration import schemas as s
from src.app.api.accounts.sales import common as sales_common
from src.app.api.accounts.setup import service as setup_service
from src.app.api.common import activity
from src.core.artifacts.constants.default import (
    ACC_MIGRATION,
    ACC_SALES,
    ACC_SETUP,
    ACCOUNTS,
    ACTION,
    COL,
    IDS,
    MODULE_NAME,
    STATE,
)
from src.core.exceptions import BadRequestError
from src.core.lib import db, query
from src.core.lib.money import ZERO, line_amount, round3
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models.accounts import (
    AccAccount,
    AccCustomer,
    AccItem,
    AccNumberSeries,
    AccPurchaseBill,
    AccPurchaseBillLine,
    AccQuotation,
    AccQuotationLine,
    AccSalesInvoice,
    AccSalesInvoiceLine,
    AccVendor,
)

Row = s.ImportRowIn


# ── Pure helpers (no I/O, exempt from the per-function Meter) ────────────────


def _text(value: Any) -> str:
    """A cell as trimmed text. Pure."""
    return ACC_MIGRATION.BLANK if value is None else str(value).strip()


def _key(value: Any) -> str:
    """Case-insensitive comparison key. Pure."""
    return _text(value).lower()


def _decimal(value: Any) -> Decimal | None:
    """A cell as a finite decimal (blank is zero); None when it is not a number. Pure."""
    raw = _text(value).replace(ACC_MIGRATION.COMMA, ACC_MIGRATION.BLANK)
    if not raw:
        return ZERO
    try:
        number = Decimal(raw)
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def _whole(value: Any) -> int | None:
    """A cell as a whole number (blank is zero); None when it is not one. Pure."""
    number = _decimal(value)
    return int(number) if number is not None and number == number.to_integral_value() else None


def _date(value: Any) -> dt.date | None:
    """A cell as a YYYY-MM-DD date, or None. Pure."""
    raw = _text(value)
    # R07: technical - date format check (YYYY-MM-DD) before parsing
    if not re.fullmatch(ACC_MIGRATION.DATE_PATTERN, raw):
        return None
    try:
        return dt.date.fromisoformat(raw)
    except ValueError:
        return None


def _money(value: Decimal) -> str:
    """`12.500 KWD`. Pure."""
    return ACC_MIGRATION.MONEY.format(amount=round3(value))


def _duplicates(rows: list[Row], key: Any) -> set[int]:
    """Indexes of rows whose key appears more than once in the file. Pure."""
    seen: dict[str, int] = {}
    out: set[int] = set()
    for index, row in enumerate(rows):
        k = _key(key(row))
        if not k:
            continue
        if k in seen:
            out |= {index, seen[k]}
        else:
            seen[k] = index
    return out


@dataclass
class Context:
    """What the checks compare the file against: the books as they stand."""

    customers: list[AccCustomer]
    vendors: list[AccVendor]
    items: dict[str, AccItem]
    accounts: list[AccAccount]
    invoice_numbers: set[str]
    invoices: dict[str, AccSalesInvoice]
    quotation_numbers: set[str]
    #: The app's own number series by document type: an imported number inside one would clash later.
    series: dict[str, AccNumberSeries]
    bill_refs: set[tuple[str, str]]
    today: dt.date


def _check_parties(ctx: Context, kind: str, rows: list[Row]) -> list[s.RowCheckOut]:
    existing = {_key(p.code) for p in (ctx.customers if kind == ACC_MIGRATION.CUSTOMERS else ctx.vendors)}
    dup = _duplicates(rows, lambda r: r.code)
    out: list[s.RowCheckOut] = []
    for index, r in enumerate(rows):
        errors: list[str] = []
        if not _text(r.code):
            errors.append(ACC_MIGRATION.ERR_CODE_REQUIRED)
        elif _key(r.code) in existing:
            errors.append(ACC_MIGRATION.ERR_CODE_EXISTS.format(code=_text(r.code)))
        if index in dup:
            errors.append(ACC_MIGRATION.ERR_CODE_TWICE)
        if len(_text(r.name)) < ACC_MIGRATION.NAME_MIN:
            errors.append(ACC_MIGRATION.ERR_NAME)
        terms = _whole(r.payment_terms_days)
        if terms is None or not 0 <= terms <= ACC_SETUP.TERMS_MAX:
            errors.append(ACC_MIGRATION.ERR_TERMS)
        # R07: technical - e-mail format check, no business decision
        if _text(r.email) and not re.fullmatch(ACC_MIGRATION.EMAIL_PATTERN, _text(r.email)):
            errors.append(ACC_MIGRATION.ERR_EMAIL)
        if len(_text(r.address)) > ACC_SETUP.ADDRESS_MAX:
            errors.append(ACC_MIGRATION.ERR_ADDRESS.format(max=ACC_SETUP.ADDRESS_MAX))
        if len(_text(r.registration_no)) > ACC_SETUP.REF_MAX:
            errors.append(ACC_MIGRATION.ERR_REGISTRATION.format(max=ACC_SETUP.REF_MAX))
        opening = _decimal(r.opening_balance)
        note = None
        if opening is None:
            errors.append(ACC_MIGRATION.ERR_OPENING)
        elif opening:
            note = ACC_MIGRATION.NOTE_OPENING.format(amount=_money(opening))
        out.append(s.RowCheckOut(index=index, errors=errors, note=note))
    return out


def _check_items(ctx: Context, rows: list[Row]) -> list[s.RowCheckOut]:
    dup = _duplicates(rows, lambda r: r.code)
    out: list[s.RowCheckOut] = []
    for index, r in enumerate(rows):
        errors: list[str] = []
        if not _text(r.code):
            errors.append(ACC_MIGRATION.ERR_CODE_REQUIRED)
        elif _key(r.code) in ctx.items:
            errors.append(ACC_MIGRATION.ERR_ITEM_EXISTS.format(code=_text(r.code)))
        if index in dup:
            errors.append(ACC_MIGRATION.ERR_CODE_TWICE)
        if not _text(r.name_en):
            errors.append(ACC_MIGRATION.ERR_NAME_EN)
        arabic = any(ACC_SETUP.ARABIC_FROM <= ch <= ACC_SETUP.ARABIC_TO for ch in _text(r.name_ar))
        if not arabic:
            errors.append(ACC_MIGRATION.ERR_NAME_AR)
        item_kind = _text(r.kind)
        if item_kind not in (ACCOUNTS.KIND_STOCK, ACCOUNTS.KIND_SERVICE):
            errors.append(ACC_MIGRATION.ERR_KIND)
        purchase, selling = _decimal(r.purchase_price), _decimal(r.selling_price)
        if purchase is None or selling is None or purchase < 0 or selling < 0:
            errors.append(ACC_MIGRATION.ERR_PRICES)
        qty, rate = _decimal(r.opening_qty), _decimal(r.opening_rate)
        if qty is None or qty < 0:
            errors.append(ACC_MIGRATION.ERR_QTY)
        elif item_kind == ACCOUNTS.KIND_SERVICE and qty > 0:
            errors.append(ACC_MIGRATION.ERR_SERVICE_STOCK)
        note = None
        if qty and qty > 0 and rate is not None:
            note = ACC_MIGRATION.NOTE_STOCK_VALUE.format(value=_money(line_amount(qty, rate)))
        out.append(s.RowCheckOut(index=index, errors=errors, note=note))
    return out


def _groups(rows: list[Row], invoices: bool) -> list[list[int]]:
    """Row indexes per document: rows sharing a number (invoices and quotations; a bill: the vendor and its invoice
    number), in file order; a blank number stands alone. Pure."""
    by_number: dict[str, list[int]] = {}
    out: list[list[int]] = []
    for index, r in enumerate(rows):
        number = _key(r.number)
        key = number if invoices else ACC_MIGRATION.PAIR.format(a=_key(r.party_code), b=number)
        if number and key in by_number:
            by_number[key].append(index)
            continue
        group = [index]
        out.append(group)
        if number:
            by_number[key] = group
    return out


def _number_problems(rows: list[Row], group: list[int]) -> dict[int, str]:
    """Rows of a document that sit apart from its earlier rows: the same number reused further down the file for
    another document. Pure."""
    out: dict[int, str] = {}
    for before, index in zip(group, group[1:], strict=False):
        if index != before + 1:
            out[index] = ACC_MIGRATION.ERR_NUMBER_APART.format(
                number=_text(rows[index].number), row=group[0] + ACC_MIGRATION.FIRST_DATA_ROW
            )
    return out


def _series_clash(ctx: Context, doc_type: str, number: str) -> str | None:
    """The problem when a number is one the app will still issue itself (its prefix, digits, at or past the next
    number); None otherwise. Pure."""
    series = ctx.series.get(doc_type)
    if series is None or not series.prefix:
        return None
    rest = number[len(series.prefix) :] if number.upper().startswith(series.prefix.upper()) else ACC_MIGRATION.BLANK
    if not rest.isdigit() or int(rest) < series.next_number:
        return None
    return ACC_MIGRATION.ERR_SERIES.format(number=number, prefix=series.prefix)


def _line_rate(items: dict[str, AccItem], r: Row, invoices: bool) -> Decimal | None:
    """A line's rate: the cell, or when blank the item's selling (invoice) or purchase (bill) price; None when not a
    number. Pure."""
    if not _text(r.rate):
        item = items.get(_key(r.item_code))
        if item is None:
            return ZERO
        return item.selling_price if invoices else item.purchase_price
    return _decimal(r.rate)


def _doc_amounts(
    items: dict[str, AccItem], rows: list[Row], group: list[int], invoices: bool
) -> tuple[Decimal, Decimal]:
    """(total, amount due) of one document. With item lines the total is theirs and a blank amount means nothing was
    paid yet; without, both are the amount cell. Pure."""
    head = rows[group[0]]
    amount = round3(_decimal(head.amount) or ZERO)
    lines = [rows[i] for i in group if _text(rows[i].item_code)]
    if not lines:
        return amount, amount
    total = sum((line_amount(_decimal(r.qty) or ZERO, _line_rate(items, r, invoices) or ZERO) for r in lines), ZERO)
    return total, amount if _text(head.amount) else total


def _line_data(item: AccItem, r: Row, invoices: bool) -> sales_common.LineData:
    """An imported line with the item snapshot, like a line saved from the document form. Pure."""
    qty = round3(_decimal(r.qty) or ZERO)
    rate = round3(_line_rate({_key(item.code): item}, r, invoices) or ZERO)
    return sales_common.LineData(
        item_id=item.id, item_code=item.code, name_en=item.name_en, name_ar=item.name_ar, uom=item.uom,
        kind=item.kind, qty=qty, rate=rate, amount=line_amount(qty, rate), est_unit_cost=ZERO,
    )  # fmt: skip


def _check_documents(ctx: Context, kind: str, rows: list[Row]) -> list[s.RowCheckOut]:
    """Open invoices or bills, or paid (closed) invoices: the first row of each document carries the header, every row
    may carry one item line."""
    invoices = kind != ACC_MIGRATION.OPEN_BILLS
    closed = kind == ACC_MIGRATION.CLOSED_INVOICES
    parties = ctx.customers if invoices else ctx.vendors
    label = ACC_MIGRATION.LABEL_CUSTOMER if invoices else ACC_MIGRATION.LABEL_VENDOR
    header = ACC_MIGRATION.HEADER_FIELDS_INVOICE if invoices else ACC_MIGRATION.HEADER_FIELDS_BILL
    out = [s.RowCheckOut(index=index, errors=[]) for index in range(len(rows))]
    replaced: set[str] = set()
    for group in _groups(rows, invoices):
        first = group[0]
        head, errors = rows[first], out[first].errors
        party = next((p for p in parties if _key(p.code) == _key(head.party_code)), None)
        if party is None:
            errors.append(
                ACC_MIGRATION.ERR_PARTY.format(label=label, code=_text(head.party_code) or ACC_MIGRATION.BLANK_CODE)
            )
        if not _text(head.number):
            errors.append(ACC_MIGRATION.ERR_NUMBER_INVOICE if invoices else ACC_MIGRATION.ERR_NUMBER_BILL)
        elif invoices and _key(head.number) in ctx.invoice_numbers:
            errors.append(ACC_MIGRATION.ERR_INVOICE_EXISTS.format(number=_text(head.number)))
        elif invoices and (clash := _series_clash(ctx, ACCOUNTS.SALES_INVOICE, _text(head.number))):
            errors.append(clash)
        elif not invoices and party is not None and (party.id, _key(head.number)) in ctx.bill_refs:
            errors.append(ACC_MIGRATION.ERR_BILL_EXISTS.format(number=_text(head.number)))
        date, due_date = _date(head.date), _date(head.due_date)
        if date is None:
            errors.append(ACC_MIGRATION.ERR_DATE)
        elif date > ctx.today:
            errors.append(ACC_MIGRATION.ERR_DATE_FUTURE)
        if due_date is None:
            errors.append(ACC_MIGRATION.ERR_DUE)
        elif date is not None and due_date < date:
            errors.append(ACC_MIGRATION.ERR_DUE_BEFORE)

        has_lines = any(_text(rows[i].item_code) for i in group)
        apart = _number_problems(rows, group)
        for i in group:
            r = rows[i]
            if i in apart:
                out[i].errors.append(apart[i])
                continue
            for attr, column in header if i != first else ():
                value = _key(getattr(r, attr))
                if value and value != _key(getattr(head, attr)):
                    out[i].errors.append(
                        ACC_MIGRATION.ERR_DIFFERS.format(field=column, row=first + ACC_MIGRATION.FIRST_DATA_ROW)
                    )
            if not _text(r.item_code):
                if i != first and not has_lines:
                    out[i].errors.append(
                        ACC_MIGRATION.ERR_NUMBER_REPEATED.format(
                            number=_text(r.number), row=first + ACC_MIGRATION.FIRST_DATA_ROW
                        )
                    )
                elif has_lines:
                    out[i].errors.append(ACC_MIGRATION.ERR_LINE_ITEM_MISSING)
                continue
            if _key(r.item_code) not in ctx.items:
                out[i].errors.append(ACC_MIGRATION.ERR_ITEM_NOT_FOUND.format(code=_text(r.item_code)))
            qty, rate = _decimal(r.qty), _line_rate(ctx.items, r, invoices)
            if qty is None or qty <= 0:
                out[i].errors.append(ACC_MIGRATION.ERR_LINE_QTY)
            if rate is None or rate < 0:
                out[i].errors.append(ACC_MIGRATION.ERR_LINE_RATE)

        notes: list[str] = []
        amount = _decimal(head.amount)
        total, due = _doc_amounts(ctx.items, rows, group, invoices)
        if amount is None or (_text(head.amount) and amount <= 0) or due <= 0:
            errors.append(ACC_MIGRATION.ERR_AMOUNT)
        elif closed:
            # Paid in full: with item lines an amount, when given, must be their total.
            if has_lines and due != total:
                errors.append(ACC_MIGRATION.ERR_CLOSED_TOTAL.format(amount=_money(due), total=_money(total)))
            else:
                notes.append(ACC_MIGRATION.NOTE_CLOSED)
                if has_lines:
                    count = sum(1 for i in group if _text(rows[i].item_code))
                    notes.append(ACC_MIGRATION.NOTE_LINES.format(count=count, total=_money(total)))
        elif due > total:
            errors.append(ACC_MIGRATION.ERR_AMOUNT_OVER.format(due=_money(due), total=_money(total)))
        elif has_lines:
            count = sum(1 for i in group if _text(rows[i].item_code))
            notes.append(ACC_MIGRATION.NOTE_LINES.format(count=count, total=_money(total)))
            if due < total:
                notes.append(ACC_MIGRATION.NOTE_PAID_BEFORE.format(paid=_money(total - due)))
        if not closed and party is not None and party.opening_balance and party.id not in replaced:
            replaced.add(party.id)
            notes.append(ACC_MIGRATION.NOTE_REPLACES.format(code=party.code, amount=_money(party.opening_balance)))
        out[first].note = ACC_MIGRATION.NOTE_JOIN.join(notes) or None
    return out


def _check_quotations(ctx: Context, rows: list[Row]) -> list[s.RowCheckOut]:
    """Old quotations: rows sharing a number are one quotation, every row is one item line. A CONVERTED one names
    the invoice it became, which must be this customer's posted invoice and not yet linked to a quotation."""
    out = [s.RowCheckOut(index=index, errors=[]) for index in range(len(rows))]
    linked: dict[str, int] = {}
    for group in _groups(rows, True):
        first = group[0]
        head, errors = rows[first], out[first].errors
        party = next((p for p in ctx.customers if _key(p.code) == _key(head.party_code)), None)
        if party is None:
            errors.append(
                ACC_MIGRATION.ERR_PARTY.format(
                    label=ACC_MIGRATION.LABEL_CUSTOMER, code=_text(head.party_code) or ACC_MIGRATION.BLANK_CODE
                )
            )
        if not _text(head.number):
            errors.append(ACC_MIGRATION.ERR_QT_NUMBER)
        elif _key(head.number) in ctx.quotation_numbers:
            errors.append(ACC_MIGRATION.ERR_QT_EXISTS.format(number=_text(head.number)))
        elif clash := _series_clash(ctx, ACCOUNTS.QUOTATION, _text(head.number)):
            errors.append(clash)
        date, valid_until = _date(head.date), _date(head.due_date)
        if date is None:
            errors.append(ACC_MIGRATION.ERR_DATE)
        elif date > ctx.today:
            errors.append(ACC_MIGRATION.ERR_DATE_FUTURE)
        if valid_until is None:
            errors.append(ACC_MIGRATION.ERR_VALID)
        elif date is not None and valid_until < date:
            errors.append(ACC_MIGRATION.ERR_VALID_BEFORE)

        status = _text(head.status).upper()
        invoice_no = _text(head.invoice_number)
        note_link = None
        if status not in ACC_MIGRATION.QT_STATUSES:
            errors.append(ACC_MIGRATION.ERR_QT_STATUS)
        elif status != ACC_SALES.QT_CONVERTED:
            if invoice_no:
                errors.append(ACC_MIGRATION.ERR_QT_INVOICE_ONLY)
        elif not invoice_no:
            errors.append(ACC_MIGRATION.ERR_QT_INVOICE_NEEDED)
        else:
            invoice = ctx.invoices.get(_key(invoice_no))
            if invoice is None or party is None or invoice.customer_id != party.id:
                errors.append(ACC_MIGRATION.ERR_QT_INVOICE.format(number=invoice_no))
            elif invoice.quotation_id:
                errors.append(ACC_MIGRATION.ERR_QT_INVOICE_LINKED.format(number=invoice_no))
            elif _key(invoice_no) in linked:
                errors.append(ACC_MIGRATION.ERR_QT_INVOICE_TWICE.format(number=invoice_no))
                out[linked[_key(invoice_no)]].errors.append(
                    ACC_MIGRATION.ERR_QT_INVOICE_TWICE.format(number=invoice_no)
                )
            else:
                linked[_key(invoice_no)] = first
                note_link = ACC_MIGRATION.NOTE_QT_LINK.format(number=invoice.number)

        total = ZERO
        apart = _number_problems(rows, group)
        for i in group:
            r = rows[i]
            if i in apart:
                out[i].errors.append(apart[i])
                continue
            for attr, column in ACC_MIGRATION.HEADER_FIELDS_QUOTATION if i != first else ():
                value = _key(getattr(r, attr))
                if value and value != _key(getattr(head, attr)):
                    out[i].errors.append(
                        ACC_MIGRATION.ERR_DIFFERS.format(field=column, row=first + ACC_MIGRATION.FIRST_DATA_ROW)
                    )
            if not _text(r.item_code):
                out[i].errors.append(ACC_MIGRATION.ERR_QT_LINE)
                continue
            if _key(r.item_code) not in ctx.items:
                out[i].errors.append(ACC_MIGRATION.ERR_ITEM_NOT_FOUND.format(code=_text(r.item_code)))
            qty, rate = _decimal(r.qty), _line_rate(ctx.items, r, True)
            if qty is None or qty <= 0:
                out[i].errors.append(ACC_MIGRATION.ERR_LINE_QTY)
            if rate is None or rate < 0:
                out[i].errors.append(ACC_MIGRATION.ERR_LINE_RATE)
            if qty is not None and qty > 0 and rate is not None:
                total += line_amount(qty, rate)
        notes = [ACC_MIGRATION.NOTE_LINES.format(count=len(group), total=_money(total))]
        if note_link:
            notes.append(note_link)
        out[first].note = ACC_MIGRATION.NOTE_JOIN.join(notes)
    return out


def _quotation_total(items: dict[str, AccItem], rows: list[Row], group: list[int]) -> Decimal:
    """A quotation's total: its item lines. Pure."""
    return sum(
        (line_amount(_decimal(rows[i].qty) or ZERO, _line_rate(items, rows[i], True) or ZERO) for i in group), ZERO
    )


def _check_balances(ctx: Context, rows: list[Row]) -> list[s.RowCheckOut]:
    dup = _duplicates(rows, lambda r: r.code)
    out: list[s.RowCheckOut] = []
    for index, r in enumerate(rows):
        errors: list[str] = []
        account = next((a for a in ctx.accounts if _key(a.code) == _key(r.code)), None)
        if account is None:
            errors.append(ACC_MIGRATION.ERR_ACCOUNT.format(code=_text(r.code) or ACC_MIGRATION.BLANK_CODE))
        elif account.is_group:
            errors.append(ACC_MIGRATION.ERR_GROUP.format(code=account.code))
        elif account.system_key in ACC_MIGRATION.BLOCKED_KEYS:
            errors.append(ACC_MIGRATION.ERR_CONTROL.format(code=account.code, name=account.name))
        elif account.type in (ACCOUNTS.INCOME, ACCOUNTS.EXPENSE):
            errors.append(ACC_MIGRATION.ERR_PNL)
        if index in dup:
            errors.append(ACC_MIGRATION.ERR_ACCOUNT_TWICE)
        debit, credit = _decimal(r.debit), _decimal(r.credit)
        if debit is None or credit is None or debit < 0 or credit < 0:
            errors.append(ACC_MIGRATION.ERR_DEBIT_CREDIT)
        elif debit and credit:
            errors.append(ACC_MIGRATION.ERR_BOTH)
        elif not debit and not credit:
            errors.append(ACC_MIGRATION.ERR_NEITHER)
        out.append(s.RowCheckOut(index=index, errors=errors))
    return out


def _summary(ctx: Context, kind: str, rows: list[Row]) -> str:
    """The one-line summary shown under the check. Pure."""
    if kind in (ACC_MIGRATION.OPEN_INVOICES, ACC_MIGRATION.OPEN_BILLS, ACC_MIGRATION.CLOSED_INVOICES):
        invoices = kind != ACC_MIGRATION.OPEN_BILLS
        # Open documents sum what is still due; paid ones their totals.
        part = 0 if kind == ACC_MIGRATION.CLOSED_INVOICES else 1
        groups = _groups(rows, invoices)
        total = sum((_doc_amounts(ctx.items, rows, g, invoices)[part] for g in groups), ZERO)
        return ACC_MIGRATION.SUMMARY_DOCS.format(count=len(groups), total=_money(total))
    if kind == ACC_MIGRATION.QUOTATIONS:
        groups = _groups(rows, True)
        total = sum((_quotation_total(ctx.items, rows, g) for g in groups), ZERO)
        return ACC_MIGRATION.SUMMARY_DOCS.format(count=len(groups), total=_money(total))
    if kind == ACC_MIGRATION.ACCOUNT_BALANCES:
        debit = sum((_decimal(r.debit) or ZERO for r in rows), ZERO)
        credit = sum((_decimal(r.credit) or ZERO for r in rows), ZERO)
        text = ACC_MIGRATION.SUMMARY_BALANCES.format(debit=_money(debit), credit=_money(credit))
        if debit != credit:
            text += ACC_MIGRATION.SUMMARY_DIFFERENCE.format(diff=_money(abs(debit - credit)))
        return text
    if kind == ACC_MIGRATION.ITEMS:
        value = sum(
            (line_amount(_decimal(r.opening_qty) or ZERO, _decimal(r.opening_rate) or ZERO) for r in rows), ZERO
        )
        return ACC_MIGRATION.SUMMARY_ITEMS.format(count=len(rows), value=_money(value))
    return ACC_MIGRATION.SUMMARY_COUNT.format(count=len(rows), kind=kind)


def _run_checks(ctx: Context, kind: str, rows: list[Row]) -> s.ImportCheckOut:
    """All row checks of a kind, with the totals. Pure."""
    if kind in (ACC_MIGRATION.CUSTOMERS, ACC_MIGRATION.VENDORS):
        results = _check_parties(ctx, kind, rows)
    elif kind == ACC_MIGRATION.ITEMS:
        results = _check_items(ctx, rows)
    elif kind in (ACC_MIGRATION.OPEN_INVOICES, ACC_MIGRATION.OPEN_BILLS, ACC_MIGRATION.CLOSED_INVOICES):
        results = _check_documents(ctx, kind, rows)
    elif kind == ACC_MIGRATION.QUOTATIONS:
        results = _check_quotations(ctx, rows)
    else:
        results = _check_balances(ctx, rows)
    invalid = sum(1 for r in results if r.errors)
    return s.ImportCheckOut(
        rows=results, valid=len(results) - invalid, invalid=invalid, summary=_summary(ctx, kind, rows)
    )


# ── Reads ────────────────────────────────────────────────────────────────────


async def _context(books: Books, tx: query.Runner) -> Context:
    m = Meter(ACC_MIGRATION.METER_CONTEXT)
    try:
        company = query.eq(COL.COMPANY_ID, books.company_id)
        invoices = await query.fetch_all(AccSalesInvoice, [company, query.not_null(COL.NUMBER)], tx=tx)
        bills = await query.fetch_all(AccPurchaseBill, [company, query.not_null(COL.VENDOR_REF)], tx=tx)
        quotations = await query.fetch_all(AccQuotation, [company, query.not_null(COL.NUMBER)], tx=tx)
        series = await query.fetch_all(AccNumberSeries, [company], tx=tx)
        return Context(
            customers=await query.fetch_all(AccCustomer, [company], tx=tx),
            vendors=await query.fetch_all(AccVendor, [company], tx=tx),
            items={_key(i.code): i for i in await query.fetch_all(AccItem, [company], tx=tx)},
            accounts=await query.fetch_all(AccAccount, [company], tx=tx),
            invoice_numbers={_key(i.number) for i in invoices},
            invoices={_key(i.number): i for i in invoices if i.status == ACCOUNTS.POSTED},
            quotation_numbers={_key(q.number) for q in quotations},
            series={x.doc_type: x for x in series},
            bill_refs={(b.vendor_id, _key(b.vendor_ref)) for b in bills},
            today=dt.date.today(),
        )  # fmt: skip
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def check(books: Books, kind: str, rows: list[Row]) -> s.ImportCheckOut:
    """Row-by-row problems and a summary. Nothing is written."""
    m = Meter(ACC_MIGRATION.METER_CHECK)
    try:
        return _run_checks(await _context(books, None), kind, rows)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Writes ───────────────────────────────────────────────────────────────────


async def _clear_party_opening(
    tx: query.Runner, books: Books, party: AccCustomer | AccVendor, customer: bool, accounts: dict[str, AccAccount]
) -> None:
    """Takes back a party's single opening balance so the imported documents carry the balance instead."""
    m = Meter(ACC_MIGRATION.METER_CLEAR_OPENING)
    try:
        if not party.opening_balance:
            return
        amount = abs(party.opening_balance)
        owed = party.opening_balance > 0
        control = accounts[ACCOUNTS.SYS_RECEIVABLES if customer else ACCOUNTS.SYS_PAYABLES].id
        credit_party = owed if customer else not owed
        party_line = engine.EntryLine(
            account_id=control, debit=ZERO if credit_party else amount, credit=amount if credit_party else ZERO,
            customer_id=party.id if customer else None, vendor_id=None if customer else party.id,
        )  # fmt: skip
        other = engine.EntryLine(
            account_id=accounts[ACCOUNTS.SYS_OPENING_EQUITY].id, debit=party_line.credit, credit=party_line.debit
        )
        await engine.post(
            tx, books, date=await engine.cutover_date(books, tx=tx), doc_type=ACCOUNTS.OPENING,
            source_id=ACC_SETUP.SOURCE_OPENING.format(id=party.id),
            number=await engine.next_number(tx, books, ACCOUNTS.OPENING),
            narration=ACC_MIGRATION.NARRATION_REPLACED.format(name=party.name), lines=[party_line, other],
        )  # fmt: skip
        await query.update(
            AccCustomer if customer else AccVendor, {COL.OPENING_BALANCE: ZERO}, [query.eq(COL.ID, party.id)],
            actor=books.actor, tx=tx,
        )  # fmt: skip
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _apply_parties(tx: query.Runner, books: Books, kind: str, rows: list[Row]) -> None:
    m = Meter(ACC_MIGRATION.METER_APPLY_PARTIES)
    try:
        customers = kind == ACC_MIGRATION.CUSTOMERS
        for r in rows:
            await query.insert(
                AccCustomer if customers else AccVendor,
                {
                    COL.ID: new_id(IDS.ACC_CUSTOMER_PREFIX if customers else IDS.ACC_VENDOR_PREFIX),
                    COL.COMPANY_ID: books.company_id, COL.CODE: _text(r.code), COL.NAME: _text(r.name),
                    COL.CONTACT_PERSON: _text(r.contact_person) or None, COL.PHONE: _text(r.phone) or None,
                    COL.EMAIL: _text(r.email) or None, COL.PAYMENT_TERMS_DAYS: _whole(r.payment_terms_days) or 0,
                    COL.ADDRESS: _text(r.address) or None, COL.REGISTRATION_NO: _text(r.registration_no) or None,
                    COL.OPENING_BALANCE: round3(_decimal(r.opening_balance) or ZERO), COL.STATUS: STATE.ACTIVE,
                },
                actor=books.actor,
                tx=tx,
            )  # fmt: skip
            # The same posting against Opening Balance Equity as a balance typed in the customer / vendor form.
            party = await query.fetch_one(
                AccCustomer if customers else AccVendor,
                [query.eq(COL.COMPANY_ID, books.company_id), query.eq(COL.CODE, _text(r.code))], tx=tx,
            )  # fmt: skip
            if party is not None:
                await setup_service.sync_opening(
                    tx, books, ACC_SETUP.KIND_CUSTOMER if customers else ACC_SETUP.KIND_VENDOR, party, ZERO
                )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _apply_items(tx: query.Runner, books: Books, rows: list[Row], accounts: dict[str, AccAccount]) -> None:
    m = Meter(ACC_MIGRATION.METER_APPLY_ITEMS)
    try:
        date = await engine.cutover_date(books, tx=tx)
        for r in rows:
            stock = _text(r.kind) == ACCOUNTS.KIND_STOCK
            purchase = round3(_decimal(r.purchase_price) or ZERO)
            qty = round3(_decimal(r.opening_qty) or ZERO) if stock else ZERO
            rate = round3(_decimal(r.opening_rate) or ZERO) or purchase
            item_id = new_id(IDS.ACC_ITEM_PREFIX)
            await query.insert(
                AccItem,
                {
                    COL.ID: item_id, COL.COMPANY_ID: books.company_id, COL.CODE: _text(r.code),
                    COL.NAME_EN: _text(r.name_en), COL.NAME_AR: _text(r.name_ar), COL.KIND: _text(r.kind),
                    COL.UOM: _text(r.uom) or ACC_SETUP.DEFAULT_UOM, COL.PURCHASE_PRICE: purchase,
                    COL.SELLING_PRICE: round3(_decimal(r.selling_price) or ZERO), COL.OPENING_QTY: qty,
                    COL.OPENING_RATE: rate, COL.STATUS: STATE.ACTIVE,
                },
                actor=books.actor,
                tx=tx,
            )  # fmt: skip
            if qty > 0:
                number = await engine.next_number(tx, books, ACCOUNTS.OPENING)
                item = await engine.lock_item(tx, books, item_id)
                meta = engine.MovementMeta(
                    date=date, doc_type=ACCOUNTS.OPENING, source_id=ACC_SETUP.SOURCE_OPENING.format(id=item_id),
                    number=number, party_name=ACC_SETUP.PARTY_NAME_OPENING_STOCK,
                )  # fmt: skip
                await engine.stock_in(tx, books, item, qty, rate, meta)
                value = line_amount(qty, rate)
                await engine.post(
                    tx, books, date=date, doc_type=ACCOUNTS.OPENING, source_id=meta.source_id, number=number,
                    narration=ACC_SETUP.NARRATION_OPENING_STOCK.format(code=_text(r.code)),
                    lines=[
                        engine.EntryLine(account_id=accounts[ACCOUNTS.SYS_INVENTORY].id, debit=value),
                        engine.EntryLine(account_id=accounts[ACCOUNTS.SYS_OPENING_EQUITY].id, credit=value),
                    ],
                )  # fmt: skip
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _apply_documents(
    tx: query.Runner, books: Books, kind: str, rows: list[Row], accounts: dict[str, AccAccount]
) -> None:
    m = Meter(ACC_MIGRATION.METER_APPLY_DOCS)
    try:
        invoices = kind != ACC_MIGRATION.OPEN_BILLS
        closed = kind == ACC_MIGRATION.CLOSED_INVOICES
        company = query.eq(COL.COMPANY_ID, books.company_id)
        parties = await query.fetch_all(AccCustomer if invoices else AccVendor, [company], tx=tx)
        cleared: set[str] = set()
        now = dt.datetime.now(dt.UTC)
        equity = accounts[ACCOUNTS.SYS_OPENING_EQUITY].id
        control = accounts[ACCOUNTS.SYS_RECEIVABLES if invoices else ACCOUNTS.SYS_PAYABLES].id
        items = {_key(i.code): i for i in await query.fetch_all(AccItem, [company], tx=tx)}
        for group in _groups(rows, invoices):
            r = rows[group[0]]
            party = next(p for p in parties if _key(p.code) == _key(r.party_code))
            if not closed and party.id not in cleared:
                cleared.add(party.id)
                await _clear_party_opening(tx, books, party, invoices, accounts)
            # With item lines, what was paid in the old system is the total less the amount still due.
            total, amount = _doc_amounts(items, rows, group, invoices)
            # Lines only describe what was sold or bought: the goods moved in the old system, so no stock movement.
            lines_in = [
                _line_data(items[_key(x.item_code)], x, invoices)
                for x in (rows[i] for i in group)
                if _text(x.item_code)
            ]
            date, due = _date(r.date), _date(r.due_date)
            number = _text(r.number) if invoices else ACC_MIGRATION.BILL_NUMBER.format(number=_text(r.number))
            doc_id = new_id(IDS.ACC_INVOICE_PREFIX if invoices else IDS.ACC_BILL_PREFIX)
            common = {
                COL.ID: doc_id, COL.COMPANY_ID: books.company_id, COL.NUMBER: number, COL.DOC_DATE: date,
                COL.DUE_DATE: due, COL.REFERENCE: _text(r.reference) or None, COL.TOTAL: total,
                # A paid invoice was settled in the old system: fully paid, nothing to post.
                COL.PAID: total if closed else total - amount,
                COL.STATUS: ACCOUNTS.POSTED, COL.IS_OPENING: True, COL.POSTED_AT: now,
            }  # fmt: skip
            if invoices:
                note = ACC_MIGRATION.NOTE_CLOSED_INVOICE if closed else ACC_MIGRATION.NOTE_INVOICE
                await query.insert(
                    AccSalesInvoice, {**common, COL.CUSTOMER_ID: party.id, COL.NOTES: note}, actor=books.actor, tx=tx
                )
                await sales_common.save_lines(tx, books, AccSalesInvoiceLine, COL.SALES_INVOICE_ID, doc_id, lines_in)
                if closed:
                    continue
                lines = [
                    engine.EntryLine(account_id=control, debit=amount, customer_id=party.id),
                    engine.EntryLine(account_id=equity, credit=amount),
                ]
                narration = ACC_MIGRATION.NARRATION_INVOICE.format(number=number, name=party.name)
            else:
                await query.insert(
                    AccPurchaseBill,
                    {
                        **common,
                        COL.VENDOR_ID: party.id,
                        COL.VENDOR_REF: _text(r.number),
                        COL.NOTES: ACC_MIGRATION.NOTE_BILL,
                    },
                    actor=books.actor,
                    tx=tx,
                )
                await sales_common.save_lines(tx, books, AccPurchaseBillLine, COL.PURCHASE_BILL_ID, doc_id, lines_in)
                lines = [
                    engine.EntryLine(account_id=equity, debit=amount),
                    engine.EntryLine(account_id=control, credit=amount, vendor_id=party.id),
                ]
                narration = ACC_MIGRATION.NARRATION_BILL.format(number=_text(r.number), name=party.name)
            await engine.post(
                tx, books, date=date, doc_type=ACCOUNTS.OPENING, source_id=doc_id, number=number,
                narration=narration, lines=lines,
            )  # fmt: skip
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _apply_quotations(tx: query.Runner, books: Books, rows: list[Row], ctx: Context) -> None:
    """Old quotations in their final state, with their lines; a CONVERTED one is linked both ways to its invoice.
    Quotations post nothing."""
    m = Meter(ACC_MIGRATION.METER_APPLY_QUOTATIONS)
    try:
        for group in _groups(rows, True):
            r = rows[group[0]]
            party = next(p for p in ctx.customers if _key(p.code) == _key(r.party_code))
            status = _text(r.status).upper()
            invoice = ctx.invoices.get(_key(r.invoice_number)) if status == ACC_SALES.QT_CONVERTED else None
            quotation_id = new_id(IDS.ACC_QUOTATION_PREFIX)
            lines = [_line_data(ctx.items[_key(rows[i].item_code)], rows[i], True) for i in group]
            await query.insert(
                AccQuotation,
                {
                    COL.ID: quotation_id, COL.COMPANY_ID: books.company_id, COL.NUMBER: _text(r.number),
                    COL.CUSTOMER_ID: party.id, COL.DOC_DATE: _date(r.date), COL.VALID_UNTIL: _date(r.due_date),
                    COL.REFERENCE: _text(r.reference) or None, COL.NOTES: ACC_MIGRATION.NOTE_QUOTATION,
                    COL.DISCOUNT: ZERO, COL.TOTAL: sum((x.amount for x in lines), ZERO), COL.STATUS: status,
                    COL.INVOICE_ID: invoice.id if invoice else None,
                },
                actor=books.actor,
                tx=tx,
            )  # fmt: skip
            await sales_common.save_lines(tx, books, AccQuotationLine, COL.QUOTATION_ID, quotation_id, lines)
            if invoice is not None:
                await query.update(
                    AccSalesInvoice, {COL.QUOTATION_ID: quotation_id}, [query.eq(COL.ID, invoice.id)],
                    actor=books.actor, tx=tx,
                )  # fmt: skip
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _apply_balances(
    tx: query.Runner, books: Books, rows: list[Row], accounts: dict[str, AccAccount], every: list[AccAccount]
) -> None:
    m = Meter(ACC_MIGRATION.METER_APPLY_BALANCES)
    try:
        chart = {_key(a.code): a for a in every}
        lines = [
            engine.EntryLine(
                account_id=chart[_key(r.code)].id,
                debit=round3(_decimal(r.debit) or ZERO),
                credit=round3(_decimal(r.credit) or ZERO),
            )
            for r in rows
        ]
        diff = sum((x.debit for x in lines), ZERO) - sum((x.credit for x in lines), ZERO)
        if diff:
            lines.append(
                engine.EntryLine(
                    account_id=accounts[ACCOUNTS.SYS_OPENING_EQUITY].id, debit=max(-diff, ZERO), credit=max(diff, ZERO)
                )
            )
        await engine.post(
            tx, books, date=await engine.cutover_date(books, tx=tx), doc_type=ACCOUNTS.OPENING,
            source_id=ACC_MIGRATION.SOURCE_BALANCES.format(id=new_id(IDS.ACC_ENTRY_PREFIX)),
            number=await engine.next_number(tx, books, ACCOUNTS.OPENING), narration=ACC_MIGRATION.NARRATION_BALANCES,
            lines=lines,
        )  # fmt: skip
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def run_import(books: Books, kind: str, rows: list[Row]) -> s.ImportResultOut:
    """Re-checks the rows and applies them all in one transaction; any problem refuses the whole file."""
    m = Meter(ACC_MIGRATION.METER_IMPORT)
    try:
        if not rows:
            raise BadRequestError(ACC_MIGRATION.MSG_NO_ROWS)
        async with db.transaction() as tx:
            ctx = await _context(books, tx)
            result = _run_checks(ctx, kind, rows)
            if result.invalid:
                raise BadRequestError(ACC_MIGRATION.MSG_PROBLEMS.format(count=result.invalid))
            accounts = await engine.system_accounts(books, tx=tx)
            if kind in (ACC_MIGRATION.CUSTOMERS, ACC_MIGRATION.VENDORS):
                await _apply_parties(tx, books, kind, rows)
            elif kind == ACC_MIGRATION.ITEMS:
                await _apply_items(tx, books, rows, accounts)
            elif kind in (ACC_MIGRATION.OPEN_INVOICES, ACC_MIGRATION.OPEN_BILLS, ACC_MIGRATION.CLOSED_INVOICES):
                await _apply_documents(tx, books, kind, rows, accounts)
            elif kind == ACC_MIGRATION.QUOTATIONS:
                await _apply_quotations(tx, books, rows, ctx)
            else:
                every = await query.fetch_all(AccAccount, [query.eq(COL.COMPANY_ID, books.company_id)], tx=tx)
                await _apply_balances(tx, books, rows, accounts, every)
            await activity.record(
                books.caller, action=ACTION.CREATED, module=MODULE_NAME.ACCOUNTS,
                target=ACC_MIGRATION.TARGET.format(kind=kind), details=result.summary,
                company_id=books.company_id, tx=tx,
            )  # fmt: skip
        documents = kind not in (
            ACC_MIGRATION.CUSTOMERS,
            ACC_MIGRATION.VENDORS,
            ACC_MIGRATION.ITEMS,
            ACC_MIGRATION.ACCOUNT_BALANCES,
        )
        return s.ImportResultOut(
            imported=len(_groups(rows, kind != ACC_MIGRATION.OPEN_BILLS)) if documents else len(rows)
        )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
