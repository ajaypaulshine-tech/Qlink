import type { Account } from '@/types/accounts';
import type { Fils, Qty } from '@/lib/money';
import { get } from '../http';
import { nullToUndefined, optFils, toFils, toQty } from './convert';
import type { AccountsDashboard, AgeingReport, AgeingRow, AnalysisRow, BalanceSheet, ExpenseTagLine, JobCostingDetail, JobCostingLine, JobCostingRow, ProfitAndLoss, ReportSection, StockReportRow, ItemActivity, ItemActivityRow } from '@/types/accounts';

/** Reports and the dashboard over HTTP. */

const BASE = '/accounts';

interface ApiSection {
  key: string;
  label: string;
  rows: Array<{ account: Account; group?: string | null; amount: string }>;
  total: string;
}

const toSection = (s: ApiSection): ReportSection => ({
  key: s.key,
  label: s.label,
  rows: s.rows.map((r) => nullToUndefined({ account: nullToUndefined(r.account), group: r.group, amount: toFils(r.amount) }) as ReportSection['rows'][number]),
  total: toFils(s.total),
});

type JobMoney = 'quoted' | 'revenue' | 'materials' | 'issued' | 'otherCosts' | 'profit';
type ApiJobRow = Omit<JobCostingRow, JobMoney> & Record<JobMoney, string>;

const toJobRow = (r: ApiJobRow): JobCostingRow => ({
  ...r, quoted: toFils(r.quoted), revenue: toFils(r.revenue), materials: toFils(r.materials), issued: toFils(r.issued),
  otherCosts: toFils(r.otherCosts), profit: toFils(r.profit),
});

export const reportsService = {
  async profitAndLoss(p: { from: string; to: string }): Promise<ProfitAndLoss> {
    const raw = await get<{ from: string; to: string; revenue: ApiSection; costOfSales: ApiSection; grossProfit: string; otherIncome: ApiSection; expenses: ApiSection; netProfit: string }>(`${BASE}/reports/profit-and-loss`, p);
    return {
      from: raw.from,
      to: raw.to,
      revenue: toSection(raw.revenue),
      costOfSales: toSection(raw.costOfSales),
      grossProfit: toFils(raw.grossProfit),
      otherIncome: toSection(raw.otherIncome),
      expenses: toSection(raw.expenses),
      netProfit: toFils(raw.netProfit),
    };
  },

  async balanceSheet(p: { asOf: string }): Promise<BalanceSheet> {
    const raw = await get<{ asOf: string; assets: ApiSection; liabilities: ApiSection; equity: ApiSection; profitToDate: string; totalLiabilitiesAndEquity: string }>(`${BASE}/reports/balance-sheet`, p);
    return {
      asOf: raw.asOf,
      assets: toSection(raw.assets),
      liabilities: toSection(raw.liabilities),
      equity: toSection(raw.equity),
      profitToDate: toFils(raw.profitToDate),
      totalLiabilitiesAndEquity: toFils(raw.totalLiabilitiesAndEquity),
    };
  },

  async ageing(p: { side: 'customers' | 'vendors'; asOf: string }): Promise<AgeingReport> {
    const raw = await get<{
      side: 'customers' | 'vendors';
      asOf: string;
      bucketLabels: string[];
      rows: Array<Omit<AgeingRow, 'current' | 'buckets' | 'unapplied' | 'total'> & { current: string; buckets: string[]; unapplied: string; total: string }>;
      totals: { current: string; buckets: string[]; unapplied: string; total: string };
    }>(`${BASE}/reports/ageing`, p);
    return {
      side: raw.side,
      asOf: raw.asOf,
      bucketLabels: raw.bucketLabels,
      rows: raw.rows.map((r) => nullToUndefined({ ...r, current: toFils(r.current), buckets: r.buckets.map(toFils), unapplied: toFils(r.unapplied), total: toFils(r.total) })),
      totals: {
        current: toFils(raw.totals.current),
        buckets: raw.totals.buckets.map(toFils),
        unapplied: toFils(raw.totals.unapplied),
        total: toFils(raw.totals.total),
      },
    };
  },

  async jobCosting(): Promise<JobCostingRow[]> {
    return (await get<ApiJobRow[]>(`${BASE}/reports/job-costing`)).map(toJobRow);
  },

  /** One job's summary and every revenue / cost line behind it. */
  async jobDetail(jobId: string): Promise<JobCostingDetail> {
    const raw = await get<{ job: ApiJobRow; lines: Array<Omit<JobCostingLine, 'amount'> & { amount: string }> }>(`${BASE}/reports/job-costing/${jobId}`);
    type Raw = { qty?: string | null; unitCost?: string | null; billRate?: string | null };
    return {
      job: toJobRow(raw.job),
      lines: raw.lines.map((l) => {
        const r = l as typeof l & Raw;
        return nullToUndefined({
          ...l, amount: toFils(l.amount),
          qty: r.qty == null ? undefined : toQty(r.qty), unitCost: optFils(r.unitCost), billRate: optFils(r.billRate),
        }) as JobCostingLine;
      }),
    };
  },

  /** Expense lines tagged to an employee or a vehicle in the period. */
  async expenseTags(p: { from: string; to: string }): Promise<ExpenseTagLine[]> {
    const rows = await get<Array<Omit<ExpenseTagLine, 'amount'> & { amount: string }>>(`${BASE}/reports/employee-vehicle-expenses`, p);
    return rows.map((r) => nullToUndefined({ ...r, amount: toFils(r.amount) }) as ExpenseTagLine);
  },

  /** One item's purchases (vendors) and sales (customers) in the period. */
  async itemActivity(itemId: string, p: { from: string; to: string }): Promise<ItemActivity> {
    type ApiRow = Omit<ItemActivityRow, 'qty' | 'rate' | 'amount' | 'cost'> & { qty: string; rate: string; amount: string; cost: string | null };
    type Money = 'purchasedQty' | 'purchasedAmount' | 'avgCost' | 'soldQty' | 'soldAmount' | 'avgPrice' | 'cost' | 'margin';
    const raw = await get<Omit<ItemActivity, 'purchases' | 'sales' | Money> & Record<Money, string | null> & { purchases: ApiRow[]; sales: ApiRow[] }>(
      `${BASE}/reports/items/${itemId}`, p);
    const row = (r: ApiRow): ItemActivityRow => ({ ...r, qty: toQty(r.qty), rate: toFils(r.rate), amount: toFils(r.amount), cost: optFils(r.cost) });
    return {
      ...raw, purchases: raw.purchases.map(row), sales: raw.sales.map(row),
      purchasedQty: toQty(raw.purchasedQty), purchasedAmount: toFils(raw.purchasedAmount), avgCost: optFils(raw.avgCost),
      soldQty: toQty(raw.soldQty), soldAmount: toFils(raw.soldAmount), avgPrice: optFils(raw.avgPrice),
      cost: optFils(raw.cost), margin: optFils(raw.margin),
    };
  },

  async stock(p: { from: string; to: string }): Promise<StockReportRow[]> {
    const rows = await get<Array<Omit<StockReportRow, 'opening' | 'received' | 'issued' | 'closing' | 'avgCost' | 'value'> & Record<'opening' | 'received' | 'issued' | 'closing' | 'avgCost' | 'value', string>>>(`${BASE}/reports/stock`, p);
    return rows.map((r) => ({
      ...r,
      opening: toQty(r.opening) as Qty,
      received: toQty(r.received) as Qty,
      issued: toQty(r.issued) as Qty,
      closing: toQty(r.closing) as Qty,
      avgCost: toFils(r.avgCost),
      value: toFils(r.value),
    }));
  },

  async analysis(p: { side: 'sales' | 'purchases'; by: 'party' | 'item'; from: string; to: string }): Promise<AnalysisRow[]> {
    const rows = await get<Array<{ key: string; label: string; sub?: string | null; qty?: string | null; amount: string; cost?: string | null; margin?: string | null; count: number }>>(`${BASE}/reports/analysis`, p);
    return rows.map((r) =>
      nullToUndefined({
        key: r.key,
        label: r.label,
        sub: r.sub,
        qty: r.qty == null ? undefined : toQty(r.qty),
        amount: toFils(r.amount),
        cost: optFils(r.cost),
        margin: optFils(r.margin),
        count: r.count,
      }) as AnalysisRow
    );
  },
};

// ── Dashboard ────────────────────────────────────────────────────────────────

interface ApiOpenDoc {
  id: string;
  number: string;
  date: string;
  dueDate: string;
  total: string;
  paid: string;
  balance: string;
  daysOverdue: number;
  party: string;
}

const toOpenDoc = (d: ApiOpenDoc) => ({ ...d, total: toFils(d.total), paid: toFils(d.paid), balance: toFils(d.balance) });

export const dashboardAccountsService = {
  async get(): Promise<AccountsDashboard> {
    const raw = await get<Record<'cashAndBank' | 'receivables' | 'receivablesOverdue' | 'payables' | 'payablesDueSoon' | 'stockValue' | 'monthSales' | 'monthPurchases' | 'monthGrossProfit' | 'monthNetProfit', string> & {
      trend: AccountsDashboard['trend'];
      overdueInvoices: ApiOpenDoc[];
      billsDueSoon: ApiOpenDoc[];
      topDebtors: Array<{ id: string; name: string; balance: string }>;
    }>(`${BASE}/dashboard`);
    const money = (v: string): Fils => toFils(v);
    return {
      cashAndBank: money(raw.cashAndBank),
      receivables: money(raw.receivables),
      receivablesOverdue: money(raw.receivablesOverdue),
      payables: money(raw.payables),
      payablesDueSoon: money(raw.payablesDueSoon),
      stockValue: money(raw.stockValue),
      monthSales: money(raw.monthSales),
      monthPurchases: money(raw.monthPurchases),
      monthGrossProfit: money(raw.monthGrossProfit),
      monthNetProfit: money(raw.monthNetProfit),
      trend: raw.trend,
      overdueInvoices: raw.overdueInvoices.map(toOpenDoc),
      billsDueSoon: raw.billsDueSoon.map(toOpenDoc),
      topDebtors: raw.topDebtors.map((d) => ({ ...d, balance: money(d.balance) })),
    };
  },
};
