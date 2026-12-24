"""Horizontal P&L: a trading account and a profit and loss account whose two sides always total the same."""

from decimal import Decimal
from types import SimpleNamespace

import pytest

from src.app.api.accounts.reports import export
from src.app.api.accounts.reports import schemas as s


def _section(*amounts):
    rows = [
        s.ReportRowOut.model_construct(account=SimpleNamespace(name=f"Account {i}"), amount=Decimal(a))
        for i, a in enumerate(amounts)
    ]
    return s.ReportSectionOut.model_construct(key="k", label="L", rows=rows, total=sum(r.amount for r in rows))


def _pnl(revenue, cost, other, expenses):
    gross = revenue.total - cost.total
    return s.ProfitAndLossOut.model_construct(
        revenue=revenue, cost_of_sales=cost, other_income=other, expenses=expenses,
        gross_profit=gross, net_profit=gross + other.total - expenses.total,
    )  # fmt: skip


@pytest.mark.parametrize(
    ("revenue", "cost", "other", "expenses", "carried"),
    [
        (("1000", "200"), ("700",), ("50",), ("300", "100"), ("To Gross profit c/d", "To Net profit")),
        (("500",), ("700",), (), ("100",), ("By Gross loss c/d", "By Net loss")),
        (("1000",), ("400",), (), ("900",), ("To Gross profit c/d", "By Net loss")),
    ],
)
def test_both_sides_balance(revenue, cost, other, expenses, carried):
    trading, pnl = export.profit_and_loss(
        _pnl(_section(*revenue), _section(*cost), _section(*other), _section(*expenses)), "horizontal"
    )
    for section in (trading, pnl):
        body, total = section.rows[:-1], section.rows[-1]
        left = sum(Decimal(r[1]) for r in body if r[1])
        right = sum(Decimal(r[3]) for r in body if r[3])
        assert left == right == Decimal(total[1]) == Decimal(total[3])
    labels = [cell for r in trading.rows + pnl.rows for cell in (r[0], r[2])]
    assert all(label in labels for label in carried)
