"""Foreign-currency documents at the service boundary. A document's request is in its own currency; before the
existing KWD logic runs, its rates, discount and expense amounts are converted to KWD at the document rate, and its
foreign figures are stored beside the KWD ones afterwards. KWD documents pass through unchanged (rate 1).

    fx = await documents.resolve(books, body.currency_code, body.exchange_rate, body.date, party_currency, tx)
    kwd_lines = documents.lines_in_kwd(body.lines, fx)          # rate x exchange rate, unrounded
    ...existing create / update with kwd_lines...
    await documents.store(tx, books, Model, doc_id, LineModel, fk, fx, body.lines, discount=body.discount)

Line rates are converted unrounded, so a line's KWD amount is round3(qty x rate x exchange rate): the KWD value of
its foreign amount, without rounding the KWD unit price first.
"""

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Protocol, TypeVar

from src.app.api.accounts.access import Books
from src.app.api.accounts.fx import service as fx
from src.core.artifacts.constants.default import ACC_FX, COL
from src.core.exceptions import BadRequestError
from src.core.lib import query
from src.core.lib.money import ZERO, line_amount, round3, total
from src.core.utils.metering import Meter


class _Line(Protocol):
    qty: Decimal
    rate: Decimal

    def model_copy(self, *, update: dict[str, Any]) -> Any: ...


LineT = TypeVar("LineT", bound=_Line)


@dataclass(frozen=True)
class DocFx:
    """A document's currency and its rate (KWD for one unit)."""

    code: str = ACC_FX.BASE
    rate: Decimal = fx.ONE

    @property
    def foreign(self) -> bool:
        return not fx.is_base(self.code)

    def kwd(self, amount: Decimal) -> Decimal:
        return fx.to_kwd(amount, self.rate) if self.foreign else round3(amount)


KWD = DocFx()


async def resolve(
    books: Books,
    code: str | None,
    rate: Decimal | None,
    day: dt.date,
    tx: query.Runner = None,
    *,
    default: str | None = None,
) -> DocFx:
    """The document's currency (else the party's, else KWD) and rate (as typed, else the rate table's on `day`)."""
    m = Meter(ACC_FX.METER_RESOLVE)
    try:
        currency = code or default or ACC_FX.BASE
        if fx.is_base(currency):
            return KWD
        await fx.currency(books, currency, tx)
        chosen = rate if rate and rate > 0 else await fx.rate_on(books, currency, day, tx)
        return DocFx(code=currency, rate=fx.clean_rate(chosen))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def of(row: Any) -> DocFx:
    """The currency a saved document was booked in. Pure, no I/O."""
    code = getattr(row, COL.CURRENCY_CODE, ACC_FX.BASE) or ACC_FX.BASE
    return KWD if fx.is_base(code) else DocFx(code=code, rate=row.exchange_rate)


def same_as(source: Any, wanted: DocFx, kind: str) -> DocFx:
    """A credit note / return / conversion takes its source's currency and rate; another currency is refused."""
    booked = of(source)
    if wanted.foreign and wanted.code != booked.code:
        raise BadRequestError(ACC_FX.MSG_SAME_AS_SOURCE.format(kind=kind, code=booked.code))
    return booked


def lines_in_kwd(lines: list[LineT], doc: DocFx) -> list[LineT]:
    """Request lines with their rates in KWD. Pure, no I/O."""
    if not doc.foreign:
        return lines
    return [line.model_copy(update={COL.RATE: line.rate * doc.rate}) for line in lines]


def amounts_in_kwd(rows: list[Any], doc: DocFx, field: str = COL.AMOUNT) -> list[Any]:
    """Request rows (expense lines, allocations) with `field` in KWD. Pure, no I/O."""
    if not doc.foreign:
        return rows
    return [row.model_copy(update={field: doc.kwd(getattr(row, field))}) for row in rows]


def foreign_total(lines: list[_Line], discount: Decimal = ZERO, extra: list[Decimal] | None = None) -> Decimal:
    """The document total in its own currency. Pure, no I/O."""
    return round3(total([line_amount(x.qty, x.rate) for x in lines]) + total(extra or []) - discount)


async def store(
    tx: query.Runner,
    books: Books,
    model: type[query.Entity],
    doc_id: str,
    doc: DocFx,
    *,
    line_model: type[query.Entity] | None = None,
    fk_column: str | None = None,
    lines: list[_Line] | None = None,
    discount: Decimal | None = None,
    fx_total: Decimal | None = None,
) -> None:
    """Writes the currency, rate and foreign amounts of a saved document (and of its lines, by line number).
    KWD documents are written as KWD, rate 1, no foreign amounts, so a document changed back to KWD is cleared."""
    m = Meter(ACC_FX.METER_STORE)
    try:
        values: dict[str, Any] = dict(currency_code=doc.code, exchange_rate=doc.rate, fx_total=None)
        if doc.foreign:
            values[COL.FX_TOTAL] = fx_total if fx_total is not None else foreign_total(lines or [], discount or ZERO)
        if discount is not None:
            values[COL.FX_DISCOUNT] = round3(discount) if doc.foreign else None
        await query.update(model, values, [query.eq(COL.ID, doc_id)], actor=books.actor, tx=tx)
        if doc.foreign and line_model is not None and fk_column and lines:
            for position, line in enumerate(lines, start=1):
                await query.update(
                    line_model,
                    dict(fx_rate=round3(line.rate), fx_amount=line_amount(line.qty, line.rate)),
                    [query.eq(fk_column, doc_id), query.eq(COL.LINE_NO, position)],
                    actor=books.actor,
                    tx=tx,
                )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def entered_rate(line: Any, doc: DocFx) -> Decimal:
    """A saved line's rate as it was entered: the foreign rate on a foreign document. Pure, no I/O."""
    return line.fx_rate if doc.foreign and line.fx_rate is not None else line.rate


def entered_discount(row: Any, doc: DocFx) -> Decimal:
    return row.fx_discount if doc.foreign and row.fx_discount is not None else row.discount


def open_fx(document: Any) -> Decimal:
    """What is still unpaid on a foreign document, in its currency. Pure, no I/O."""
    return (document.fx_total or ZERO) - document.fx_paid


def kwd_share(document: Any, fx_amount: Decimal) -> Decimal:
    """The KWD that paying `fx_amount` of a foreign document clears: at the rate it was booked, and all of what is
    open when it pays the document in full (so no KWD is left behind). Pure, no I/O."""
    open_kwd = document.total - document.paid
    if fx_amount >= open_fx(document):
        return open_kwd
    return min(fx.to_kwd(fx_amount, document.exchange_rate), open_kwd)


@dataclass(frozen=True)
class Split:
    """A receipt or payment in KWD: `party` posts to receivables / payables (what it clears plus any advance at the
    payment rate), `bank` to the bank or cash account; the difference is the realised exchange gain or loss."""

    party: Decimal
    bank: Decimal


def split(doc: DocFx, amount: Decimal, shares: list[Decimal], allocated: Decimal) -> Split:
    """`amount` and `allocated` are in the payment currency, `shares` the KWD each allocation clears. Pure, no I/O."""
    if not doc.foreign:
        return Split(party=round3(amount), bank=round3(amount))
    return Split(party=round3(total(shares) + doc.kwd(amount - allocated)), bank=doc.kwd(amount))


def check_same_currency(doc: DocFx, document: Any, label: str) -> None:
    """A foreign payment pays documents in its own currency only."""
    if doc.foreign and of(document).code != doc.code:
        raise BadRequestError(ACC_FX.MSG_PAYMENT_CURRENCY.format(number=label, code=of(document).code, pay=doc.code))
