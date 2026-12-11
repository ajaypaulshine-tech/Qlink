import type { JournalEntry, LedgerRow, StockMovement, TrialBalanceRow } from '@/types/accounts';
import type { Fils } from '@/lib/money';
import { sleep } from '@/lib/utils';
import { assertFeatureEnabled } from '../module.service';
import { systemAccount } from './engine';
import { readState } from './store';

/** Read-side of the ledger: journals, trial balance, account and party ledgers, item ledger. */
export const ledgerService = {
  async entries(params?: { from?: string; to?: string; docType?: string; search?: string }): Promise<JournalEntry[]> {
    assertFeatureEnabled('accounts.accounting');
    await sleep(200);
    const q = params?.search?.trim().toLowerCase();
    return readState()
      .entries.filter(
        (e) =>
          (!params?.from || e.date >= params.from) &&
          (!params?.to || e.date <= params.to) &&
          (!params?.docType || e.docType === params.docType) &&
          (!q || e.number.toLowerCase().includes(q) || e.narration.toLowerCase().includes(q))
      )
      .sort((a, b) => b.date.localeCompare(a.date) || b.createdAt.localeCompare(a.createdAt));
  },

  /** Closing debit/credit per account up to `to`; with `from`, income and expense count only that period. */
  async trialBalance(params: { from?: string; to: string }): Promise<{ rows: TrialBalanceRow[]; totalDebit: Fils; totalCredit: Fils }> {
    assertFeatureEnabled('accounts.accounting');
    await sleep(250);
    const s = readState();
    const net = new Map<string, Fils>();
    const typeOf = new Map(s.accounts.map((a) => [a.id, a.type]));
    for (const e of s.entries) {
      if (e.date > params.to) continue;
      for (const l of e.lines) {
        const t = typeOf.get(l.accountId);
        // P&L accounts restart each period; balance sheet accounts carry forward.
        if (params.from && e.date < params.from && (t === 'INCOME' || t === 'EXPENSE')) continue;
        net.set(l.accountId, (net.get(l.accountId) ?? 0) + l.debit - l.credit);
      }
    }
    // Earlier P&L rolls into retained earnings so the trial balance still balances.
    if (params.from) {
      let earlier = 0;
      for (const e of s.entries) {
        if (e.date >= params.from) continue;
        for (const l of e.lines) {
          const t = typeOf.get(l.accountId);
          if (t === 'INCOME' || t === 'EXPENSE') earlier += l.debit - l.credit;
        }
      }
      if (earlier) {
        const re = systemAccount(s, 'RETAINED_EARNINGS').id;
        net.set(re, (net.get(re) ?? 0) + earlier);
      }
    }
    const rows = s.accounts
      .filter((a) => !a.isGroup && (net.get(a.id) ?? 0) !== 0)
      .sort((a, b) => a.code.localeCompare(b.code))
      .map((account) => {
        const n = net.get(account.id) ?? 0;
        return { account, debit: n > 0 ? n : 0, credit: n < 0 ? -n : 0 };
      });
    return {
      rows,
      totalDebit: rows.reduce((t, r) => t + r.debit, 0),
      totalCredit: rows.reduce((t, r) => t + r.credit, 0),
    };
  },

  /** Running ledger of one account, optionally for one customer or vendor (their statement). */
  async accountLedger(params: { accountId?: string; customerId?: string; vendorId?: string; from?: string; to?: string }): Promise<{ opening: Fils; rows: LedgerRow[]; closing: Fils }> {
    await sleep(220);
    const s = readState();
    const accountId =
      params.accountId ??
      (params.customerId ? systemAccount(s, 'RECEIVABLES').id : params.vendorId ? systemAccount(s, 'PAYABLES').id : undefined);
    if (!accountId) throw new Error('Choose an account, customer or vendor');
    const matches = (l: JournalEntry['lines'][number]) =>
      l.accountId === accountId &&
      (!params.customerId || l.customerId === params.customerId) &&
      (!params.vendorId || l.vendorId === params.vendorId);

    const sorted = [...s.entries].sort((a, b) => a.date.localeCompare(b.date) || a.createdAt.localeCompare(b.createdAt));
    let opening = 0;
    const rows: LedgerRow[] = [];
    let balance = 0;
    for (const e of sorted) {
      if (params.to && e.date > params.to) continue;
      for (const l of e.lines.filter(matches)) {
        if (params.from && e.date < params.from) {
          opening += l.debit - l.credit;
          continue;
        }
        if (rows.length === 0) balance = opening;
        balance += l.debit - l.credit;
        rows.push({ date: e.date, number: e.number, docType: e.docType, sourceId: e.sourceId, narration: l.memo ? `${e.narration} · ${l.memo}` : e.narration, debit: l.debit, credit: l.credit, balance });
      }
    }
    return { opening, rows, closing: rows.length ? balance : opening };
  },

  async itemLedger(itemId: string): Promise<StockMovement[]> {
    assertFeatureEnabled('accounts.inventory');
    await sleep(180);
    // Running balance follows document dates, so a back-dated entry lands in the right place.
    let running = 0;
    return readState()
      .movements.filter((m) => m.itemId === itemId)
      .sort((a, b) => a.date.localeCompare(b.date) || a.createdAt.localeCompare(b.createdAt))
      .map((m) => ({ ...m, balanceQty: (running += m.qty) }));
  },
};
