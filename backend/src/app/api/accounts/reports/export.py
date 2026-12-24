"""Report tables for the file downloads (ACCOUNTS_API 10): the same numbers as the JSON, as `render.Section`s.
Pure functions, no I/O: the JSON and the files can never disagree."""

from itertools import zip_longest

from src.app.api.accounts.ledger import schemas as ls
from src.app.api.accounts.reports import schemas as s
from src.app.api.reports.render import Section
from src.core.artifacts.constants.default import ACC_REPORTS
from src.core.lib.money import ZERO


def _cells(*values: object) -> list[str]:
    return [ACC_REPORTS.BLANK if v is None else str(v) for v in values]


def trial_balance(out: ls.TrialBalanceOut) -> list[Section]:
    rows = [_cells(r.account.code, r.account.name, r.debit, r.credit) for r in out.rows]
    rows.append(_cells(ACC_REPORTS.BLANK, ACC_REPORTS.LABEL_TOTAL, out.total_debit, out.total_credit))
    return [Section(ACC_REPORTS.TITLE_TRIAL_BALANCE, ACC_REPORTS.HDR_TRIAL_BALANCE, rows)]


def _section_rows(section: s.ReportSectionOut) -> list[list[str]]:
    rows = [_cells(section.label, r.group, r.account.code, r.account.name, r.amount) for r in section.rows]
    rows.append(_cells(section.label, ACC_REPORTS.BLANK, ACC_REPORTS.BLANK, ACC_REPORTS.LABEL_TOTAL, section.total))
    return rows


def _side(label: str, section: s.ReportSectionOut) -> list[tuple[str, object]]:
    return [(label.format(name=r.account.name), r.amount) for r in section.rows]


def _t_account(title: str, left: list[tuple[str, object]], right: list[tuple[str, object]], total: object) -> Section:
    """Two sides next to each other, padded to the same length, then the equal totals."""
    rows = [
        _cells(*(left_row or (None, None)), *(right_row or (None, None)))
        for left_row, right_row in zip_longest(left, right)
    ]
    rows.append(_cells(ACC_REPORTS.LABEL_TOTAL, total, ACC_REPORTS.LABEL_TOTAL, total))
    return Section(title, ACC_REPORTS.HDR_HORIZONTAL, rows)


def profit_and_loss_horizontal(out: s.ProfitAndLossOut) -> list[Section]:
    """The traditional two-sided form: a trading account (sales against cost of sales, balanced by the gross profit
    or loss carried down) and a profit and loss account (expenses against the gross result and other income,
    balanced by the net profit or loss). Each pair of sides totals the same."""
    gross, net = out.gross_profit, out.net_profit
    trading_left = _side(ACC_REPORTS.LABEL_TO, out.cost_of_sales)
    trading_right = _side(ACC_REPORTS.LABEL_BY, out.revenue)
    if gross >= ZERO:
        trading_left.append((ACC_REPORTS.LABEL_GROSS_PROFIT_CD, gross))
    else:
        trading_right.append((ACC_REPORTS.LABEL_GROSS_LOSS_CD, -gross))
    pnl_left = _side(ACC_REPORTS.LABEL_TO, out.expenses)
    pnl_right = _side(ACC_REPORTS.LABEL_BY, out.other_income)
    if gross >= ZERO:
        pnl_right.insert(0, (ACC_REPORTS.LABEL_GROSS_PROFIT_BD, gross))
    else:
        pnl_left.insert(0, (ACC_REPORTS.LABEL_GROSS_LOSS_BD, -gross))
    if net >= ZERO:
        pnl_left.append((ACC_REPORTS.LABEL_NET_PROFIT, net))
    else:
        pnl_right.append((ACC_REPORTS.LABEL_NET_LOSS, -net))
    return [
        _t_account(
            ACC_REPORTS.TITLE_TRADING, trading_left, trading_right, max(out.revenue.total, out.cost_of_sales.total)
        ),
        _t_account(ACC_REPORTS.TITLE_PNL_ACCOUNT, pnl_left, pnl_right, sum((a for _, a in pnl_left), ZERO)),
    ]


def profit_and_loss(out: s.ProfitAndLossOut, layout: str = ACC_REPORTS.LAYOUT_VERTICAL) -> list[Section]:
    if layout == ACC_REPORTS.LAYOUT_HORIZONTAL:
        return profit_and_loss_horizontal(out)
    rows = [
        *_section_rows(out.revenue),
        *_section_rows(out.cost_of_sales),
        _cells(ACC_REPORTS.BLANK, ACC_REPORTS.BLANK, ACC_REPORTS.BLANK, ACC_REPORTS.LABEL_GROSS, out.gross_profit),
        *_section_rows(out.other_income),
        *_section_rows(out.expenses),
        _cells(ACC_REPORTS.BLANK, ACC_REPORTS.BLANK, ACC_REPORTS.BLANK, ACC_REPORTS.LABEL_NET, out.net_profit),
    ]
    return [Section(ACC_REPORTS.TITLE_PNL, ACC_REPORTS.HDR_SECTION, rows)]


def balance_sheet(out: s.BalanceSheetOut) -> list[Section]:
    rows = [
        *_section_rows(out.assets),
        *_section_rows(out.liabilities),
        *_section_rows(out.equity),
        _cells(
            ACC_REPORTS.BLANK,
            ACC_REPORTS.BLANK,
            ACC_REPORTS.BLANK,
            ACC_REPORTS.LABEL_PROFIT_TO_DATE,
            out.profit_to_date,
        ),
        _cells(
            ACC_REPORTS.BLANK,
            ACC_REPORTS.BLANK,
            ACC_REPORTS.BLANK,
            ACC_REPORTS.LABEL_TOTAL_LE,
            out.total_liabilities_and_equity,
        ),
    ]
    return [Section(ACC_REPORTS.TITLE_BALANCE_SHEET, ACC_REPORTS.HDR_SECTION, rows)]


def ageing(out: s.AgeingOut) -> list[Section]:
    headers = (
        *ACC_REPORTS.HDR_AGEING_HEAD,
        ACC_REPORTS.LABEL_CURRENT,
        *out.bucket_labels,
        *ACC_REPORTS.HDR_AGEING_TAIL,
    )
    rows = [_cells(r.code, r.name, r.current, *r.buckets, r.unapplied, r.total, r.last_payment_date) for r in out.rows]
    t = out.totals
    rows.append(_cells(ACC_REPORTS.BLANK, ACC_REPORTS.LABEL_TOTAL, t.current, *t.buckets, t.unapplied, t.total, None))
    return [Section(ACC_REPORTS.TITLE_AGEING.format(side=out.side), headers, rows)]


def analysis(rows: list[s.AnalysisRowOut], side: str) -> list[Section]:
    body = [_cells(r.label, r.sub, r.count, r.qty, r.amount, r.cost, r.margin) for r in rows]
    return [Section(ACC_REPORTS.TITLE_ANALYSIS.format(side=side), ACC_REPORTS.HDR_ANALYSIS, body)]


def stock(rows: list[s.StockRowOut]) -> list[Section]:
    body = [
        _cells(r.code, r.name_en, r.uom, r.opening, r.received, r.issued, r.closing, r.avg_cost, r.value) for r in rows
    ]
    return [Section(ACC_REPORTS.TITLE_STOCK, ACC_REPORTS.HDR_STOCK, body)]


def job_costing(rows: list[s.JobCostingRowOut]) -> list[Section]:
    body = [
        _cells(
            r.code,
            r.name,
            r.customer_name,
            r.status,
            r.quoted,
            r.revenue,
            r.materials,
            r.issued,
            r.other_costs,
            r.profit,
        )
        for r in rows
    ]
    return [Section(ACC_REPORTS.TITLE_JOBS, ACC_REPORTS.HDR_JOBS, body)]


def day_book(entries: list[ls.EntryOut], names: dict[str, str]) -> list[Section]:
    body = [
        _cells(
            e.date,
            e.number,
            e.doc_type,
            e.narration,
            names.get(line.account_id, line.account_id),
            line.debit,
            line.credit,
        )
        for e in entries
        for line in e.lines
    ]
    return [Section(ACC_REPORTS.TITLE_DAY_BOOK, ACC_REPORTS.HDR_DAY_BOOK, body)]
