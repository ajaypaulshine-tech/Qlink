import type { Customer, Item, ItemKind, PurchaseBill, SalesInvoice, Vendor } from '@/types/accounts';
import { formatKwd, sumFils, valueOf, type Fils, type Qty } from '@/lib/money';
import { sleep } from '@/lib/utils';
import { todayISO } from '@/utils/date';
import { logActivity } from '../activityLog.service';
import { assertFeatureEnabled } from '../module.service';
import { newId, post, stockIn, systemAccount } from './engine';
import { actorName, readState, transact, type AccountsState } from './store';

/**
 * Legacy migration (BR-MIG): bring masters and balances over from the old system at cut-over.
 * Every import is validated row by row first, then applied in one transaction (all or nothing).
 */

export type ImportKind = 'customers' | 'vendors' | 'items' | 'open-invoices' | 'open-bills' | 'account-balances';

export interface PartyRow { code: string; name: string; contactPerson?: string; phone?: string; email?: string; paymentTermsDays: number }
export interface ItemRow { code: string; nameEn: string; nameAr: string; kind: ItemKind; uom: string; purchasePrice: Fils; sellingPrice: Fils; openingQty: Qty; openingRate: Fils }
export interface OpenDocRow { partyCode: string; number: string; date: string; dueDate: string; amount: Fils; reference?: string }
export interface BalanceRow { code: string; debit: Fils; credit: Fils }

export type ImportRow = PartyRow | ItemRow | OpenDocRow | BalanceRow;

export interface RowCheck { index: number; errors: string[]; note?: string }
export interface ImportCheck { rows: RowCheck[]; valid: number; invalid: number; summary: string }

const DATE = /^\d{4}-\d{2}-\d{2}$/;
const norm = (v: string | undefined) => (v ?? '').trim().toLowerCase();

function cutOverDate(s: AccountsState): string {
  return s.entries.find((e) => e.docType === 'OPENING')?.date ?? todayISO();
}

/** Within-file duplicates, by a key. */
function dupes<T>(rows: T[], key: (r: T) => string): Set<number> {
  const seen = new Map<string, number>();
  const out = new Set<number>();
  rows.forEach((r, i) => {
    const k = norm(key(r));
    if (!k) return;
    if (seen.has(k)) { out.add(i); out.add(seen.get(k)!); } else seen.set(k, i);
  });
  return out;
}

function check(s: AccountsState, kind: ImportKind, rows: ImportRow[]): ImportCheck {
  const results: RowCheck[] = [];
  if (kind === 'customers' || kind === 'vendors') {
    const list = kind === 'customers' ? s.customers : s.vendors;
    const rs = rows as PartyRow[];
    const dup = dupes(rs, (r) => r.code);
    rs.forEach((r, index) => {
      const errors: string[] = [];
      if (!r.code?.trim()) errors.push('Code is required');
      else if (list.some((p) => norm(p.code) === norm(r.code))) errors.push(`Code ${r.code} already exists`);
      if (dup.has(index)) errors.push('Code appears more than once in the file');
      if (!r.name?.trim() || r.name.trim().length < 2) errors.push('Name is required');
      if (!Number.isInteger(r.paymentTermsDays) || r.paymentTermsDays < 0 || r.paymentTermsDays > 365) errors.push('Payment terms must be 0 to 365 days');
      if (r.email && !/^\S+@\S+\.\S+$/.test(r.email)) errors.push('Email is not valid');
      results.push({ index, errors });
    });
  } else if (kind === 'items') {
    const rs = rows as ItemRow[];
    const dup = dupes(rs, (r) => r.code);
    rs.forEach((r, index) => {
      const errors: string[] = [];
      if (!r.code?.trim()) errors.push('Code is required');
      else if (s.items.some((i) => norm(i.code) === norm(r.code))) errors.push(`Item ${r.code} already exists`);
      if (dup.has(index)) errors.push('Code appears more than once in the file');
      if (!r.nameEn?.trim()) errors.push('English name is required');
      if (!r.nameAr?.trim() || !/[؀-ۿ]/.test(r.nameAr)) errors.push('Arabic name is required (Arabic script)');
      if (r.kind !== 'STOCK' && r.kind !== 'SERVICE') errors.push('Type must be STOCK or SERVICE');
      if (!(r.purchasePrice >= 0) || !(r.sellingPrice >= 0)) errors.push('Prices must be numbers, zero or more');
      if (!(r.openingQty >= 0)) errors.push('Opening quantity cannot be negative');
      if (r.kind === 'SERVICE' && r.openingQty > 0) errors.push('A service cannot have opening stock');
      results.push({ index, errors, note: r.openingQty > 0 ? `Opening stock value ${formatKwd(valueOf(r.openingQty, r.openingRate))}` : undefined });
    });
  } else if (kind === 'open-invoices' || kind === 'open-bills') {
    const isInv = kind === 'open-invoices';
    const parties = isInv ? s.customers : s.vendors;
    const rs = rows as OpenDocRow[];
    const dup = dupes(rs, (r) => (isInv ? r.number : `${r.partyCode}|${r.number}`));
    const replaced = new Set<string>();
    rs.forEach((r, index) => {
      const errors: string[] = [];
      const party = parties.find((p) => norm(p.code) === norm(r.partyCode));
      if (!party) errors.push(`${isInv ? 'Customer' : 'Vendor'} ${r.partyCode || '(blank)'} not found; import it first`);
      if (!r.number?.trim()) errors.push(isInv ? 'Invoice number is required' : 'Vendor invoice number is required');
      else if (isInv && s.invoices.some((i) => norm(i.number) === norm(r.number))) errors.push(`Invoice ${r.number} already exists`);
      else if (!isInv && party && s.bills.some((b) => b.vendorId === party.id && norm(b.vendorRef) === norm(r.number))) errors.push(`Bill ${r.number} from this vendor already exists`);
      if (dup.has(index)) errors.push('Number appears more than once in the file');
      if (!DATE.test(r.date ?? '')) errors.push('Date must be YYYY-MM-DD');
      else if (r.date > todayISO()) errors.push('Date cannot be in the future');
      if (!DATE.test(r.dueDate ?? '')) errors.push('Due date must be YYYY-MM-DD');
      else if (r.dueDate < r.date) errors.push('Due date is before the date');
      if (!(r.amount > 0)) errors.push('Amount must be more than zero');
      let note: string | undefined;
      if (party?.openingBalance && !replaced.has(party.id)) {
        replaced.add(party.id);
        note = `Replaces ${party.code}'s opening balance of ${formatKwd(party.openingBalance)}`;
      }
      results.push({ index, errors, note });
    });
  } else {
    const rs = rows as BalanceRow[];
    const dup = dupes(rs, (r) => r.code);
    rs.forEach((r, index) => {
      const errors: string[] = [];
      const a = s.accounts.find((x) => norm(x.code) === norm(r.code));
      if (!a) errors.push(`Account ${r.code || '(blank)'} not found`);
      else if (a.isGroup) errors.push(`${a.code} is a group`);
      else if (a.systemKey && ['RECEIVABLES', 'PAYABLES', 'INVENTORY', 'OPENING_EQUITY'].includes(a.systemKey)) {
        errors.push(`${a.code} ${a.name} comes from customers, vendors or items; import those instead`);
      } else if (a.type === 'INCOME' || a.type === 'EXPENSE') errors.push('Bring over balance sheet accounts only; income and expenses start at zero');
      if (dup.has(index)) errors.push('Account appears more than once in the file');
      if (!(r.debit >= 0) || !(r.credit >= 0)) errors.push('Debit and credit must be numbers, zero or more');
      else if (r.debit && r.credit) errors.push('Give a debit or a credit, not both');
      else if (!r.debit && !r.credit) errors.push('Give a debit or a credit');
      results.push({ index, errors });
    });
  }
  const invalid = results.filter((r) => r.errors.length).length;
  return { rows: results, valid: results.length - invalid, invalid, summary: summarise(kind, rows) };
}

function summarise(kind: ImportKind, rows: ImportRow[]): string {
  if (kind === 'open-invoices' || kind === 'open-bills') return `${rows.length} documents, ${formatKwd(sumFils((rows as OpenDocRow[]).map((r) => r.amount || 0)))}`;
  if (kind === 'account-balances') {
    const rs = rows as BalanceRow[];
    const dr = sumFils(rs.map((r) => r.debit || 0));
    const cr = sumFils(rs.map((r) => r.credit || 0));
    return `Debits ${formatKwd(dr)}, credits ${formatKwd(cr)}${dr !== cr ? `; the difference of ${formatKwd(Math.abs(dr - cr))} goes to Opening Balance Equity` : ''}`;
  }
  if (kind === 'items') return `${rows.length} items, opening stock ${formatKwd(sumFils((rows as ItemRow[]).map((r) => valueOf(r.openingQty || 0, r.openingRate || 0))))}`;
  return `${rows.length} ${kind}`;
}

/** Takes back a party's single opening balance, so its imported open documents carry the balance instead. */
function clearPartyOpening(s: AccountsState, party: Customer | Vendor, isCustomer: boolean) {
  if (!party.openingBalance) return;
  const amount = Math.abs(party.openingBalance);
  const owed = party.openingBalance > 0;
  const control = systemAccount(s, isCustomer ? 'RECEIVABLES' : 'PAYABLES').id;
  const partyLine = isCustomer
    ? { accountId: control, debit: owed ? 0 : amount, credit: owed ? amount : 0, customerId: party.id }
    : { accountId: control, debit: owed ? amount : 0, credit: owed ? 0 : amount, vendorId: party.id };
  post(s, {
    date: cutOverDate(s), docType: 'OPENING', sourceId: `opening-${party.id}`, number: 'OPENING',
    narration: `Opening balance replaced by imported documents: ${party.name}`, createdBy: actorName(),
    lines: [partyLine, { accountId: systemAccount(s, 'OPENING_EQUITY').id, debit: partyLine.credit, credit: partyLine.debit }],
  });
  party.openingBalance = 0;
}

function apply(s: AccountsState, kind: ImportKind, rows: ImportRow[]): number {
  const now = new Date().toISOString();
  const equity = systemAccount(s, 'OPENING_EQUITY').id;
  if (kind === 'customers' || kind === 'vendors') {
    for (const r of rows as PartyRow[]) {
      const base = {
        id: newId(s, kind === 'customers' ? 'cus' : 'ven'),
        code: r.code.trim(), name: r.name.trim(), contactPerson: r.contactPerson?.trim() || undefined, phone: r.phone?.trim() || undefined,
        email: r.email?.trim() || undefined, paymentTermsDays: r.paymentTermsDays, openingBalance: 0, status: 'ACTIVE' as const, createdAt: now,
      };
      if (kind === 'customers') s.customers.push({ ...base, kind: 'CUSTOMER' });
      else s.vendors.push({ ...base, kind: 'VENDOR' });
    }
  } else if (kind === 'items') {
    const date = cutOverDate(s);
    for (const r of rows as ItemRow[]) {
      const item: Item = {
        id: newId(s, 'item'), code: r.code.trim(), nameEn: r.nameEn.trim(), nameAr: r.nameAr.trim(), kind: r.kind, uom: r.uom?.trim() || 'pcs',
        purchasePrice: r.purchasePrice, sellingPrice: r.sellingPrice, openingQty: r.kind === 'STOCK' ? r.openingQty : 0,
        openingRate: r.openingRate || r.purchasePrice, stockQty: 0, avgCost: 0, status: 'ACTIVE', createdAt: now,
      };
      s.items.push(item);
      if (item.openingQty > 0) {
        const meta = { date, docType: 'OPENING' as const, sourceId: `opening-${item.id}`, number: 'OPENING', partyName: 'Opening stock' };
        stockIn(s, item, item.openingQty, item.openingRate, meta);
        const value = valueOf(item.openingQty, item.openingRate);
        post(s, { ...meta, narration: `Opening stock: ${item.code}`, createdBy: actorName(), lines: [
          { accountId: systemAccount(s, 'INVENTORY').id, debit: value, credit: 0 },
          { accountId: equity, debit: 0, credit: value },
        ] });
      }
    }
  } else if (kind === 'open-invoices') {
    const ar = systemAccount(s, 'RECEIVABLES').id;
    for (const r of rows as OpenDocRow[]) {
      const customer = s.customers.find((c) => norm(c.code) === norm(r.partyCode))!;
      clearPartyOpening(s, customer, true);
      const inv: SalesInvoice = {
        id: newId(s, 'inv'), number: r.number.trim(), customerId: customer.id, date: r.date, dueDate: r.dueDate,
        reference: r.reference?.trim() || undefined, notes: 'Imported open invoice (old system)', lines: [], total: r.amount, status: 'POSTED',
        paid: 0, opening: true, createdAt: now, createdBy: actorName(), postedAt: now,
      };
      s.invoices.push(inv);
      post(s, { date: inv.date, docType: 'OPENING', sourceId: inv.id, number: inv.number, narration: `Opening invoice ${inv.number}: ${customer.name}`, createdBy: actorName(), lines: [
        { accountId: ar, debit: inv.total, credit: 0, customerId: customer.id },
        { accountId: equity, debit: 0, credit: inv.total },
      ] });
    }
  } else if (kind === 'open-bills') {
    const ap = systemAccount(s, 'PAYABLES').id;
    for (const r of rows as OpenDocRow[]) {
      const vendor = s.vendors.find((v) => norm(v.code) === norm(r.partyCode))!;
      clearPartyOpening(s, vendor, false);
      const bill: PurchaseBill = {
        id: newId(s, 'pb'), number: `OB-${r.number.trim()}`, vendorId: vendor.id, vendorRef: r.number.trim(), date: r.date, dueDate: r.dueDate,
        reference: r.reference?.trim() || undefined, notes: 'Imported open bill (old system)', lines: [], expenseLines: [], total: r.amount,
        status: 'POSTED', paid: 0, opening: true, createdAt: now, createdBy: actorName(), postedAt: now,
      };
      s.bills.push(bill);
      post(s, { date: bill.date, docType: 'OPENING', sourceId: bill.id, number: bill.number, narration: `Opening bill ${r.number}: ${vendor.name}`, createdBy: actorName(), lines: [
        { accountId: equity, debit: bill.total, credit: 0 },
        { accountId: ap, debit: 0, credit: bill.total, vendorId: vendor.id },
      ] });
    }
  } else {
    const rs = rows as BalanceRow[];
    const lines = rs.map((r) => ({ accountId: s.accounts.find((a) => norm(a.code) === norm(r.code))!.id, debit: r.debit, credit: r.credit }));
    const diff = sumFils(rs.map((r) => r.debit)) - sumFils(rs.map((r) => r.credit));
    if (diff) lines.push({ accountId: equity, debit: diff < 0 ? -diff : 0, credit: diff > 0 ? diff : 0 });
    post(s, { date: cutOverDate(s), docType: 'OPENING', sourceId: `opening-import-${newId(s, 'imp')}`, number: 'OPENING', narration: 'Imported account opening balances', createdBy: actorName(), lines });
  }
  return rows.length;
}

export const migrationService = {
  async check(kind: ImportKind, rows: ImportRow[]): Promise<ImportCheck> {
    assertFeatureEnabled('accounts.accounting');
    await sleep(200);
    return check(readState(), kind, rows);
  },

  async import(kind: ImportKind, rows: ImportRow[]): Promise<{ imported: number }> {
    assertFeatureEnabled('accounts.accounting');
    await sleep(500);
    if (!rows.length) throw new Error('The file has no rows');
    return transact((s) => {
      const result = check(s, kind, rows);
      if (result.invalid) throw new Error(`${result.invalid} row(s) have problems. Fix them and check again.`);
      const imported = apply(s, kind, rows);
      logActivity({ action: 'CREATED', module: 'Accounts', target: `Data import: ${kind}`, details: result.summary });
      return { imported };
    });
  },
};
