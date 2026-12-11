"""KWD arithmetic (spec 2.4). Amounts and quantities are `Decimal`, NUMERIC(18,3) in the database and
JSON strings with three places on the wire. Never floats.

    line = line_amount(qty, rate)          # round_half_up(qty x rate, 3)
    cost = average_cost(old_qty, old_cost, qty, unit_cost)
"""

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from src.core.artifacts.constants.default import MONEY, TEXT

QUANTUM = Decimal(MONEY.QUANTUM)
ZERO = Decimal(MONEY.ZERO).quantize(QUANTUM)


def to_decimal(value: Any) -> Decimal:
    """A decimal from a string, int or Decimal; empty or None is zero."""
    if value is None or value == TEXT.EMPTY:
        return ZERO
    return value if isinstance(value, Decimal) else Decimal(str(value).replace(TEXT.COMMA, TEXT.EMPTY))


def round3(value: Decimal) -> Decimal:
    """Round half up to three places."""
    return value.quantize(QUANTUM, rounding=ROUND_HALF_UP)


def line_amount(qty: Decimal, rate: Decimal) -> Decimal:
    """Quantity x rate, rounded half up (also the value of stock: quantity x unit cost)."""
    return round3(qty * rate)


def average_cost(old_qty: Decimal, old_cost: Decimal, qty: Decimal, unit_cost: Decimal) -> Decimal:
    """Weighted average cost per unit after receiving `qty` at `unit_cost`."""
    new_qty = old_qty + qty
    if new_qty <= 0:
        return round3(unit_cost)
    return round3((line_amount(old_qty, old_cost) + line_amount(qty, unit_cost)) / new_qty)


def total(values: list[Decimal]) -> Decimal:
    return round3(sum(values, ZERO))
