import type {
  Account,
  AccountType,
  AccountsSettings,
  Customer,
  Item,
  ItemKind,
  Job,
  NumberSeries,
  PartyWithBalance,
  Vendor,
} from '@/types/accounts';
import type { Fils, Qty } from '@/lib/money';
import { sleep } from '@/lib/utils';
import { logActivity } from '../activityLog.service';
import { assertFeatureEnabled } from '../module.service';
import { newId, partyBalance, stockIn, systemAccount, post } from './engine';
import { actorName, readState, transact, type AccountsState } from './store';

/**
 * Accounts masters: chart of accounts, customers, vendors, items, jobs, number series, settings.
 * Each method maps 1:1 to an endpoint in docs/ACCOUNTS_API.md.
 */

const norm = (s: string | undefined) => (s ?? '').trim().toLowerCase();

function assertUniqueCode<T extends { id: string; code: string }>(list: T[], code: string, label: string, exceptId?: string) {
  if (!code.trim()) throw new Error(`${label} code is required`);
  if (list.some((r) => r.id !== exceptId && norm(r.code) === norm(code))) {
    throw new Error(`${label} code "${code.trim()}" is already in use`);
  }
}

function audit(action: string, target: string, details = '') {
  logActivity({ action, module: 'Accounts', target, details });
}

// ── Chart of accounts ────────────────────────────────────────────────────────

export interface AccountInput {
  code: string;
  name: string;
  type: AccountType;
  parentId?: string;
  isGroup: boolean;
  isBank?: boolean;
  bankDetails?: Account['bankDetails'];
  status?: Account['status'];
}

function usedInPostings(state: AccountsState, accountId: string): boolean {
  return state.entries.some((e) => e.lines.some((l) => l.accountId === accountId));
}

function validateParent(state: AccountsState, input: AccountInput, selfId?: string) {
  if (!input.parentId) return;
  const parent = state.accounts.find((a) => a.id === input.parentId);
  if (!parent) throw new Error('Parent group not found');
  if (!parent.isGroup) throw new Error(`"${parent.name}" is not a group`);
  if (parent.type !== input.type) throw new Error(`A ${input.type.toLowerCase()} account must sit under a ${input.type.toLowerCase()} group`);
  // No cycles: walk up from the parent.
  for (let p: Account | undefined = parent; p; p = state.accounts.find((a) => a.id === p!.parentId)) {
    if (p.id === selfId) throw new Error('An account cannot be moved under itself');
  }
}

export const chartService = {
  async list(): Promise<Account[]> {
    await sleep(150);
    return readState().accounts;
  },

  /** Balance of every account (debit minus credit) as of a date. */
  async balances(asOf?: string): Promise<Record<string, Fils>> {
    await sleep(150);
    const out: Record<string, Fils> = {};
    for (const e of readState().entries) {
      if (asOf && e.date > asOf) continue;
      for (const l of e.lines) out[l.accountId] = (out[l.accountId] ?? 0) + l.debit - l.credit;
    }
    return out;
  },

  async create(input: AccountInput): Promise<Account> {
    assertFeatureEnabled('accounts.accounting');
    await sleep(300);
    return transact((state) => {
      assertUniqueCode(state.accounts, input.code, 'Account');
      if (!input.name.trim()) throw new Error('Account name is required');
      validateParent(state, input);
      const account: Account = {
        id: newId(state, 'acc'),
        code: input.code.trim(),
        name: input.name.trim(),
        type: input.type,
        parentId: input.parentId,
        isGroup: input.isGroup,
        isBank: input.isBank,
        bankDetails: input.isBank ? input.bankDetails : undefined,
        status: 'ACTIVE',
      };
      state.accounts.push(account);
      audit('CREATED', `Account ${account.code} ${account.name}`);
      return account;
    });
  },

  async update(id: string, input: AccountInput): Promise<Account> {
    assertFeatureEnabled('accounts.accounting');
    await sleep(300);
    return transact((state) => {
      const account = state.accounts.find((a) => a.id === id);
      if (!account) throw new Error('Account not found');
      assertUniqueCode(state.accounts, input.code, 'Account', id);
      validateParent(state, input, id);
      if (account.systemKey && input.type !== account.type) throw new Error('The type of a system account cannot change');
      if (input.isGroup !== account.isGroup && (usedInPostings(state, id) || state.accounts.some((a) => a.parentId === id))) {
        throw new Error('This account already has postings or sub-accounts, so it cannot switch between group and ledger');
      }
      if (input.status === 'INACTIVE' && account.systemKey) throw new Error('System accounts cannot be deactivated');
      Object.assign(account, {
        code: input.code.trim(),
        name: input.name.trim(),
        type: input.type,
        parentId: input.parentId,
        isGroup: input.isGroup,
        isBank: input.isBank,
        bankDetails: input.isBank ? input.bankDetails : undefined,
        status: input.status ?? account.status,
      });
      audit('UPDATED', `Account ${account.code} ${account.name}`);
      return account;
    });
  },

  async remove(id: string): Promise<void> {
    assertFeatureEnabled('accounts.accounting');
    await sleep(250);
    transact((state) => {
      const account = state.accounts.find((a) => a.id === id);
      if (!account) throw new Error('Account not found');
      if (account.systemKey) throw new Error('System accounts cannot be deleted');
      if (state.accounts.some((a) => a.parentId === id)) throw new Error('Move or delete its sub-accounts first');
      if (usedInPostings(state, id)) throw new Error('This account has postings. Deactivate it instead.');
      state.accounts = state.accounts.filter((a) => a.id !== id);
      audit('DELETED', `Account ${account.code} ${account.name}`);
    });
  },
};

// ── Customers & vendors ──────────────────────────────────────────────────────

export interface PartyInput {
  code: string;
  name: string;
  contactPerson?: string;
  phone?: string;
  email?: string;
  address?: string;
  registrationNo?: string;
  paymentTermsDays: number;
  openingBalance: Fils;
  status?: 'ACTIVE' | 'INACTIVE';
}

function partyService<P extends Customer | Vendor>(kind: P['kind']) {
  const isCustomer = kind === 'CUSTOMER';
  const label = isCustomer ? 'Customer' : 'Vendor';
  const list = (s: AccountsState) => (isCustomer ? s.customers : s.vendors) as P[];
  const control = (s: AccountsState) => systemAccount(s, isCustomer ? 'RECEIVABLES' : 'PAYABLES').id;
  // Receivables are debit balances; payables credit balances. Both come back positive when owed.
  const balanceOf = (s: AccountsState, id: string, asOf?: string) => {
    const raw = partyBalance(s, control(s), (l) => (isCustomer ? l.customerId === id : l.vendorId === id), asOf);
    return isCustomer ? raw : -raw;
  };

  /** The opening balance is a posting against Opening Balance Equity, so the trial balance stays balanced. */
  function syncOpening(s: AccountsState, party: P, previous: Fils) {
    const diff = party.openingBalance - previous;
    if (!diff) return;
    const equity = systemAccount(s, 'OPENING_EQUITY').id;
    const owedUp = diff > 0;
    const amount = Math.abs(diff);
    const partyLine = isCustomer
      ? { accountId: control(s), debit: owedUp ? amount : 0, credit: owedUp ? 0 : amount, customerId: party.id }
      : { accountId: control(s), debit: owedUp ? 0 : amount, credit: owedUp ? amount : 0, vendorId: party.id };
    post(s, {
      date: s.entries.find((e) => e.docType === 'OPENING')?.date ?? new Date().toISOString().slice(0, 10),
      docType: 'OPENING',
      sourceId: `opening-${party.id}`,
      number: 'OPENING',
      narration: `Opening balance: ${party.name}`,
      createdBy: actorName(),
      lines: [partyLine, { accountId: equity, debit: partyLine.credit, credit: partyLine.debit }],
    });
  }

  return {
    async list(params?: { search?: string; status?: string }): Promise<Array<PartyWithBalance<P>>> {
      await sleep(200);
      const s = readState();
      const q = norm(params?.search);
      return list(s)
        .filter((p) => (!params?.status || p.status === params.status) && (!q || norm(p.name).includes(q) || norm(p.code).includes(q)))
        .map((party) => ({ party, balance: balanceOf(s, party.id) }))
        .sort((a, b) => a.party.code.localeCompare(b.party.code));
    },

    async get(id: string): Promise<PartyWithBalance<P>> {
      await sleep(150);
      const s = readState();
      const party = list(s).find((p) => p.id === id);
      if (!party) throw new Error(`${label} not found`);
      return { party, balance: balanceOf(s, id) };
    },

    async create(input: PartyInput): Promise<P> {
      await sleep(300);
      return transact((s) => {
        assertUniqueCode(list(s), input.code, label);
        if (!input.name.trim()) throw new Error(`${label} name is required`);
        const party = {
          ...input,
          code: input.code.trim(),
          name: input.name.trim(),
          id: newId(s, isCustomer ? 'cus' : 'ven'),
          kind,
          status: 'ACTIVE',
          createdAt: new Date().toISOString(),
        } as P;
        list(s).push(party);
        syncOpening(s, party, 0);
        audit('CREATED', `${label} ${party.code} ${party.name}`);
        return party;
      });
    },

    async update(id: string, input: PartyInput): Promise<P> {
      await sleep(300);
      return transact((s) => {
        const party = list(s).find((p) => p.id === id);
        if (!party) throw new Error(`${label} not found`);
        assertUniqueCode(list(s), input.code, label, id);
        const previous = party.openingBalance;
        Object.assign(party, { ...input, code: input.code.trim(), name: input.name.trim() });
        syncOpening(s, party, previous);
        audit('UPDATED', `${label} ${party.code} ${party.name}`);
        return party;
      });
    },

    balanceOf,
  };
}

export const customerService = partyService<Customer>('CUSTOMER');
export const vendorService = partyService<Vendor>('VENDOR');

// ── Items ────────────────────────────────────────────────────────────────────

export interface ItemInput {
  code: string;
  nameEn: string;
  nameAr: string;
  kind: ItemKind;
  uom: string;
  purchasePrice: Fils;
  sellingPrice: Fils;
  /** Opening stock can only be set when the item is created. */
  openingQty?: Qty;
  openingRate?: Fils;
  status?: Item['status'];
}

export const itemService = {
  async list(params?: { search?: string; kind?: ItemKind; status?: string }): Promise<Item[]> {
    await sleep(200);
    const q = norm(params?.search);
    return readState()
      .items.filter(
        (i) =>
          (!params?.kind || i.kind === params.kind) &&
          (!params?.status || i.status === params.status) &&
          (!q || norm(i.code).includes(q) || norm(i.nameEn).includes(q) || i.nameAr.includes(params!.search!.trim()))
      )
      .sort((a, b) => a.code.localeCompare(b.code));
  },

  async create(input: ItemInput): Promise<Item> {
    await sleep(300);
    return transact((s) => {
      assertUniqueCode(s.items, input.code, 'Item');
      if (!input.nameEn.trim()) throw new Error('English name is required');
      if (!input.nameAr.trim()) throw new Error('Arabic name is required');
      const item: Item = {
        id: newId(s, 'item'),
        code: input.code.trim(),
        nameEn: input.nameEn.trim(),
        nameAr: input.nameAr.trim(),
        kind: input.kind,
        uom: input.uom.trim() || 'pcs',
        purchasePrice: input.purchasePrice,
        sellingPrice: input.sellingPrice,
        openingQty: input.kind === 'STOCK' ? input.openingQty ?? 0 : 0,
        openingRate: input.openingRate ?? input.purchasePrice,
        stockQty: 0,
        avgCost: 0,
        status: 'ACTIVE',
        createdAt: new Date().toISOString(),
      };
      s.items.push(item);
      if (item.openingQty > 0) {
        const date = s.entries.find((e) => e.docType === 'OPENING')?.date ?? new Date().toISOString().slice(0, 10);
        const meta = { date, docType: 'OPENING' as const, sourceId: `opening-${item.id}`, number: 'OPENING', partyName: 'Opening stock' };
        stockIn(s, item, item.openingQty, item.openingRate, meta);
        const value = Math.round((item.openingQty * item.openingRate) / 1000);
        post(s, {
          ...meta,
          narration: `Opening stock: ${item.code}`,
          createdBy: actorName(),
          lines: [
            { accountId: systemAccount(s, 'INVENTORY').id, debit: value, credit: 0 },
            { accountId: systemAccount(s, 'OPENING_EQUITY').id, debit: 0, credit: value },
          ],
        });
      }
      audit('CREATED', `Item ${item.code} ${item.nameEn}`);
      return item;
    });
  },

  async update(id: string, input: ItemInput): Promise<Item> {
    await sleep(300);
    return transact((s) => {
      const item = s.items.find((i) => i.id === id);
      if (!item) throw new Error('Item not found');
      assertUniqueCode(s.items, input.code, 'Item', id);
      const moved = s.movements.some((m) => m.itemId === id);
      if (input.kind !== item.kind && moved) throw new Error('This item has stock movements, so it cannot change between stock and service');
      Object.assign(item, {
        code: input.code.trim(),
        nameEn: input.nameEn.trim(),
        nameAr: input.nameAr.trim(),
        kind: input.kind,
        uom: input.uom.trim() || item.uom,
        purchasePrice: input.purchasePrice,
        sellingPrice: input.sellingPrice,
        status: input.status ?? item.status,
      });
      audit('UPDATED', `Item ${item.code} ${item.nameEn}`);
      return item;
    });
  },
};

// ── Jobs ─────────────────────────────────────────────────────────────────────

export const jobService = {
  async list(): Promise<Job[]> {
    await sleep(150);
    return [...readState().jobs].sort((a, b) => b.code.localeCompare(a.code));
  },

  async save(input: { id?: string; code: string; name: string; customerId?: string; status: Job['status'] }): Promise<Job> {
    await sleep(250);
    return transact((s) => {
      assertUniqueCode(s.jobs, input.code, 'Job', input.id);
      if (!input.name.trim()) throw new Error('Job name is required');
      if (input.id) {
        const job = s.jobs.find((j) => j.id === input.id);
        if (!job) throw new Error('Job not found');
        Object.assign(job, { code: input.code.trim(), name: input.name.trim(), customerId: input.customerId || undefined, status: input.status });
        audit('UPDATED', `Job ${job.code}`);
        return job;
      }
      const job: Job = {
        id: newId(s, 'job'),
        code: input.code.trim(),
        name: input.name.trim(),
        customerId: input.customerId || undefined,
        status: input.status,
        createdAt: new Date().toISOString(),
      };
      s.jobs.push(job);
      audit('CREATED', `Job ${job.code}`);
      return job;
    });
  },
};

// ── Number series & settings ─────────────────────────────────────────────────

export const seriesService = {
  async list(): Promise<NumberSeries[]> {
    await sleep(150);
    return readState().series;
  },

  async update(docType: NumberSeries['docType'], input: { prefix: string; nextNumber: number; padding: number }): Promise<NumberSeries> {
    assertFeatureEnabled('accounts.accounting');
    await sleep(250);
    return transact((s) => {
      const series = s.series.find((x) => x.docType === docType);
      if (!series) throw new Error('Series not found');
      const prefix = input.prefix.trim();
      if (!prefix) throw new Error('Prefix is required');
      if (s.series.some((x) => x.docType !== docType && norm(x.prefix) === norm(prefix))) {
        throw new Error(`Prefix "${prefix}" is already used by another series`);
      }
      if (!Number.isInteger(input.nextNumber) || input.nextNumber < 1) throw new Error('Next number must be a whole number of 1 or more');
      // Never let a series go backwards over numbers that already exist.
      if (input.nextNumber < series.nextNumber && prefix === series.prefix) {
        throw new Error(`Next number cannot go below ${series.nextNumber}; that would reuse existing numbers`);
      }
      if (input.padding < 1 || input.padding > 10) throw new Error('Padding must be between 1 and 10');
      Object.assign(series, { prefix, nextNumber: input.nextNumber, padding: input.padding });
      audit('UPDATED', `Number series ${series.label}`, `${prefix} next ${input.nextNumber}`);
      return series;
    });
  },
};

export const accountsSettingsService = {
  async get(): Promise<AccountsSettings> {
    await sleep(100);
    return readState().settings;
  },

  async update(patch: Partial<AccountsSettings>): Promise<AccountsSettings> {
    assertFeatureEnabled('accounts.accounting');
    await sleep(250);
    return transact((s) => {
      if (patch.ageingBuckets) {
        const b = patch.ageingBuckets;
        if (b.length === 0 || b.some((d, i) => d <= 0 || (i > 0 && d <= b[i - 1]!))) {
          throw new Error('Ageing buckets must be increasing day counts, e.g. 30, 60, 90');
        }
      }
      s.settings = { ...s.settings, ...patch };
      audit('UPDATED', 'Accounts settings');
      return s.settings;
    });
  },
};
