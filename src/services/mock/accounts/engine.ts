import type {
  Account,
  DocLine,
  DocLineInput,
  DocType,
  Item,
  JournalEntry,
  JournalLine,
  PaymentStatus,
  SystemAccount,
} from '@/types/accounts';
import { lineAmount, sumFils, valueOf, type Fils, type Qty } from '@/lib/money';
import { formatKwd, formatQty } from '@/lib/money';
import { todayISO } from '@/utils/date';
import type { AccountsState } from './store';

/**
 * The accounting rules every document goes through: numbering, double-entry posting, reversal
 * and weighted-average stock. Pure functions over the company's state; callers run them inside
 * `transact`, so a thrown error rolls everything back.
 */

export function newId(state: AccountsState, prefix: string): string {
  const n = (state.counters[prefix] ?? 0) + 1;
  state.counters[prefix] = n;
  return `${prefix}-${String(n).padStart(5, '0')}`;
}

/** Takes the next number of a series ("INV-00042"). Gapless: only called when a document posts. */
export function nextNumber(state: AccountsState, docType: DocType): string {
  const series = state.series.find((s) => s.docType === docType);
  if (!series) throw new Error(`No number series configured for ${docType}`);
  const number = `${series.prefix}${String(series.nextNumber).padStart(series.padding, '0')}`;
  series.nextNumber += 1;
  return number;
}

export function systemAccount(state: AccountsState, key: SystemAccount): Account {
  const account = state.accounts.find((a) => a.systemKey === key);
  if (!account) throw new Error(`System account ${key} is missing from the chart of accounts`);
  return account;
}

export function accountById(state: AccountsState, id: string): Account {
  const account = state.accounts.find((a) => a.id === id);
  if (!account) throw new Error('Account not found');
  return account;
}

export function assertOpenPeriod(state: AccountsState, date: string): void {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) throw new Error('Enter a valid date');
  if (state.settings.lockDate && date <= state.settings.lockDate) {
    throw new Error(`The books are locked up to ${state.settings.lockDate}. Choose a later date.`);
  }
}

/** Posts a balanced entry. Zero lines are dropped; debits must equal credits. */
export function post(
  state: AccountsState,
  entry: Omit<JournalEntry, 'id' | 'createdAt'>
): JournalEntry {
  assertOpenPeriod(state, entry.date);
  const lines = entry.lines.filter((l) => l.debit !== 0 || l.credit !== 0);
  if (lines.length < 2) throw new Error('A journal entry needs at least two lines');
  for (const l of lines) {
    if (l.debit < 0 || l.credit < 0) throw new Error('Debit and credit amounts cannot be negative');
    if (l.debit && l.credit) throw new Error('A line cannot have both a debit and a credit');
    const account = accountById(state, l.accountId);
    if (account.isGroup) throw new Error(`"${account.name}" is a group; post to one of its accounts`);
  }
  const dr = sumFils(lines.map((l) => l.debit));
  const cr = sumFils(lines.map((l) => l.credit));
  if (dr !== cr) {
    throw new Error(`Entry does not balance: debits ${formatKwd(dr)} vs credits ${formatKwd(cr)}`);
  }
  const saved: JournalEntry = { ...entry, lines, id: newId(state, 'je'), createdAt: new Date().toISOString() };
  state.entries.push(saved);
  return saved;
}

/** Cancels a document's postings with an equal and opposite entry dated today. */
export function reverseEntries(state: AccountsState, sourceId: string, number: string, by: string): void {
  const originals = state.entries.filter((e) => e.sourceId === sourceId && !e.reversalOf);
  for (const original of originals) {
    if (state.entries.some((e) => e.reversalOf === original.id)) continue;
    post(state, {
      date: maxDate(todayISO(), original.date),
      docType: original.docType,
      sourceId,
      number,
      narration: `Cancelled: ${original.narration}`,
      reversalOf: original.id,
      createdBy: by,
      lines: original.lines.map((l) => ({ ...l, debit: l.credit, credit: l.debit })),
    });
  }
}

function maxDate(a: string, b: string): string {
  return a > b ? a : b;
}

// ── Stock (weighted average) ─────────────────────────────────────────────────

export function itemById(state: AccountsState, id: string): Item {
  const item = state.items.find((i) => i.id === id);
  if (!item) throw new Error('Item not found');
  return item;
}

interface MovementMeta {
  date: string;
  docType: DocType;
  sourceId: string;
  number: string;
  partyName?: string;
}

/** Receives stock at a unit cost and re-averages the item's cost. */
export function stockIn(state: AccountsState, item: Item, qty: Qty, unitCost: Fils, meta: MovementMeta): void {
  if (item.kind !== 'STOCK' || qty <= 0) return;
  const oldValue = valueOf(item.stockQty, item.avgCost);
  const newQty = item.stockQty + qty;
  item.avgCost = newQty > 0 ? Math.round(((oldValue + valueOf(qty, unitCost)) * 1000) / newQty) : unitCost;
  item.stockQty = newQty;
  record(state, item, qty, unitCost, meta);
}

/** Issues stock at the current average cost and returns that cost per unit. */
export function stockOut(state: AccountsState, item: Item, qty: Qty, meta: MovementMeta): Fils {
  if (item.kind !== 'STOCK' || qty <= 0) return item.kind === 'STOCK' ? item.avgCost : item.purchasePrice;
  if (!state.settings.allowNegativeStock && item.stockQty < qty) {
    throw new Error(
      `Not enough stock of ${item.code} (${item.nameEn}): ${formatQty(item.stockQty)} ${item.uom} available, ${formatQty(qty)} needed`
    );
  }
  const unitCost = item.avgCost;
  item.stockQty -= qty;
  record(state, item, -qty, unitCost, meta);
  return unitCost;
}

/** Takes stock back out at a specific cost (cancelling a receipt of goods). */
export function stockOutAtCost(state: AccountsState, item: Item, qty: Qty, unitCost: Fils, meta: MovementMeta): void {
  if (item.kind !== 'STOCK' || qty <= 0) return;
  if (!state.settings.allowNegativeStock && item.stockQty < qty) {
    throw new Error(`Not enough stock of ${item.code} to reverse this document`);
  }
  const remainingValue = valueOf(item.stockQty, item.avgCost) - valueOf(qty, unitCost);
  item.stockQty -= qty;
  item.avgCost = item.stockQty > 0 ? Math.max(0, Math.round((remainingValue * 1000) / item.stockQty)) : item.avgCost;
  record(state, item, -qty, unitCost, meta);
}

function record(state: AccountsState, item: Item, qty: Qty, unitCost: Fils, meta: MovementMeta): void {
  state.movements.push({
    id: newId(state, 'mv'),
    itemId: item.id,
    qty,
    unitCost,
    balanceQty: item.stockQty,
    createdAt: new Date().toISOString(),
    ...meta,
  });
}

// ── Lines ────────────────────────────────────────────────────────────────────

/** Validates line inputs and snapshots item code, names and unit onto each line. */
export function buildLines(state: AccountsState, inputs: DocLineInput[]): DocLine[] {
  if (inputs.length === 0) throw new Error('Add at least one line');
  return inputs.map((input, i) => {
    const item = itemById(state, input.itemId);
    if (item.status !== 'ACTIVE') throw new Error(`${item.code} is inactive`);
    if (!(input.qty > 0)) throw new Error(`Line ${i + 1}: quantity must be more than zero`);
    if (input.rate < 0) throw new Error(`Line ${i + 1}: rate cannot be negative`);
    return {
      id: `ln-${i + 1}`,
      itemId: item.id,
      itemCode: item.code,
      nameEn: item.nameEn,
      nameAr: item.nameAr,
      uom: item.uom,
      qty: input.qty,
      rate: input.rate,
      amount: lineAmount(input.qty, input.rate),
    };
  });
}

export function linesTotal(lines: DocLine[]): Fils {
  return sumFils(lines.map((l) => l.amount));
}

// ── Payment status ───────────────────────────────────────────────────────────

export function paymentStatus(total: Fils, paid: Fils, dueDate: string): PaymentStatus {
  if (paid >= total) return 'PAID';
  if (dueDate < todayISO()) return 'OVERDUE';
  return paid > 0 ? 'PARTIAL' : 'UNPAID';
}

export function daysBetween(from: string, to: string): number {
  return Math.round((Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)) / 86_400_000);
}

export function addDays(date: string, days: number): string {
  const d = new Date(`${date}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

/** Sum of a party's postings on a control account (receivables or payables), debit minus credit. */
export function partyBalance(
  state: AccountsState,
  accountId: string,
  match: (line: JournalLine) => boolean,
  asOf?: string
): Fils {
  let balance = 0;
  for (const e of state.entries) {
    if (asOf && e.date > asOf) continue;
    for (const l of e.lines) {
      if (l.accountId === accountId && match(l)) balance += l.debit - l.credit;
    }
  }
  return balance;
}
