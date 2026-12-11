import type { Account, DocType, JournalEntry, LedgerRow, StockMovement, TrialBalanceRow } from '@/types/accounts';
import type { Fils } from '@/lib/money';
import { get } from '../http';
import { nullToUndefined, toFils, toQty } from './convert';

/** Read-side of the ledger over HTTP: same signatures as services/mock/accounts/ledger.service.ts. */

const BASE = '/accounts';

interface ApiEntry {
  id: string;
  date: string;
  docType: DocType;
  sourceId: string;
  number: string;
  narration: string;
  lines: Array<{ accountId: string; debit: string; credit: string; customerId?: string | null; vendorId?: string | null; jobId?: string | null; memo?: string | null }>;
  reversalOf?: string | null;
  clearedOn?: Record<string, string> | null;
  createdAt?: string | null;
  createdBy?: string | null;
}

const toEntry = (row: ApiEntry): JournalEntry =>
  nullToUndefined({
    ...row,
    lines: row.lines.map((l) => nullToUndefined({ ...l, debit: toFils(l.debit), credit: toFils(l.credit) })),
    createdAt: row.createdAt ?? '',
    createdBy: row.createdBy ?? '',
  }) as unknown as JournalEntry;

interface ApiMovement {
  id: string;
  itemId: string;
  date: string;
  docType: DocType;
  sourceId: string;
  number: string;
  qty: string;
  unitCost?: string | null;
  balanceQty: string;
  partyName?: string | null;
  createdAt?: string | null;
}

export const ledgerService = {
  async entries(params?: { from?: string; to?: string; docType?: string; search?: string }): Promise<JournalEntry[]> {
    return (await get<ApiEntry[]>(`${BASE}/ledger/entries`, params)).map(toEntry);
  },

  async trialBalance(params: { from?: string; to: string }): Promise<{ rows: TrialBalanceRow[]; totalDebit: Fils; totalCredit: Fils }> {
    const raw = await get<{ rows: Array<{ account: Account; debit: string; credit: string }>; totalDebit: string; totalCredit: string }>(`${BASE}/ledger/trial-balance`, params);
    return {
      rows: raw.rows.map((r) => ({ account: nullToUndefined(r.account), debit: toFils(r.debit), credit: toFils(r.credit) })),
      totalDebit: toFils(raw.totalDebit),
      totalCredit: toFils(raw.totalCredit),
    };
  },

  async accountLedger(params: { accountId?: string; customerId?: string; vendorId?: string; from?: string; to?: string }): Promise<{ opening: Fils; rows: LedgerRow[]; closing: Fils }> {
    const raw = await get<{ opening: string; rows: Array<Omit<LedgerRow, 'debit' | 'credit' | 'balance'> & { debit: string; credit: string; balance: string }>; closing: string }>(`${BASE}/ledger/account`, params);
    return {
      opening: toFils(raw.opening),
      rows: raw.rows.map((r) => ({ ...r, debit: toFils(r.debit), credit: toFils(r.credit), balance: toFils(r.balance) })),
      closing: toFils(raw.closing),
    };
  },

  async itemLedger(itemId: string): Promise<StockMovement[]> {
    const rows = await get<ApiMovement[]>(`${BASE}/items/${itemId}/ledger`);
    return rows.map(
      (r) => nullToUndefined({ ...r, qty: toQty(r.qty), unitCost: toFils(r.unitCost), balanceQty: toQty(r.balanceQty), createdAt: r.createdAt ?? '' }) as unknown as StockMovement
    );
  },
};
