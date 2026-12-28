"""Multi-currency: foreign prices booked in KWD without rounding the unit price, payments split between what they
clear (at the documents' rates) and the bank (at the payment rate), and month-end revaluation that balances."""

from decimal import Decimal
from types import SimpleNamespace

from src.app.api.accounts.fx import documents as fxdocs
from src.app.api.accounts.fx import revaluation
from src.app.api.accounts.sales import schemas as sales

D = Decimal
USD = fxdocs.DocFx(code="USD", rate=D("0.30700000"))


def _invoice(total_fx, total_kwd, paid_fx="0", paid_kwd="0", rate="0.30700000"):
    return SimpleNamespace(
        id="inv-1", company_id="co", number="INV-1", customer_id="c1", currency_code="USD", exchange_rate=D(rate),
        fx_total=D(total_fx), total=D(total_kwd), fx_paid=D(paid_fx), paid=D(paid_kwd),
    )  # fmt: skip


def test_foreign_rates_become_kwd_without_rounding_the_unit_price():
    lines = [sales.LineIn(item_id="i", qty=D(1000), rate=D("0.10"))]
    kwd = fxdocs.lines_in_kwd(lines, USD)
    assert kwd[0].rate == D("0.0307")  # not rounded to 0.031, which would book 31.000 for 30.700
    assert fxdocs.foreign_total(lines) == D("100.000")
    assert fxdocs.lines_in_kwd(lines, fxdocs.KWD) is lines
    assert USD.kwd(D("100")) == D("30.700") and fxdocs.KWD.kwd(D("1.2345")) == D("1.235")


def test_paying_in_full_clears_all_kwd_and_part_payments_clear_at_the_booked_rate():
    inv = _invoice("1000", "307.000")
    assert fxdocs.kwd_share(inv, D("1000")) == D("307.000")
    assert fxdocs.kwd_share(inv, D("400")) == D("122.800")
    assert fxdocs.kwd_share(_invoice("1000", "307.000", "999.99", "306.997"), D("0.01")) == D("0.003")


def test_a_receipt_at_a_higher_rate_books_the_bank_higher_and_the_difference_as_a_gain():
    pay = fxdocs.DocFx(code="USD", rate=D("0.31000000"))
    inv = _invoice("1000", "307.000")
    share = fxdocs.kwd_share(inv, D("1000"))
    money = fxdocs.split(pay, D("1200"), [share], D("1000"))
    assert money.bank == D("372.000")  # 1200 x 0.310
    assert money.party == D("369.000")  # 307.000 cleared + 200 advance x 0.310
    assert money.bank - money.party == D("3.000")  # realised gain: 1000 x (0.310 - 0.307)
    kwd = fxdocs.split(fxdocs.KWD, D("50"), [D("50")], D("50"))
    assert (kwd.party, kwd.bank) == (D("50.000"), D("50.000"))


def test_month_end_revaluation_values_open_balances_at_the_closing_rate_and_balances():
    inv = _invoice("1000", "307.000", "400", "122.800")
    bill = SimpleNamespace(
        id="b1", company_id="co", number="PB-1", vendor_id="v1", currency_code="USD", exchange_rate=D("0.305"),
        fx_total=D("500"), total=D("152.500"), fx_paid=D("0"), paid=D("0"),
    )  # fmt: skip
    lines = [
        revaluation.revalue(inv, "SALES_INVOICE", D("0.31")),
        revaluation.revalue(bill, "PURCHASE_BILL", D("0.31")),
    ]
    first = lines[0]
    assert (first.fx_balance, first.book_balance, first.revalued_balance) == (D(600), D("184.200"), D("186.000"))
    assert lines[0].difference == D("1.800")  # receivable worth more: gain
    assert lines[1].difference == D("2.500")  # payable costs more: loss
    assert revaluation.net_gain(lines) == D("-0.700")
    for reverse in (False, True):
        entry = revaluation.entry_lines(lines, "ar", "ap", "fx", reverse=reverse)
        assert sum(x.debit for x in entry) == sum(x.credit for x in entry) == D("4.300")
    posted = revaluation.entry_lines(lines, "ar", "ap", "fx")
    assert [(x.account_id, x.debit, x.credit) for x in posted] == [
        ("ar", D("1.800"), D(0)), ("fx", D(0), D("1.800")), ("ap", D(0), D("2.500")), ("fx", D("2.500"), D(0)),
    ]  # fmt: skip
