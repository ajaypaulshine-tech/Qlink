import type { Account, AccountsEmployee, AccountsSettings, Customer, Item, ItemKind, Job, NumberSeries, PartyWithBalance, PrintCompany, Vehicle, VehicleInput, Vendor } from '@/types/accounts';
import type { Fils } from '@/lib/money';
import { get, patch, post, put, del } from '../http';
import { fromFils, fromQty, nullToUndefined, toFils, toQty, unwrap } from './convert';
import type { AccountInput, ItemInput, PartyInput, RenumberHistoryRow, RenumberInput, RenumberPlan } from '@/types/accounts';

/** Accounts masters over HTTP. */

const BASE = '/accounts';

// ── Chart ────────────────────────────────────────────────────────────────────

export const chartService = {
  async list(): Promise<Account[]> {
    return unwrap(await get<Account[]>(`${BASE}/chart`)).map(nullToUndefined);
  },

  async balances(asOf?: string): Promise<Record<string, Fils>> {
    const raw = await get<Record<string, string>>(`${BASE}/chart/balances`, { asOf });
    return Object.fromEntries(Object.entries(raw).map(([id, v]) => [id, toFils(v)]));
  },

  async create(input: AccountInput): Promise<Account> {
    return nullToUndefined(await post<Account>(`${BASE}/chart`, input));
  },

  async update(id: string, input: AccountInput): Promise<Account> {
    return nullToUndefined(await put<Account>(`${BASE}/chart/${id}`, input));
  },

  async remove(id: string): Promise<void> {
    await del(`${BASE}/chart/${id}`);
  },
};

// ── Customers & vendors ──────────────────────────────────────────────────────

interface ApiParty {
  id: string;
  code: string;
  name: string;
  kind: 'CUSTOMER' | 'VENDOR';
  contactPerson?: string | null;
  phone?: string | null;
  email?: string | null;
  address?: string | null;
  registrationNo?: string | null;
  paymentTermsDays: number;
  openingBalance: string;
  status: 'ACTIVE' | 'INACTIVE';
  createdAt: string;
}

const toParty = <P extends Customer | Vendor>(row: ApiParty): P => nullToUndefined({ ...row, openingBalance: toFils(row.openingBalance) }) as unknown as P;

const toPartyBody = (input: PartyInput) => ({ ...input, openingBalance: fromFils(input.openingBalance) });

function partyService<P extends Customer | Vendor>(path: string) {
  const withBalance = (row: { party: ApiParty; balance: string }): PartyWithBalance<P> => ({
    party: toParty<P>(row.party),
    balance: toFils(row.balance),
  });
  return {
    async list(params?: { search?: string; status?: string }): Promise<Array<PartyWithBalance<P>>> {
      return unwrap(await get<Array<{ party: ApiParty; balance: string }>>(`${BASE}/${path}`, params)).map(withBalance);
    },
    async get(id: string): Promise<PartyWithBalance<P>> {
      return withBalance(await get(`${BASE}/${path}/${id}`));
    },
    async create(input: PartyInput): Promise<P> {
      return toParty<P>(await post<ApiParty>(`${BASE}/${path}`, toPartyBody(input)));
    },
    async update(id: string, input: PartyInput): Promise<P> {
      return toParty<P>(await put<ApiParty>(`${BASE}/${path}/${id}`, toPartyBody(input)));
    },
    /** Balances come with the list/get responses; kept so both sources expose the same shape. */
    balanceOf: undefined as never,
  };
}

export const customerService = partyService<Customer>('customers');
export const vendorService = partyService<Vendor>('vendors');

// ── Items ────────────────────────────────────────────────────────────────────

interface ApiItem {
  id: string;
  code: string;
  nameEn: string;
  nameAr: string;
  kind: ItemKind;
  uom: string;
  sellingPrice: string;
  /** Hidden from roles without accounts:viewMargin. */
  purchasePrice?: string | null;
  openingQty: string;
  openingRate?: string | null;
  stockQty: string;
  avgCost?: string | null;
  reorderLevel?: string | null;
  reorderQty?: string | null;
  preferredVendorId?: string | null;
  status: 'ACTIVE' | 'INACTIVE';
  createdAt: string;
}

const toItem = (row: ApiItem): Item => ({
  ...row,
  sellingPrice: toFils(row.sellingPrice),
  purchasePrice: toFils(row.purchasePrice),
  openingQty: toQty(row.openingQty),
  openingRate: toFils(row.openingRate),
  stockQty: toQty(row.stockQty),
  avgCost: toFils(row.avgCost),
  reorderLevel: row.reorderLevel == null ? undefined : toQty(row.reorderLevel),
  reorderQty: row.reorderQty == null ? undefined : toQty(row.reorderQty),
  preferredVendorId: row.preferredVendorId ?? undefined,
});

const toItemBody = (input: ItemInput) => ({
  ...input,
  purchasePrice: fromFils(input.purchasePrice),
  sellingPrice: fromFils(input.sellingPrice),
  openingQty: input.openingQty === undefined ? undefined : fromQty(input.openingQty),
  openingRate: input.openingRate === undefined ? undefined : fromFils(input.openingRate),
  // Present keys only: an item saved without the reorder add-on leaves the reorder fields as they are.
  ...('reorderLevel' in input ? {
    reorderLevel: input.reorderLevel === undefined ? null : fromQty(input.reorderLevel),
    reorderQty: input.reorderQty ? fromQty(input.reorderQty) : null,
    preferredVendorId: input.preferredVendorId || null,
  } : {}),
});

export const itemService = {
  async list(params?: { search?: string; kind?: ItemKind; status?: string }): Promise<Item[]> {
    return unwrap(await get<ApiItem[]>(`${BASE}/items`, params)).map(toItem);
  },
  async create(input: ItemInput): Promise<Item> {
    return toItem(await post<ApiItem>(`${BASE}/items`, toItemBody(input)));
  },
  async update(id: string, input: ItemInput): Promise<Item> {
    return toItem(await put<ApiItem>(`${BASE}/items/${id}`, toItemBody(input)));
  },
  /** Suggested Arabic names for English item names, in the same order (up to 100 at a time). Nothing is saved. */
  async translate(names: string[]): Promise<string[]> {
    try {
      return (await post<{ names: string[] }>(`${BASE}/items/translate`, { names })).names;
    } catch (error) {
      // 503: no AI key on the server. The technical detail means nothing to the person filling the form.
      if ((error as { status?: number }).status === 503) throw new Error('Automatic translation is not set up yet.');
      throw error;
    }
  },
};

// ── Jobs ─────────────────────────────────────────────────────────────────────

export const jobService = {
  async list(): Promise<Job[]> {
    return unwrap(await get<Job[]>(`${BASE}/jobs`)).map(nullToUndefined);
  },
  async save(input: { id?: string; code: string; name: string; customerId?: string; status: Job['status'] }): Promise<Job> {
    const { id, ...body } = input;
    const row = id ? await put<Job>(`${BASE}/jobs/${id}`, body) : await post<Job>(`${BASE}/jobs`, body);
    return nullToUndefined(row);
  },
};

// ── Vehicles and employees (expense tags) ────────────────────────────────────

export const vehicleService = {
  async list(): Promise<Vehicle[]> {
    return unwrap(await get<Vehicle[]>(`${BASE}/vehicles`)).map(nullToUndefined);
  },
  async save(input: VehicleInput): Promise<Vehicle> {
    const { id, ...body } = input;
    const row = id ? await put<Vehicle>(`${BASE}/vehicles/${id}`, body) : await post<Vehicle>(`${BASE}/vehicles`, body);
    return nullToUndefined(row);
  },
  /** Employees of the company, for the employee picker on expenses. */
  async employees(): Promise<AccountsEmployee[]> {
    return unwrap(await get<AccountsEmployee[]>(`${BASE}/employees`)).map(nullToUndefined);
  },
};

// ── Number series & settings ─────────────────────────────────────────────────

export const seriesService = {
  async list(): Promise<NumberSeries[]> {
    return unwrap(await get<NumberSeries[]>(`${BASE}/series`));
  },
  async update(docType: NumberSeries['docType'], input: { prefix: string; nextNumber: number; padding: number }): Promise<NumberSeries> {
    return put<NumberSeries>(`${BASE}/series/${docType}`, input);
  },
};

type ApiRenumberPlan = Omit<RenumberPlan, 'rows'> & { rows: Array<Omit<RenumberPlan['rows'][number], 'amount'> & { amount: string }> };

/** Admin only: put journal vouchers, payments or receipts back in date order. */
export const renumberService = {
  async preview(input: RenumberInput): Promise<RenumberPlan> {
    const plan = await post<ApiRenumberPlan>(`${BASE}/renumber/preview`, input);
    return { ...plan, rows: plan.rows.map((r) => nullToUndefined({ ...r, amount: toFils(r.amount) })) };
  },
  async apply(input: RenumberInput): Promise<{ changed: number; nextNumber: number }> {
    return post<{ changed: number; nextNumber: number }>(`${BASE}/renumber`, input);
  },
  async history(search?: string): Promise<RenumberHistoryRow[]> {
    return (await get<RenumberHistoryRow[]>(`${BASE}/renumber/history`, { search })).map(nullToUndefined);
  },
};

export const accountsSettingsService = {
  async get(): Promise<AccountsSettings> {
    return nullToUndefined(await get<AccountsSettings>(`${BASE}/settings`));
  },
  async update(patchBody: Partial<AccountsSettings>): Promise<AccountsSettings> {
    // An explicitly undefined field (the lock date, a print branding field) clears it: JSON would drop it, so send null.
    const body = Object.fromEntries(Object.entries(patchBody).map(([k, v]) => [k, v === undefined ? null : v]));
    return nullToUndefined(await patch<AccountsSettings>(`${BASE}/settings`, body));
  },
  /** The company for document headers; served under Accounts so Accountants can print it too. */
  async company(): Promise<PrintCompany> {
    return nullToUndefined(await get<PrintCompany>(`${BASE}/company`));
  },
};
