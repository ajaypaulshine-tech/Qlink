"""Report tables for the file downloads (ACCOUNTS_API 10): the same numbers as the JSON, as `render.Section`s.
Pure functions, no I/O: the JSON and the files can never disagree."""

from src.app.api.accounts.ledger import schemas as ls
from src.app.api.accounts.reports import schemas as s
from src.app.api.reports.render import Section
from src.core.artifacts.constants.default import ACC_REPORTS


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


def profit_and_loss(out: s.ProfitAndLossOut) -> list[Section]:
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
