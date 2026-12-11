import type {
  Account,
  ContraInput,
  DocType,
  JournalLine,
  JournalVoucherInput,
  MoneyInOutInput,
  Voucher,
  VoucherKind,
} from '@/types/accounts';
import { formatKwd, sumFils, type Fils } from '@/lib/money';
import { sleep } from '@/lib/utils';
import { todayISO } from '@/utils/date';
import { logActivity } from '../activityLog.service';
import { assertFeatureEnabled } from '../module.service';
import { accountById, assertOpenPeriod, newId, nextNumber, post, reverseEntries, systemAccount } from './engine';
import { actorName, readState, transact, type AccountsState } from './store';

/**
 * Banking and vouchers: bank and cash accounts, money in / out that is not a customer receipt or
 * vendor payment, contra transfers, journal vouchers and bank reconciliation.
 * Rules are listed in docs/ACCOUNTS_API.md § 8.
 */

function audit(action: string, target: string, details = '') {
  logActivity({ action, module: 'Accounts', target, details });
}

const isMoney = (a: Account) => !!(a.isBank || a.isCash);

/** Control accounts move only through their documents (invoices, bills, stock), never by hand. */
const DOCUMENT_ONLY = ['RECEIVABLES', 'PAYABLES', 'INVENTORY'];

function postable(s: AccountsState, id: string, label: string): Account {
  const a = accountById(s, id);
  if (a.isGroup) throw new Error(`${label}: "${a.name}" is a group; choose one of its accounts`);
  if (a.status !== 'ACTIVE') throw new Error(`${label}: "${a.name}" is inactive`);
  return a;
}

function assertNotDocumentOnly(a: Account, label: string) {
  if (a.systemKey && DOCUMENT_ONLY.includes(a.systemKey)) {
    throw new Error(`${label}: "${a.name}" changes only through invoices, bills, receipts, payments and stock documents`);
  }
}

function findVoucher(s: AccountsState, id: string): Voucher {
  const v = s.vouchers.find((x) => x.id === id);
  if (!v) throw new Error('Voucher not found');
  return v;
}

function docTypeFor(kind: VoucherKind, money?: Account): DocType {
  if (kind === 'JOURNAL') return 'JOURNAL';
  if (kind === 'CONTRA') return 'CONTRA';
  if (kind === 'MONEY_IN') return money?.isCash ? 'CASH_RECEIPT' : 'BANK_RECEIPT';
  return money?.isCash ? 'CASH_PAYMENT' : 'BANK_PAYMENT';
}

function saveVoucher(
  s: AccountsState,
  v: Omit<Voucher, 'id' | 'number' | 'status' | 'createdAt' | 'createdBy' | 'total'>,
  docType: DocType
): Voucher {
  assertOpenPeriod(s, v.date);
  const voucher: Voucher = {
    ...v,
    id: newId(s, 'vc'),
    number: nextNumber(s, docType),
    total: sumFils(v.lines.map((l) => l.debit)),
    status: 'POSTED',
    createdAt: new Date().toISOString(),
    createdBy: actorName(),
  };
  post(s, { date: voucher.date, docType, sourceId: voucher.id, number: voucher.number, narration: voucher.narration, createdBy: voucher.createdBy, lines: voucher.lines });
  s.vouchers.push(voucher);
  audit('CREATED', `Voucher ${voucher.number}`, `${voucher.narration}, ${formatKwd(voucher.total)}`);
  return voucher;
}

/** Bank lines already ticked on a statement cannot be undone without un-reconciling first. */
function assertNotReconciled(s: AccountsState, sourceId: string) {
  for (const e of s.entries) {
    if (e.sourceId !== sourceId || e.reversalOf) continue;
    if (e.clearedOn && Object.keys(e.clearedOn).length) {
      throw new Error('This is reconciled with a bank statement. Un-reconcile it first.');
    }
  }
}

export const voucherService = {
  async list(params?: { kind?: VoucherKind; accountId?: string; from?: string; to?: string; search?: string }): Promise<Voucher[]> {
    await sleep(180);
    const q = params?.search?.trim().toLowerCase();
    return readState()
      .vouchers.filter(
        (v) =>
          (!params?.kind || v.kind === params.kind) &&
          (!params?.accountId || v.accountId === params.accountId || v.counterAccountId === params.accountId) &&
          (!params?.from || v.date >= params.from) &&
          (!params?.to || v.date <= params.to) &&
          (!q || v.number.toLowerCase().includes(q) || v.narration.toLowerCase().includes(q) || (v.reference ?? '').toLowerCase().includes(q))
      )
      .sort((a, b) => b.date.localeCompare(a.date) || b.number.localeCompare(a.number));
  },

  async get(id: string): Promise<Voucher> {
    await sleep(120);
    return findVoucher(readState(), id);
  },

  /**
   * Money in:  Dr Cash/Bank  / Cr <counter account>
   * Money out: Dr <counter account> / Cr Cash/Bank
   */
  async moneyInOut(input: MoneyInOutInput): Promise<Voucher> {
    assertFeatureEnabled('accounts.banking');
    await sleep(300);
    return transact((s) => {
      const money = postable(s, input.accountId, 'Account');
      if (!isMoney(money)) throw new Error('Choose a cash or bank account');
      const counter = postable(s, input.counterAccountId, 'Other account');
      if (isMoney(counter)) throw new Error('For a move between cash and bank accounts, use a transfer');
      assertNotDocumentOnly(counter, 'Other account');
      if (!(input.amount > 0)) throw new Error('Amount must be more than zero');
      const narration = input.narration.trim();
      if (narration.length < 3) throw new Error('Describe what the money is for');
      const moneyLine: JournalLine = input.kind === 'MONEY_IN'
        ? { accountId: money.id, debit: input.amount, credit: 0 }
        : { accountId: money.id, debit: 0, credit: input.amount };
      const counterLine: JournalLine = input.kind === 'MONEY_IN'
        ? { accountId: counter.id, debit: 0, credit: input.amount, jobId: input.jobId }
        : { accountId: counter.id, debit: input.amount, credit: 0, jobId: input.jobId };
      return saveVoucher(s, {
        kind: input.kind, date: input.date, narration, reference: input.reference?.trim() || undefined,
        accountId: money.id, counterAccountId: counter.id, jobId: input.jobId || undefined,
        lines: input.kind === 'MONEY_IN' ? [moneyLine, counterLine] : [counterLine, moneyLine],
      }, docTypeFor(input.kind, money));
    });
  },

  /** Contra: Dr <to> / Cr <from>, both cash or bank (deposit cash, withdraw, move between banks). */
  async contra(input: ContraInput): Promise<Voucher> {
    assertFeatureEnabled('accounts.banking');
    await sleep(300);
    return transact((s) => {
      const from = postable(s, input.fromAccountId, 'From');
      const to = postable(s, input.toAccountId, 'To');
      if (!isMoney(from) || !isMoney(to)) throw new Error('A transfer is between cash and bank accounts');
      if (from.id === to.id) throw new Error('Choose two different accounts');
      if (!(input.amount > 0)) throw new Error('Amount must be more than zero');
      const narration = input.narration?.trim() || `Transfer from ${from.name} to ${to.name}`;
      return saveVoucher(s, {
        kind: 'CONTRA', date: input.date, narration, reference: input.reference?.trim() || undefined,
        accountId: from.id, counterAccountId: to.id,
        lines: [
          { accountId: to.id, debit: input.amount, credit: 0 },
          { accountId: from.id, debit: 0, credit: input.amount },
        ],
      }, 'CONTRA');
    });
  },

  /** Journal voucher: any balanced set of lines, except accounts that only documents may move. */
  async journal(input: JournalVoucherInput): Promise<Voucher> {
    assertFeatureEnabled('accounts.accounting');
    await sleep(300);
    return transact((s) => {
      const narration = input.narration.trim();
      if (narration.length < 3) throw new Error('Add a narration explaining the entry');
      const lines = input.lines.filter((l) => l.debit || l.credit);
      if (lines.length < 2) throw new Error('A journal needs at least two lines');
      lines.forEach((l, i) => {
        const a = postable(s, l.accountId, `Line ${i + 1}`);
        assertNotDocumentOnly(a, `Line ${i + 1}`);
        if (l.jobId && !s.jobs.some((j) => j.id === l.jobId)) throw new Error(`Line ${i + 1}: job not found`);
      });
      const dr = sumFils(lines.map((l) => l.debit));
      const cr = sumFils(lines.map((l) => l.credit));
      if (dr !== cr) throw new Error(`Debits ${formatKwd(dr)} and credits ${formatKwd(cr)} must be equal`);
      return saveVoucher(s, {
        kind: 'JOURNAL', date: input.date, narration, reference: input.reference?.trim() || undefined,
        lines: lines.map((l) => ({ accountId: l.accountId, debit: l.debit, credit: l.credit, jobId: l.jobId || undefined, memo: l.memo?.trim() || undefined })),
      }, 'JOURNAL');
    });
  },

  async cancel(id: string, reason: string): Promise<Voucher> {
    await sleep(300);
    return transact((s) => {
      const v = findVoucher(s, id);
      assertFeatureEnabled(v.kind === 'JOURNAL' ? 'accounts.accounting' : 'accounts.banking');
      if (v.status !== 'POSTED') throw new Error('Only posted vouchers can be cancelled');
      if (reason.trim().length < 3) throw new Error('Give a reason for cancelling');
      assertNotReconciled(s, v.id);
      reverseEntries(s, v.id, v.number, actorName());
      v.status = 'CANCELLED';
      v.cancelledAt = new Date().toISOString();
      v.cancelReason = reason.trim();
      audit('CANCELLED', `Voucher ${v.number}`, reason.trim());
      return v;
    });
  },
};

// ── Bank and cash accounts ───────────────────────────────────────────────────

export interface MoneyAccountView {
  account: Account;
  balance: Fils;
  /** Lines not yet ticked on a statement (banks only). */
  uncleared: number;
  lastReconciledOn?: string;
}

export interface BankAccountInput {
  code: string;
  name: string;
  bankName: string;
  accountNumber: string;
  iban?: string;
  openingBalance: Fils;
}

export const bankingService = {
  async accounts(): Promise<MoneyAccountView[]> {
    assertFeatureEnabled('accounts.banking');
    await sleep(180);
    const s = readState();
    return s.accounts
      .filter((a) => !a.isGroup && isMoney(a))
      .sort((a, b) => a.code.localeCompare(b.code))
      .map((account) => {
        let balance = 0;
        let uncleared = 0;
        let last: string | undefined;
        for (const l of bankLines(s, account.id)) {
          balance += l.debit - l.credit;
          if (!l.clearedOn) uncleared += 1;
          else if (!last || l.clearedOn > last) last = l.clearedOn;
        }
        return { account, balance, uncleared: account.isBank ? uncleared : 0, lastReconciledOn: last };
      });
  },

  /** Adds a bank account under the bank group, with its balance at cut-over. */
  async createBankAccount(input: BankAccountInput): Promise<Account> {
    assertFeatureEnabled('accounts.banking');
    await sleep(300);
    return transact((s) => {
      const code = input.code.trim();
      if (!code || s.accounts.some((a) => a.code.toLowerCase() === code.toLowerCase())) throw new Error(`Account code "${code}" is already in use`);
      if (input.name.trim().length < 2) throw new Error('Account name is required');
      if (!input.bankName.trim() || !input.accountNumber.trim()) throw new Error('Bank name and account number are required');
      const existing = s.accounts.find((a) => a.isBank);
      const parentId = existing?.parentId;
      const account: Account = {
        id: newId(s, 'acc'),
        code,
        name: input.name.trim(),
        type: 'ASSET',
        parentId,
        isGroup: false,
        isBank: true,
        bankDetails: { bankName: input.bankName.trim(), accountNumber: input.accountNumber.trim(), iban: input.iban?.trim() || undefined },
        status: 'ACTIVE',
      };
      s.accounts.push(account);
      if (input.openingBalance) {
        const date = s.entries.find((e) => e.docType === 'OPENING')?.date ?? todayISO();
        const amount = Math.abs(input.openingBalance);
        const positive = input.openingBalance > 0;
        post(s, {
          date, docType: 'OPENING', sourceId: `opening-${account.id}`, number: 'OPENING', narration: `Opening balance: ${account.name}`, createdBy: actorName(),
          lines: [
            { accountId: account.id, debit: positive ? amount : 0, credit: positive ? 0 : amount },
            { accountId: systemAccount(s, 'OPENING_EQUITY').id, debit: positive ? 0 : amount, credit: positive ? amount : 0 },
          ],
        });
      }
      audit('CREATED', `Bank account ${account.code} ${account.name}`);
      return account;
    });
  },
};

// ── Reconciliation ───────────────────────────────────────────────────────────

export interface BankLine {
  entryId: string;
  date: string;
  number: string;
  docType: DocType;
  sourceId: string;
  narration: string;
  /** Money in (debit to the bank) and out (credit). */
  debit: Fils;
  credit: Fils;
  clearedOn?: string;
}

/** Every posting on a cash or bank account, one line per entry. Opening balances count as cleared. */
function bankLines(s: AccountsState, accountId: string): BankLine[] {
  const out: BankLine[] = [];
  for (const e of s.entries) {
    const mine = e.lines.filter((l) => l.accountId === accountId);
    if (!mine.length) continue;
    out.push({
      entryId: e.id,
      date: e.date,
      number: e.number,
      docType: e.docType,
      sourceId: e.sourceId,
      narration: e.narration,
      debit: sumFils(mine.map((l) => l.debit)),
      credit: sumFils(mine.map((l) => l.credit)),
      clearedOn: e.clearedOn?.[accountId] ?? (e.docType === 'OPENING' ? e.date : undefined),
    });
  }
  return out.sort((a, b) => a.date.localeCompare(b.date) || a.number.localeCompare(b.number));
}

export interface ReconciliationView {
  account: Account;
  statementDate: string;
  bookBalance: Fils;
  /** Sum of every line cleared on or before the statement date. */
  clearedBalance: Fils;
  /** Uncleared lines up to the statement date, plus lines cleared on this statement (so they can be unticked). */
  lines: BankLine[];
}

export const reconciliationService = {
  async get(accountId: string, statementDate: string): Promise<ReconciliationView> {
    assertFeatureEnabled('accounts.banking');
    await sleep(200);
    const s = readState();
    const account = accountById(s, accountId);
    if (!account.isBank) throw new Error('Reconciliation is for bank accounts');
    const all = bankLines(s, accountId).filter((l) => l.date <= statementDate);
    // A cancelled document and its reversal cancel out; hide the pair unless one side is already ticked.
    const reversed = new Set(s.entries.filter((e) => e.reversalOf).flatMap((e) => [e.id, e.reversalOf!]));
    const lines = all.filter((l) => (l.clearedOn ? l.clearedOn === statementDate : !reversed.has(l.entryId)));
    return {
      account,
      statementDate,
      bookBalance: sumFils(all.map((l) => l.debit - l.credit)),
      clearedBalance: sumFils(all.filter((l) => l.clearedOn && l.clearedOn <= statementDate).map((l) => l.debit - l.credit)),
      lines,
    };
  },

  /** Ticks (date) or unticks (null) lines against a statement. */
  async setCleared(accountId: string, entryIds: string[], clearedOn: string | null): Promise<void> {
    assertFeatureEnabled('accounts.banking');
    await sleep(150);
    transact((s) => {
      const account = accountById(s, accountId);
      if (!account.isBank) throw new Error('Reconciliation is for bank accounts');
      for (const id of entryIds) {
        const e = s.entries.find((x) => x.id === id);
        if (!e || !e.lines.some((l) => l.accountId === accountId)) throw new Error('That line is not on this account');
        if (e.docType === 'OPENING') continue;
        if (clearedOn && clearedOn < e.date) throw new Error(`${e.number} is dated after the statement`);
        e.clearedOn = { ...(e.clearedOn ?? {}) };
        if (clearedOn) e.clearedOn[accountId] = clearedOn;
        else delete e.clearedOn[accountId];
      }
    });
  },
};
