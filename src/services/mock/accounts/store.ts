import type {
  Account,
  AccountsSettings,
  CreditNote,
  Customer,
  DeliveryNote,
  Item,
  Job,
  JournalEntry,
  NumberSeries,
  PurchaseBill,
  PurchaseReturn,
  Quotation,
  Receipt,
  SalesInvoice,
  StockAdjustment,
  StockMovement,
  Vendor,
  Voucher,
  VendorPayment,
} from '@/types/accounts';
import { getActivityActor } from '../activityLog.service';
import { assertModuleEnabled } from '../module.service';
import { assertWritable } from '../writeGuard';
import { seedAccountsState } from './seed';

/**
 * One company's books. In the mock this lives in localStorage so it survives a reload;
 * in Phase 2 every array is a table filtered by company_id.
 */
export interface AccountsState {
  version: number;
  companyId: string;
  settings: AccountsSettings;
  series: NumberSeries[];
  accounts: Account[];
  customers: Customer[];
  vendors: Vendor[];
  items: Item[];
  jobs: Job[];
  entries: JournalEntry[];
  movements: StockMovement[];
  quotations: Quotation[];
  invoices: SalesInvoice[];
  creditNotes: CreditNote[];
  deliveryNotes: DeliveryNote[];
  receipts: Receipt[];
  bills: PurchaseBill[];
  purchaseReturns: PurchaseReturn[];
  payments: VendorPayment[];
  vouchers: Voucher[];
  adjustments: StockAdjustment[];
  /** Per-collection counters for record ids. */
  counters: Record<string, number>;
}

export const STATE_VERSION = 1;
const key = (companyId: string) => `attendanceiq-accounts-${companyId}`;
const cache = new Map<string, AccountsState>();

function load(companyId: string): AccountsState {
  const cached = cache.get(companyId);
  if (cached) return cached;
  let state: AccountsState | null = null;
  try {
    const raw = localStorage.getItem(key(companyId));
    if (raw) state = JSON.parse(raw) as AccountsState;
  } catch {
    state = null;
  }
  if (!state || state.version !== STATE_VERSION) {
    state = seedAccountsState(companyId);
    save(state);
  }
  // Books saved before a collection existed get it empty, so nobody loses their data.
  state.vouchers ??= [];
  state.adjustments ??= [];
  cache.set(companyId, state);
  return state;
}

function save(state: AccountsState): void {
  cache.set(state.companyId, state);
  try {
    localStorage.setItem(key(state.companyId), JSON.stringify(state));
  } catch {
    /* storage full or blocked: keep working in memory */
  }
}

/** The company whose books the signed-in user works on (Accounts is company-level). */
export function currentCompanyId(): string {
  const actor = getActivityActor();
  if (!actor?.companyId) throw new Error('Accounts is only available to company users');
  assertModuleEnabled('accounts');
  return actor.companyId;
}

export function actorName(): string {
  return getActivityActor()?.name ?? 'System';
}

/** Read-only view of the current company's books. */
export function readState(): AccountsState {
  return load(currentCompanyId());
}

/**
 * Runs a change as one transaction: it works on a copy and only saves if nothing throws,
 * so a failed posting never leaves half-written entries or stock behind.
 */
export function transact<T>(fn: (state: AccountsState) => T): T {
  assertWritable();
  const companyId = currentCompanyId();
  const draft = structuredClone(load(companyId));
  const result = fn(draft);
  save(draft);
  return result;
}

/** Wipes and reseeds the demo books (Accounts settings → Reset demo data). */
export function resetAccountsState(): void {
  assertWritable();
  const companyId = currentCompanyId();
  save(seedAccountsState(companyId));
}
