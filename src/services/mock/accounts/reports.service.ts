import type { Account, AccountType, JournalEntry, OpenDocument } from '@/types/accounts';
import { sumFils, valueOf, type Fils, type Qty } from '@/lib/money';
import { sleep } from '@/lib/utils';
import { todayISO } from '@/utils/date';
import { assertFeatureEnabled } from '../module.service';
import { addDays, daysBetween, partyBalance, systemAccount } from './engine';
import { readState, type AccountsState } from './store';
import { openInvoices } from './sales.service';
import { openBills } from './purchases.service';

/**
 * Accounts reports (BR-REP), computed from the ledger and documents. In production these come from
 * the backend, which also renders PDF / Excel; the screens only need the JSON shapes below.
 */

const guard = () => assertFeatureEnabled('accounts.reports');

/** Natural sign per type: assets and expenses are debit balances, the rest credit balances. */
const natural = (type: AccountType, debitMinusCredit: Fils) => (type === 'ASSET' || type === 'EXPENSE' ? debitMinusCredit : -debitMinusCredit);

function netByAccount(s: AccountsState, include: (e: JournalEntry) => boolean): Map<string, Fils> {
  const net = new Map<string, Fils>();
  for (const e of s.entries) {
    if (!include(e)) continue;
    for (const l of e.lines) net.set(l.accountId, (net.get(l.accountId) ?? 0) + l.debit - l.credit);
  }
  return net;
}

export interface ReportRow { account: Account; group?: string; amount: Fils }
export interface ReportSection { key: string; label: string; rows: ReportRow[]; total: Fils }

function section(s: AccountsState, net: Map<string, Fils>, key: string, label: string, match: (a: Account) => boolean): ReportSection {
  const parent = (a: Account) => s.accounts.find((g) => g.id === a.parentId);
  const groupName = (a: Account) => parent(a)?.name;
  // Keep each group's accounts together (by group code, then account code).
  const sortKey = (a: Account) => `${parent(a)?.code ?? ''}|${a.code}`;
  const rows = s.accounts
    .filter((a) => !a.isGroup && match(a) && (net.get(a.id) ?? 0) !== 0)
    .sort((a, b) => sortKey(a).localeCompare(sortKey(b)))
    .map((account) => ({ account, group: groupName(account), amount: natural(account.type, net.get(account.id) ?? 0) }));
  return { key, label, rows, total: sumFils(rows.map((r) => r.amount)) };
}

// ── Profit and loss ──────────────────────────────────────────────────────────

export interface ProfitAndLoss {
  from: string;
  to: string;
  revenue: ReportSection;
  costOfSales: ReportSection;
  grossProfit: Fils;
  otherIncome: ReportSection;
  expenses: ReportSection;
  netProfit: Fils;
}

function profitAndLoss(s: AccountsState, from: string, to: string): ProfitAndLoss {
  const net = netByAccount(s, (e) => e.date >= from && e.date <= to);
  const revenue = section(s, net, 'revenue', 'Revenue', (a) => a.type === 'INCOME' && !!a.isTrading);
  const costOfSales = section(s, net, 'cost', 'Cost of sales', (a) => a.type === 'EXPENSE' && !!a.isTrading);
  const otherIncome = section(s, net, 'other', 'Other income', (a) => a.type === 'INCOME' && !a.isTrading);
  const expenses = section(s, net, 'expenses', 'Operating expenses', (a) => a.type === 'EXPENSE' && !a.isTrading);
  const grossProfit = revenue.total - costOfSales.total;
  return { from, to, revenue, costOfSales, grossProfit, otherIncome, expenses, netProfit: grossProfit + otherIncome.total - expenses.total };
}

// ── Balance sheet ────────────────────────────────────────────────────────────

export interface BalanceSheet {
  asOf: string;
  assets: ReportSection;
  liabilities: ReportSection;
  equity: ReportSection;
  /** Income minus expenses to date, not yet closed into retained earnings. */
  profitToDate: Fils;
  totalLiabilitiesAndEquity: Fils;
}

// ── Ageing ───────────────────────────────────────────────────────────────────

export interface AgeingRow {
  partyId: string;
  code: string;
  name: string;
  phone?: string;
  /** Not yet due, then one amount per ageing bucket (past due). */
  current: Fils;
  buckets: Fils[];
  /** Balance not tied to an open document: opening balances, receipts or credits not yet applied. */
  unapplied: Fils;
  total: Fils;
  lastPaymentDate?: string;
}

export interface AgeingReport {
  side: 'customers' | 'vendors';
  asOf: string;
  bucketLabels: string[];
  rows: AgeingRow[];
  totals: { current: Fils; buckets: Fils[]; unapplied: Fils; total: Fils };
}

function bucketLabels(days: number[]): string[] {
  return [...days.map((d, i) => `${i === 0 ? 1 : days[i - 1]! + 1}-${d} days`), `Over ${days[days.length - 1]} days`];
}

function ageing(s: AccountsState, side: 'customers' | 'vendors', asOf: string): AgeingReport {
  const days = [...s.settings.ageingBuckets].sort((a, b) => a - b);
  const isCustomer = side === 'customers';
  const control = systemAccount(s, isCustomer ? 'RECEIVABLES' : 'PAYABLES').id;
  const parties = isCustomer ? s.customers : s.vendors;
  const rows: AgeingRow[] = [];
  for (const p of parties) {
    const raw = partyBalance(s, control, (l) => (isCustomer ? l.customerId === p.id : l.vendorId === p.id), asOf);
    const total = isCustomer ? raw : -raw;
    const open: OpenDocument[] = isCustomer ? openInvoices(s, p.id, asOf) : openBills(s, p.id, asOf);
    if (!total && !open.length) continue;
    const buckets = days.map(() => 0).concat(0);
    let current = 0;
    for (const d of open) {
      const overdue = daysBetween(d.dueDate, asOf);
      if (overdue <= 0) current += d.balance;
      else {
        const idx = days.findIndex((limit) => overdue <= limit);
        buckets[idx === -1 ? days.length : idx]! += d.balance;
      }
    }
    const payments = isCustomer
      ? s.receipts.filter((r) => r.customerId === p.id && r.status === 'POSTED' && r.date <= asOf)
      : s.payments.filter((x) => x.vendorId === p.id && x.status === 'POSTED' && x.date <= asOf);
    rows.push({
      partyId: p.id, code: p.code, name: p.name, phone: p.phone,
      current, buckets,
      unapplied: total - current - sumFils(buckets),
      total,
      lastPaymentDate: payments.map((x) => x.date).sort().pop(),
    });
  }
  rows.sort((a, b) => b.total - a.total);
  return {
    side, asOf, bucketLabels: bucketLabels(days), rows,
    totals: {
      current: sumFils(rows.map((r) => r.current)),
      buckets: days.map((_, i) => sumFils(rows.map((r) => r.buckets[i]!))).concat(sumFils(rows.map((r) => r.buckets[days.length]!))),
      unapplied: sumFils(rows.map((r) => r.unapplied)),
      total: sumFils(rows.map((r) => r.total)),
    },
  };
}

// ── Job costing ──────────────────────────────────────────────────────────────

export interface JobCostingRow {
  jobId: string;
  code: string;
  name: string;
  customerName: string;
  status: string;
  /** Quotations that were not rejected. */
  quoted: Fils;
  revenue: Fils;
  materials: Fils;
  otherCosts: Fils;
  profit: Fils;
}

// ── Stock ────────────────────────────────────────────────────────────────────

export interface StockReportRow {
  itemId: string;
  code: string;
  nameEn: string;
  nameAr: string;
  uom: string;
  opening: Qty;
  received: Qty;
  issued: Qty;
  closing: Qty;
  avgCost: Fils;
  /** Closing quantity at the current average cost. */
  value: Fils;
}

// ── Analysis ─────────────────────────────────────────────────────────────────

export interface AnalysisRow { key: string; label: string; sub?: string; qty?: Qty; amount: Fils; cost?: Fils; margin?: Fils; count: number }

export const reportsService = {
  async profitAndLoss(p: { from: string; to: string }): Promise<ProfitAndLoss> {
    guard();
    await sleep(250);
    return profitAndLoss(readState(), p.from, p.to);
  },

  async balanceSheet(p: { asOf: string }): Promise<BalanceSheet> {
    guard();
    await sleep(250);
    const s = readState();
    const net = netByAccount(s, (e) => e.date <= p.asOf);
    const assets = section(s, net, 'assets', 'Assets', (a) => a.type === 'ASSET');
    const liabilities = section(s, net, 'liabilities', 'Liabilities', (a) => a.type === 'LIABILITY');
    const equity = section(s, net, 'equity', 'Equity', (a) => a.type === 'EQUITY');
    let profitToDate = 0;
    for (const a of s.accounts) {
      if (a.type === 'INCOME' || a.type === 'EXPENSE') profitToDate -= net.get(a.id) ?? 0;
    }
    return { asOf: p.asOf, assets, liabilities, equity, profitToDate, totalLiabilitiesAndEquity: liabilities.total + equity.total + profitToDate };
  },

  async ageing(p: { side: 'customers' | 'vendors'; asOf: string }): Promise<AgeingReport> {
    guard();
    await sleep(250);
    return ageing(readState(), p.side, p.asOf);
  },

  async jobCosting(): Promise<JobCostingRow[]> {
    guard();
    await sleep(250);
    const s = readState();
    const type = new Map(s.accounts.map((a) => [a.id, a]));
    const cogs = systemAccount(s, 'COGS').id;
    return s.jobs.map((job) => {
      let revenue = 0;
      let materials = 0;
      let otherCosts = 0;
      for (const e of s.entries) {
        for (const l of e.lines) {
          if (l.jobId !== job.id) continue;
          const a = type.get(l.accountId);
          if (a?.type === 'INCOME') revenue += l.credit - l.debit;
          else if (a?.type === 'EXPENSE') {
            if (a.id === cogs) materials += l.debit - l.credit;
            else otherCosts += l.debit - l.credit;
          }
        }
      }
      const quoted = sumFils(s.quotations.filter((q) => q.jobId === job.id && q.status !== 'REJECTED').map((q) => q.total));
      return {
        jobId: job.id, code: job.code, name: job.name, status: job.status,
        customerName: s.customers.find((c) => c.id === job.customerId)?.name ?? '',
        quoted, revenue, materials, otherCosts, profit: revenue - materials - otherCosts,
      };
    });
  },

  async stock(p: { from: string; to: string }): Promise<StockReportRow[]> {
    guard();
    await sleep(250);
    const s = readState();
    return s.items
      .filter((i) => i.kind === 'STOCK')
      .sort((a, b) => a.code.localeCompare(b.code))
      .map((item) => {
        let opening = 0;
        let received = 0;
        let issued = 0;
        for (const m of s.movements) {
          if (m.itemId !== item.id || m.date > p.to) continue;
          if (m.date < p.from) opening += m.qty;
          else if (m.qty > 0) received += m.qty;
          else issued -= m.qty;
        }
        const closing = opening + received - issued;
        return {
          itemId: item.id, code: item.code, nameEn: item.nameEn, nameAr: item.nameAr, uom: item.uom,
          opening, received, issued, closing, avgCost: item.avgCost, value: valueOf(closing, item.avgCost),
        };
      });
  },

  /** Sales (invoices less credit notes) or purchases (bills less returns) in a period, by party or item. */
  async analysis(p: { side: 'sales' | 'purchases'; by: 'party' | 'item'; from: string; to: string }): Promise<AnalysisRow[]> {
    guard();
    await sleep(250);
    const s = readState();
    const inRange = (d: { date: string; status: string; opening?: boolean }) => d.status === 'POSTED' && !d.opening && d.date >= p.from && d.date <= p.to;
    const rows = new Map<string, AnalysisRow>();
    const add = (key: string, label: string, sub: string | undefined, sign: 1 | -1, amount: Fils, qty?: Qty, cost?: Fils, countIt = true) => {
      const r = rows.get(key) ?? { key, label, sub, amount: 0, qty: qty === undefined ? undefined : 0, cost: cost === undefined ? undefined : 0, count: 0 };
      r.amount += sign * amount;
      if (qty !== undefined) r.qty = (r.qty ?? 0) + sign * qty;
      if (cost !== undefined) r.cost = (r.cost ?? 0) + sign * cost;
      if (countIt && sign > 0) r.count += 1;
      rows.set(key, r);
    };
    if (p.side === 'sales') {
      const name = (id: string) => s.customers.find((c) => c.id === id);
      for (const [docs, sign] of [[s.invoices.filter(inRange), 1], [s.creditNotes.filter(inRange), -1]] as const) {
        for (const d of docs) {
          if (p.by === 'party') {
            const c = name(d.customerId);
            const cost = sumFils(d.lines.map((l) => valueOf(l.qty, l.unitCost ?? 0)));
            add(d.customerId, c?.name ?? '', c?.code, sign, d.total, undefined, cost);
          } else {
            for (const l of d.lines) add(l.itemId, l.nameEn, l.itemCode, sign, l.amount, l.qty, valueOf(l.qty, l.unitCost ?? 0), false);
          }
        }
      }
      if (p.by === 'item') for (const d of s.invoices.filter(inRange)) for (const id of new Set(d.lines.map((l) => l.itemId))) rows.get(id)!.count += 1;
    } else {
      const name = (id: string) => s.vendors.find((v) => v.id === id);
      for (const [docs, sign] of [[s.bills.filter(inRange), 1], [s.purchaseReturns.filter(inRange), -1]] as const) {
        for (const d of docs) {
          if (p.by === 'party') {
            const v = name(d.vendorId);
            add(d.vendorId, v?.name ?? '', v?.code, sign, d.total);
          } else {
            for (const l of d.lines) add(l.itemId, l.nameEn, l.itemCode, sign, l.amount, l.qty, undefined, false);
          }
        }
      }
      if (p.by === 'item') for (const d of s.bills.filter(inRange)) for (const id of new Set(d.lines.map((l) => l.itemId))) rows.get(id)!.count += 1;
    }
    return [...rows.values()]
      .map((r) => (r.cost !== undefined ? { ...r, margin: r.amount - r.cost } : r))
      .sort((a, b) => b.amount - a.amount);
  },
};

// ── Dashboard ────────────────────────────────────────────────────────────────

export interface AccountsDashboard {
  cashAndBank: Fils;
  receivables: Fils;
  receivablesOverdue: Fils;
  payables: Fils;
  payablesDueSoon: Fils;
  stockValue: Fils;
  monthSales: Fils;
  monthPurchases: Fils;
  monthGrossProfit: Fils;
  monthNetProfit: Fils;
  trend: Array<{ month: string; sales: number; purchases: number; profit: number }>;
  overdueInvoices: Array<OpenDocument & { party: string }>;
  billsDueSoon: Array<OpenDocument & { party: string }>;
  topDebtors: Array<{ id: string; name: string; balance: Fils }>;
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

export const dashboardAccountsService = {
  async get(): Promise<AccountsDashboard> {
    await sleep(250);
    const s = readState();
    const today = todayISO();
    const net = netByAccount(s, (e) => e.date <= today);
    const sumWhere = (match: (a: Account) => boolean) => sumFils(s.accounts.filter((a) => !a.isGroup && match(a)).map((a) => net.get(a.id) ?? 0));

    const monthStart = `${today.slice(0, 7)}-01`;
    const pl = profitAndLoss(s, monthStart, today);
    const inMonth = (d: { date: string; status: string; opening?: boolean }) => d.status === 'POSTED' && !d.opening && d.date >= monthStart && d.date <= today;

    const trend = Array.from({ length: 6 }, (_, i) => {
      const d = new Date(`${monthStart}T00:00:00Z`);
      d.setUTCMonth(d.getUTCMonth() - (5 - i));
      const from = d.toISOString().slice(0, 10);
      const end = new Date(d);
      end.setUTCMonth(end.getUTCMonth() + 1);
      end.setUTCDate(0);
      const to = end.toISOString().slice(0, 10);
      const m = profitAndLoss(s, from, to);
      const purchases = sumFils(s.bills.filter((b) => b.status === 'POSTED' && !b.opening && b.date >= from && b.date <= to).map((b) => b.total));
      return { month: MONTHS[d.getUTCMonth()]!, sales: m.revenue.total / 1000, purchases: purchases / 1000, profit: m.netProfit / 1000 };
    });

    const customerName = (id: string) => s.customers.find((c) => c.id === id)?.name ?? '';
    const vendorName = (id: string) => s.vendors.find((v) => v.id === id)?.name ?? '';
    const invoices = s.invoices.filter((i) => i.status === 'POSTED' && i.total > i.paid);
    const overdue = openInvoices(s).filter((o) => o.daysOverdue > 0);
    const soon = addDays(today, 7);
    const dueSoon = openBills(s).filter((o) => o.dueDate <= soon);
    const receivables = sumWhere((a) => a.systemKey === 'RECEIVABLES');
    const payables = -sumWhere((a) => a.systemKey === 'PAYABLES');

    const debtors = s.customers
      .map((c) => ({ id: c.id, name: c.name, balance: partyBalance(s, systemAccount(s, 'RECEIVABLES').id, (l) => l.customerId === c.id) }))
      .filter((d) => d.balance > 0)
      .sort((a, b) => b.balance - a.balance)
      .slice(0, 5);

    return {
      cashAndBank: sumWhere((a) => !!(a.isBank || a.isCash)),
      receivables,
      receivablesOverdue: sumFils(overdue.map((o) => o.balance)),
      payables,
      payablesDueSoon: sumFils(dueSoon.map((o) => o.balance)),
      stockValue: sumFils(s.items.filter((i) => i.kind === 'STOCK').map((i) => valueOf(i.stockQty, i.avgCost))),
      monthSales: pl.revenue.total,
      monthPurchases: sumFils(s.bills.filter(inMonth).map((b) => b.total)),
      monthGrossProfit: pl.grossProfit,
      monthNetProfit: pl.netProfit,
      trend,
      overdueInvoices: overdue.sort((a, b) => b.daysOverdue - a.daysOverdue).slice(0, 5).map((o) => ({ ...o, party: customerName(invoices.find((i) => i.id === o.id)?.customerId ?? '') })),
      billsDueSoon: dueSoon.slice(0, 5).map((o) => ({ ...o, party: vendorName(s.bills.find((b) => b.id === o.id)?.vendorId ?? '') })),
      topDebtors: debtors,
    };
  },
};
