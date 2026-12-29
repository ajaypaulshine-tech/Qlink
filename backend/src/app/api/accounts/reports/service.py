"""Accounts reports and dashboard (ACCOUNTS_API 10). Mirrors the frontend mock's `reports.service.ts`.
Everything here reads the journal, stock and document tables; nothing writes."""

import calendar
import datetime as dt
from collections.abc import Callable
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

from src.app.api.accounts import engine
from src.app.api.accounts.access import Books
from src.app.api.accounts.ledger import service as ledger
from src.app.api.accounts.reports import schemas as s
from src.app.api.accounts.setup.schemas import AccountOut
from src.core.artifacts.constants.default import ACC_REPORTS, ACCOUNTS, COL, TEXT
from src.core.exceptions import NotFoundError
from src.core.lib import db, query
from src.core.lib.money import ZERO, line_amount, round3
from src.core.utils.metering import Meter
from src.db.models.accounts import AccAccount, AccCustomer, AccItem, AccPurchaseBill, AccPurchaseBillLine, AccVendor

_DEBIT_NATURE = (ACCOUNTS.ASSET, ACCOUNTS.EXPENSE)


def _natural(account: AccAccount, debit_minus_credit: Decimal) -> Decimal:
    """Assets and expenses are debit balances, the rest credit balances. Pure."""
    return debit_minus_credit if account.type in _DEBIT_NATURE else -debit_minus_credit


def _section(
    accounts: list[AccAccount], net: dict[str, Decimal], key: str, label: str, match: Callable[[AccAccount], bool]
) -> s.ReportSectionOut:
    """One report section: non-zero ledger accounts that match, grouped by parent group. Pure."""
    parents = {a.id: a for a in accounts}

    def parent(a: AccAccount) -> AccAccount | None:
        return parents.get(a.parent_id) if a.parent_id else None

    chosen = [a for a in accounts if not a.is_group and match(a) and net.get(a.id, ZERO) != 0]
    chosen.sort(
        key=lambda a: ACC_REPORTS.SORT_KEY.format(group=getattr(parent(a), COL.CODE, ACC_REPORTS.BLANK), code=a.code)
    )
    rows = [
        s.ReportRowOut(
            account=AccountOut.of(a), group=getattr(parent(a), COL.NAME, None), amount=_natural(a, net[a.id])
        )
        for a in chosen
    ]
    return s.ReportSectionOut(key=key, label=label, rows=rows, total=sum((r.amount for r in rows), ZERO))


def _profit_and_loss(
    accounts: list[AccAccount], net: dict[str, Decimal], date_from: dt.date, date_to: dt.date
) -> s.ProfitAndLossOut:
    """P&L sections from period net balances. Pure."""
    revenue = _section(
        accounts,
        net,
        ACC_REPORTS.KEY_REVENUE,
        ACC_REPORTS.LABEL_REVENUE,
        lambda a: a.type == ACCOUNTS.INCOME and a.is_trading,
    )
    cost = _section(
        accounts,
        net,
        ACC_REPORTS.KEY_COST,
        ACC_REPORTS.LABEL_COST,
        lambda a: a.type == ACCOUNTS.EXPENSE and a.is_trading,
    )
    other = _section(
        accounts,
        net,
        ACC_REPORTS.KEY_OTHER,
        ACC_REPORTS.LABEL_OTHER,
        lambda a: a.type == ACCOUNTS.INCOME and not a.is_trading,
    )
    expenses = _section(
        accounts,
        net,
        ACC_REPORTS.KEY_EXPENSES,
        ACC_REPORTS.LABEL_EXPENSES,
        lambda a: a.type == ACCOUNTS.EXPENSE and not a.is_trading,
    )
    gross = revenue.total - cost.total
    return s.ProfitAndLossOut(
        date_from=date_from, date_to=date_to, revenue=revenue, cost_of_sales=cost, gross_profit=gross,
        other_income=other, expenses=expenses, net_profit=gross + other.total - expenses.total,
    )  # fmt: skip


async def profit_and_loss(books: Books, date_from: dt.date, date_to: dt.date) -> s.ProfitAndLossOut:
    m = Meter(ACC_REPORTS.METER_PNL)
    try:
        ledger.check_period(date_from, date_to)
        accounts = await ledger.chart(books)
        net = await ledger.net_by_account(books, date_from, date_to)
        return _profit_and_loss(accounts, net, date_from, date_to)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def balance_sheet(books: Books, as_of: dt.date) -> s.BalanceSheetOut:
    m = Meter(ACC_REPORTS.METER_BALANCE_SHEET)
    try:
        accounts = await ledger.chart(books)
        net = await ledger.net_by_account(books, None, as_of)
        assets = _section(
            accounts, net, ACC_REPORTS.KEY_ASSETS, ACC_REPORTS.LABEL_ASSETS, lambda a: a.type == ACCOUNTS.ASSET
        )
        liabilities = _section(
            accounts,
            net,
            ACC_REPORTS.KEY_LIABILITIES,
            ACC_REPORTS.LABEL_LIABILITIES,
            lambda a: a.type == ACCOUNTS.LIABILITY,
        )
        equity = _section(
            accounts, net, ACC_REPORTS.KEY_EQUITY, ACC_REPORTS.LABEL_EQUITY, lambda a: a.type == ACCOUNTS.EQUITY
        )
        profit = -sum((net.get(a.id, ZERO) for a in accounts if a.type in (ACCOUNTS.INCOME, ACCOUNTS.EXPENSE)), ZERO)
        return s.BalanceSheetOut(
            as_of=as_of, assets=assets, liabilities=liabilities, equity=equity, profit_to_date=profit,
            total_liabilities_and_equity=liabilities.total + equity.total + profit,
        )  # fmt: skip
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def bucket_labels(days: list[int]) -> list[str]:
    """`1-30 days`, `31-60 days`, ..., `Over 90 days`. Pure."""
    labels = [
        ACC_REPORTS.LABEL_BUCKET.format(low=(days[i - 1] + 1) if i else 1, high=limit) for i, limit in enumerate(days)
    ]
    return [*labels, ACC_REPORTS.LABEL_BUCKET_OVER.format(days=days[-1])]


async def ageing(books: Books, side: str, as_of: dt.date) -> s.AgeingOut:
    """Receivables or payables by days past due. Open documents are the posted ones with a balance."""
    m = Meter(ACC_REPORTS.METER_AGEING)
    try:
        customers = side == ACC_REPORTS.SIDE_CUSTOMERS
        days = sorted((await engine.get_settings(books)).ageing_buckets)
        accounts = await engine.system_accounts(books)
        control = accounts[ACCOUNTS.SYS_RECEIVABLES if customers else ACCOUNTS.SYS_PAYABLES]
        parties = await query.fetch_all(
            AccCustomer if customers else AccVendor, [query.eq(COL.COMPANY_ID, books.company_id)]
        )
        binds = dict(company_id=books.company_id, account_id=control.id, as_of=as_of)
        balances = {
            r.party_id: r.balance
            for r in await db.fetch_all_as(
                s.PartyBalanceRow,
                ACC_REPORTS.SQL_BALANCES_CUSTOMER if customers else ACC_REPORTS.SQL_BALANCES_VENDOR,
                binds, name=ACC_REPORTS.METER_AGEING_SQL,
            )
        }  # fmt: skip
        docs = await db.fetch_all_as(
            s.OpenDocRow,
            ACC_REPORTS.SQL_OPEN_INVOICES if customers else ACC_REPORTS.SQL_OPEN_BILLS,
            dict(company_id=books.company_id, as_of=as_of),
            name=ACC_REPORTS.METER_AGEING_SQL,
        )
        last = {
            r.party_id: r.last_date
            for r in await db.fetch_all_as(
                s.LastPaymentRow,
                ACC_REPORTS.SQL_LAST_RECEIPT if customers else ACC_REPORTS.SQL_LAST_PAYMENT,
                dict(company_id=books.company_id, as_of=as_of), name=ACC_REPORTS.METER_AGEING_SQL,
            )
        }  # fmt: skip
        open_by_party: dict[str, list[s.OpenDocRow]] = {}
        for d in docs:
            open_by_party.setdefault(d.party_id, []).append(d)
        rows: list[s.AgeingRowOut] = []
        for p in parties:
            raw = balances.get(p.id, ZERO)
            total = raw if customers else -raw
            open_docs = open_by_party.get(p.id, [])
            if total == 0 and not open_docs:
                continue
            buckets = [ZERO] * (len(days) + 1)
            current = ZERO
            for d in open_docs:
                overdue = (as_of - d.due_date).days
                balance = d.total - d.paid
                if overdue <= 0:
                    current += balance
                else:
                    index = next((i for i, limit in enumerate(days) if overdue <= limit), len(days))
                    buckets[index] += balance
            rows.append(
                s.AgeingRowOut(
                    party_id=p.id,
                    code=p.code,
                    name=p.name,
                    phone=p.phone,
                    current=current,
                    buckets=buckets,
                    unapplied=total - current - sum(buckets, ZERO),
                    total=total,
                    last_payment_date=last.get(p.id),
                )  # fmt: skip
            )
        rows.sort(key=lambda r: r.total, reverse=True)
        totals = s.AgeingTotalsOut(
            current=sum((r.current for r in rows), ZERO),
            buckets=[sum((r.buckets[i] for r in rows), ZERO) for i in range(len(days) + 1)],
            unapplied=sum((r.unapplied for r in rows), ZERO),
            total=sum((r.total for r in rows), ZERO),
        )
        return s.AgeingOut(side=side, as_of=as_of, bucket_labels=bucket_labels(days), rows=rows, totals=totals)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def analysis(books: Books, side: str, by: str, date_from: dt.date, date_to: dt.date) -> list[s.AnalysisRowOut]:
    """Posted invoices less credit notes (or bills less returns) in the period; opening documents excluded."""
    m = Meter(ACC_REPORTS.METER_ANALYSIS)
    try:
        ledger.check_period(date_from, date_to)
        sql = ACC_REPORTS.SQL_ANALYSIS[(side, by)]
        found = await db.fetch_all_as(
            s.AnalysisSqlRow, sql, dict(company_id=books.company_id, date_from=date_from, date_to=date_to),
            name=ACC_REPORTS.METER_ANALYSIS_SQL,
        )  # fmt: skip
        show_cost = side == ACC_REPORTS.SIDE_SALES and books.can(ACCOUNTS.PERM_VIEW_MARGIN)
        return [
            s.AnalysisRowOut(
                key=r.ref_key,
                label=r.label,
                sub=r.sub,
                qty=None if r.qty is None else round3(r.qty),
                amount=round3(r.amount),
                count=r.doc_count,
                cost=round3(r.cost or ZERO) if show_cost else None,
                margin=round3(r.amount - (r.cost or ZERO)) if show_cost else None,
            )  # fmt: skip
            for r in found
        ]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def stock(books: Books, date_from: dt.date, date_to: dt.date) -> list[s.StockRowOut]:
    m = Meter(ACC_REPORTS.METER_STOCK)
    try:
        ledger.check_period(date_from, date_to)
        found = await db.fetch_all_as(
            s.StockSqlRow,
            ACC_REPORTS.SQL_STOCK,
            dict(company_id=books.company_id, date_from=date_from, date_to=date_to),
            name=ACC_REPORTS.METER_STOCK_SQL,
        )
        return [
            s.StockRowOut(
                item_id=r.id,
                code=r.code,
                name_en=r.name_en,
                name_ar=r.name_ar,
                uom=r.uom,
                opening=round3(r.opening),
                received=round3(r.received),
                issued=round3(r.issued),
                closing=round3(r.opening + r.received - r.issued),
                avg_cost=r.avg_cost,
                value=line_amount(r.opening + r.received - r.issued, r.avg_cost),
            )  # fmt: skip
            for r in found
        ]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def job_costing(books: Books) -> list[s.JobCostingRowOut]:
    m = Meter(ACC_REPORTS.METER_JOBS)
    try:
        found = await db.fetch_all_as(
            s.JobSqlRow, ACC_REPORTS.SQL_JOB_COSTING, dict(company_id=books.company_id), name=ACC_REPORTS.METER_JOBS_SQL
        )
        return [
            s.JobCostingRowOut(
                job_id=r.id,
                code=r.code,
                name=r.name,
                customer_name=r.customer_name or ACC_REPORTS.BLANK,
                status=r.status,
                quoted=round3(r.quoted),
                revenue=round3(r.revenue),
                materials=round3(r.materials),
                issued=round3(r.issued),
                other_costs=round3(r.other_costs),
                profit=round3(r.revenue - r.materials - r.issued - r.other_costs),
            )  # fmt: skip
            for r in found
        ]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def job_detail(books: Books, job_id: str) -> s.JobDetailOut:
    """One job's summary row and every line behind it, so the costing can be checked against its invoices."""
    m = Meter(ACC_REPORTS.METER_JOB_DETAIL)
    try:
        job = next((r for r in await job_costing(books) if r.job_id == job_id), None)
        if job is None:
            raise NotFoundError(ACC_REPORTS.MSG_JOB_NOT_FOUND)
        binds = dict(company_id=books.company_id, job_id=job_id)
        lines = await db.fetch_all_as(
            s.JobLineOut, ACC_REPORTS.SQL_JOB_LINES, binds, name=ACC_REPORTS.METER_JOB_LINES_SQL
        )
        # Materials sold item by item instead of one cost-of-goods line per invoice.
        materials = await job_materials(books, job_id)
        lines = [
            x for x in lines
            if not (x.category == ACC_REPORTS.CATEGORY_MATERIALS and x.doc_type in ACC_REPORTS.MATERIAL_DOC_TYPES)
        ] + materials  # fmt: skip
        lines.sort(key=lambda x: (x.date, x.number))
        return s.JobDetailOut(job=job, lines=lines)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def with_source(row: s.JobMaterialRow, cogs: AccAccount, bills: list[tuple[dt.date, Any]]) -> s.JobLineOut:
    """A material line with where its goods came from: the latest purchase bill of the item on or before the sale
    (`bills`: (date, bill info), newest first), else opening stock at the average unit cost. Pure, no I/O."""
    bill = next((b for day, b in bills if day <= row.date), None)
    return s.JobLineOut(
        date=row.date, number=row.number, doc_type=row.doc_type, source_id=row.source_id, account_code=cogs.code,
        account_name=cogs.name, category=ACC_REPORTS.CATEGORY_MATERIALS, amount=row.amount,
        item_code=row.item_code, item_name=row.item_name, uom=row.uom, qty=row.qty, unit_cost=row.unit_cost,
        stock_source=ACC_REPORTS.SOURCE_BILL if bill else ACC_REPORTS.SOURCE_OPENING,
        bill_id=bill.id if bill else None, bill_number=bill.number if bill else None,
        bill_date=bill.date if bill else None, bill_rate=bill.rate if bill else None,
        vendor_name=bill.vendor_name if bill else None,
    )  # fmt: skip


async def _last_bills(books: Books, item_ids: list[str]) -> dict[str, list[tuple[dt.date, Any]]]:
    """Posted purchase bills of each item, newest first, with the price paid and the vendor."""
    m = Meter(ACC_REPORTS.METER_LAST_BILLS)
    try:
        if not item_ids:
            return {}
        bill_lines = await query.fetch_all(
            AccPurchaseBillLine, [query.eq(COL.COMPANY_ID, books.company_id), query.in_(COL.ITEM_ID, item_ids)]
        )
        bill_ids = sorted({x.purchase_bill_id for x in bill_lines})
        bills = {
            b.id: b
            for b in await query.fetch_all(
                AccPurchaseBill,
                [query.eq(COL.COMPANY_ID, books.company_id), query.in_(COL.ID, bill_ids),
                 query.eq(COL.STATUS, ACCOUNTS.POSTED)],
            )
        } if bill_ids else {}  # fmt: skip
        vendors = {v.id: v.name for v in await query.fetch_all(AccVendor, [query.eq(COL.COMPANY_ID, books.company_id)])}
        result: dict[str, list[tuple[dt.date, Any]]] = {}
        for line in bill_lines:
            bill = bills.get(line.purchase_bill_id)
            if bill is None:
                continue
            info = SimpleNamespace(
                id=bill.id, number=bill.number, date=bill.doc_date, rate=line.rate,
                vendor_name=vendors.get(bill.vendor_id),
            )  # fmt: skip
            result.setdefault(line.item_id, []).append((bill.doc_date, info))
        for found in result.values():
            found.sort(key=lambda x: (x[0], x[1].number or TEXT.EMPTY), reverse=True)
        return result
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def job_materials(books: Books, job_id: str) -> list[s.JobLineOut]:
    """The goods sold to a job, item by item, each with its latest purchase bill (or opening stock)."""
    m = Meter(ACC_REPORTS.METER_JOB_MATERIALS)
    try:
        rows = await db.fetch_all_as(
            s.JobMaterialRow, ACC_REPORTS.SQL_JOB_MATERIALS, dict(company_id=books.company_id, job_id=job_id),
            name=ACC_REPORTS.METER_JOB_MATERIALS,
        )  # fmt: skip
        if not rows:
            return []
        cogs = (await engine.system_accounts(books))[ACCOUNTS.SYS_COGS]
        bills = await _last_bills(books, sorted({r.item_id for r in rows}))
        return [with_source(r, cogs, bills.get(r.item_id, [])) for r in rows]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def expense_tags(books: Books, date_from: dt.date, date_to: dt.date) -> list[s.ExpenseTagLineOut]:
    """Expense lines tagged to an employee or a vehicle in the period; the page groups them either way."""
    m = Meter(ACC_REPORTS.METER_EXPENSE_TAGS)
    try:
        ledger.check_period(date_from, date_to)
        return await db.fetch_all_as(
            s.ExpenseTagLineOut,
            ACC_REPORTS.SQL_EXPENSE_TAGS,
            dict(company_id=books.company_id, date_from=date_from, date_to=date_to),
            name=ACC_REPORTS.METER_EXPENSE_TAGS_SQL,
        )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Dashboard ────────────────────────────────────────────────────────────────


def _open_documents(docs: list[s.OpenDocRow], today: dt.date) -> list[s.OpenDocumentOut]:
    """Open documents as the dashboard lists them. Pure."""
    return [
        s.OpenDocumentOut(
            id=d.id,
            number=d.number,
            date=d.doc_date,
            due_date=d.due_date,
            total=d.total,
            paid=d.paid,
            balance=d.total - d.paid,
            days_overdue=max((today - d.due_date).days, 0),
            party=d.party_name,
        )  # fmt: skip
        for d in docs
    ]


def _month_start(today: dt.date, back: int) -> dt.date:
    """First day of the month `back` months before today's month. Pure."""
    index = today.year * ACC_REPORTS.MONTHS_PER_YEAR + today.month - 1 - back
    return dt.date(index // ACC_REPORTS.MONTHS_PER_YEAR, index % ACC_REPORTS.MONTHS_PER_YEAR + 1, 1)


async def dashboard(books: Books) -> s.DashboardOut:
    m = Meter(ACC_REPORTS.METER_DASHBOARD)
    try:
        today = dt.date.today()
        accounts = await ledger.chart(books)
        net = await ledger.net_by_account(books, None, today)

        def total(match: Callable[[AccAccount], bool]) -> Decimal:
            return sum((net.get(a.id, ZERO) for a in accounts if not a.is_group and match(a)), ZERO)

        month_start = _month_start(today, 0)
        month = _profit_and_loss(accounts, await ledger.net_by_account(books, month_start, today), month_start, today)
        trend: list[s.TrendOut] = []
        month_bought = ZERO
        for back in range(ACC_REPORTS.TREND_MONTHS - 1, -1, -1):
            first = _month_start(today, back)
            last = first.replace(day=calendar.monthrange(first.year, first.month)[1])
            pnl = _profit_and_loss(accounts, await ledger.net_by_account(books, first, last), first, last)
            bought = await db.fetch_value(
                ACC_REPORTS.SQL_PURCHASES, dict(company_id=books.company_id, date_from=first, date_to=last),
                name=ACC_REPORTS.METER_DASHBOARD_SQL,
            )  # fmt: skip
            month_bought = bought or ZERO
            trend.append(
                s.TrendOut(
                    month=ACC_REPORTS.MONTH_NAMES[first.month - 1],
                    sales=float(pnl.revenue.total),
                    purchases=float(bought or ZERO),
                    profit=float(pnl.net_profit),
                )  # fmt: skip
            )
        binds = dict(company_id=books.company_id, as_of=today)
        invoices = await db.fetch_all_as(
            s.OpenDocRow, ACC_REPORTS.SQL_OPEN_INVOICES, binds, name=ACC_REPORTS.METER_DASHBOARD_SQL
        )
        bills = await db.fetch_all_as(
            s.OpenDocRow, ACC_REPORTS.SQL_OPEN_BILLS, binds, name=ACC_REPORTS.METER_DASHBOARD_SQL
        )
        overdue = [d for d in _open_documents(invoices, today) if d.days_overdue > 0]
        soon = today + dt.timedelta(days=ACC_REPORTS.DUE_SOON_DAYS)
        due_soon = _open_documents([d for d in bills if d.due_date <= soon], today)
        stock_value = await db.fetch_value(
            ACC_REPORTS.SQL_STOCK_VALUE, dict(company_id=books.company_id), name=ACC_REPORTS.METER_DASHBOARD_SQL
        )
        control = (await engine.system_accounts(books))[ACCOUNTS.SYS_RECEIVABLES]
        debtors = await db.fetch_all_as(
            s.DebtorRow, ACC_REPORTS.SQL_TOP_DEBTORS,
            dict(company_id=books.company_id, account_id=control.id, top_n=ACC_REPORTS.TOP_N),
            name=ACC_REPORTS.METER_DASHBOARD_SQL,
        )  # fmt: skip
        overdue.sort(key=lambda d: d.days_overdue, reverse=True)
        return s.DashboardOut(
            cash_and_bank=total(lambda a: a.is_bank or a.is_cash),
            receivables=total(lambda a: a.system_key == ACCOUNTS.SYS_RECEIVABLES),
            receivables_overdue=sum((d.balance for d in overdue), ZERO),
            payables=-total(lambda a: a.system_key == ACCOUNTS.SYS_PAYABLES),
            payables_due_soon=sum((d.balance for d in due_soon), ZERO),
            stock_value=round3(stock_value or ZERO),
            month_sales=month.revenue.total, month_purchases=month_bought,
            month_gross_profit=month.gross_profit, month_net_profit=month.net_profit, trend=trend,
            overdue_invoices=overdue[: ACC_REPORTS.TOP_N], bills_due_soon=due_soon[: ACC_REPORTS.TOP_N],
            top_debtors=[s.DebtorOut(id=d.id, name=d.name, balance=d.balance) for d in debtors],
        )  # fmt: skip
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def item_activity(books: Books, item_id: str, date_from: dt.date, date_to: dt.date) -> s.ItemActivityOut:
    """An item's purchases (vendor, bill, qty, cost) and sales (customer, invoice, qty, price) in the period, with
    totals and averages. Returns count against them. Opening documents are excluded, as in the analysis report."""
    m = Meter(ACC_REPORTS.METER_ITEM_ACTIVITY)
    try:
        ledger.check_period(date_from, date_to)
        item = await query.fetch_one(AccItem, [query.eq(COL.COMPANY_ID, books.company_id), query.eq(COL.ID, item_id)])
        if item is None:
            raise NotFoundError(ACC_REPORTS.MSG_ITEM_NOT_FOUND)
        binds = dict(company_id=books.company_id, item_id=item_id, date_from=date_from, date_to=date_to)
        purchases = await db.fetch_all_as(
            s.ItemActivityRowOut, ACC_REPORTS.SQL_ITEM_PURCHASES, binds, name=ACC_REPORTS.METER_ITEM_ACTIVITY_SQL
        )
        sales = await db.fetch_all_as(
            s.ItemActivityRowOut, ACC_REPORTS.SQL_ITEM_SALES, binds, name=ACC_REPORTS.METER_ITEM_ACTIVITY_SQL
        )
        show_cost = books.can(ACCOUNTS.PERM_VIEW_MARGIN)
        if not show_cost:
            sales = [r.model_copy(update={COL.COST: None}) for r in sales]
        bought_qty = sum((r.qty for r in purchases), ZERO)
        bought = sum((r.amount for r in purchases), ZERO)
        sold_qty = sum((r.qty for r in sales), ZERO)
        sold = sum((r.amount for r in sales), ZERO)
        cost = sum((r.cost or ZERO for r in sales), ZERO)
        return s.ItemActivityOut(
            item_id=item.id, code=item.code, name_en=item.name_en, name_ar=item.name_ar, uom=item.uom,
            date_from=date_from, date_to=date_to, purchases=purchases, sales=sales,
            purchased_qty=round3(bought_qty), purchased_amount=round3(bought),
            avg_cost=round3(bought / bought_qty) if bought_qty else None,
            sold_qty=round3(sold_qty), sold_amount=round3(sold),
            avg_price=round3(sold / sold_qty) if sold_qty else None,
            cost=round3(cost) if show_cost else None, margin=round3(sold - cost) if show_cost else None,
        )  # fmt: skip
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
