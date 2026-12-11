import type { Account, ContraInput, DocType, JournalLine, JournalVoucherInput, MoneyInOutInput, Voucher, VoucherKind } from '@/types/accounts';
import type { Fils } from '@/lib/money';
import { get, post, put } from '../http';
import { fromFils, nullToUndefined, toFils, unwrap } from './convert';
import type { BankAccountInput, BankLine, MoneyAccountView, ReconciliationView } from '../../mock/accounts';

/** Banking, vouchers and reconciliation over HTTP: same signatures as services/mock/accounts/banking.service.ts. */

const BASE = '/accounts';

interface ApiAccount extends Omit<Account, 'bankDetails'> {
  bankDetails?: { bankName: string; accountNumber: string; iban?: string | null } | null;
}

const toAccount = (row: ApiAccount): Account => {
  const account = nullToUndefined(row) as ApiAccount;
  return { ...account, bankDetails: account.bankDetails ? (nullToUndefined(account.bankDetails) as Account['bankDetails']) : undefined } as Account;
};

interface ApiJournalLine {
  accountId: string;
  debit: string;
  credit: string;
  customerId?: string | null;
  vendorId?: string | null;
  jobId?: string | null;
  memo?: string | null;
}

interface ApiVoucher extends Omit<Voucher, 'lines' | 'total'> {
  lines: ApiJournalLine[];
  total: string;
}

const toLine = (l: ApiJournalLine): JournalLine => nullToUndefined({ ...l, debit: toFils(l.debit), credit: toFils(l.credit) }) as unknown as JournalLine;

const toVoucher = (row: ApiVoucher): Voucher => nullToUndefined({ ...row, lines: row.lines.map(toLine), total: toFils(row.total) }) as unknown as Voucher;

export const voucherService = {
  async list(params?: { kind?: VoucherKind; accountId?: string; from?: string; to?: string; search?: string }): Promise<Voucher[]> {
    return unwrap(await get<ApiVoucher[]>(`${BASE}/vouchers`, params)).map(toVoucher);
  },

  async get(id: string): Promise<Voucher> {
    return toVoucher(await get<ApiVoucher>(`${BASE}/vouchers/${id}`));
  },

  async moneyInOut(input: MoneyInOutInput): Promise<Voucher> {
    return toVoucher(await post<ApiVoucher>(`${BASE}/vouchers/money`, { ...input, amount: fromFils(input.amount) }));
  },

  async contra(input: ContraInput): Promise<Voucher> {
    return toVoucher(await post<ApiVoucher>(`${BASE}/vouchers/contra`, { ...input, amount: fromFils(input.amount) }));
  },

  async journal(input: JournalVoucherInput): Promise<Voucher> {
    const lines = input.lines.map((l) => ({ ...l, debit: fromFils(l.debit), credit: fromFils(l.credit) }));
    return toVoucher(await post<ApiVoucher>(`${BASE}/vouchers/journal`, { ...input, lines }));
  },

  async cancel(id: string, reason: string): Promise<Voucher> {
    return toVoucher(await post<ApiVoucher>(`${BASE}/vouchers/${id}/cancel`, { reason }));
  },
};

// ── Bank and cash accounts ───────────────────────────────────────────────────

interface ApiMoneyAccount {
  account: ApiAccount;
  balance: string;
  uncleared: number;
  lastReconciledOn?: string | null;
}

export const bankingService = {
  async accounts(): Promise<MoneyAccountView[]> {
    const rows = unwrap(await get<ApiMoneyAccount[]>(`${BASE}/bank-accounts`));
    return rows.map((r) => ({
      account: toAccount(r.account),
      balance: toFils(r.balance),
      uncleared: r.uncleared,
      lastReconciledOn: r.lastReconciledOn ?? undefined,
    }));
  },

  async createBankAccount(input: BankAccountInput): Promise<Account> {
    return toAccount(await post<ApiAccount>(`${BASE}/bank-accounts`, { ...input, openingBalance: fromFils(input.openingBalance) }));
  },
};

// ── Reconciliation ───────────────────────────────────────────────────────────

interface ApiBankLine {
  entryId: string;
  date: string;
  number: string;
  docType: DocType;
  sourceId: string;
  narration: string;
  debit: string;
  credit: string;
  clearedOn?: string | null;
}

interface ApiReconciliation {
  account: ApiAccount;
  statementDate: string;
  bookBalance: string;
  clearedBalance: string;
  lines: ApiBankLine[];
}

const toBankLine = (l: ApiBankLine): BankLine => nullToUndefined({ ...l, debit: toFils(l.debit), credit: toFils(l.credit) }) as unknown as BankLine;

export const reconciliationService = {
  async get(accountId: string, statementDate: string): Promise<ReconciliationView> {
    const r = await get<ApiReconciliation>(`${BASE}/bank-accounts/${accountId}/reconciliation`, { statementDate });
    return {
      account: toAccount(r.account),
      statementDate: r.statementDate,
      bookBalance: toFils(r.bookBalance) as Fils,
      clearedBalance: toFils(r.clearedBalance) as Fils,
      lines: r.lines.map(toBankLine),
    };
  },

  /** Ticks (date) or unticks (null) lines against a statement. */
  async setCleared(accountId: string, entryIds: string[], clearedOn: string | null): Promise<void> {
    await put(`${BASE}/bank-accounts/${accountId}/reconciliation/lines`, { entryIds, clearedOn });
  },
};
