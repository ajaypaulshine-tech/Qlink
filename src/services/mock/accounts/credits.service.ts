import { formatKwd, sumFils, type Fils } from '@/lib/money';
import { sleep } from '@/lib/utils';
import { logActivity } from '../activityLog.service';
import { assertFeatureEnabled } from '../module.service';
import { readState, transact, type AccountsState } from './store';

/**
 * Applying unused credit to open documents, after the fact. No ledger posting is needed: the
 * money is already on the party's account; this only records which invoice or bill it settles.
 *   Customers: a receipt held on account, or a credit note's unused credit → an open invoice.
 *   Vendors:   a payment held as an advance, or a purchase return's unused credit → an open bill.
 */

export type CreditSource = 'RECEIPT' | 'CREDIT_NOTE' | 'PAYMENT' | 'PURCHASE_RETURN';

export interface AvailableCredit {
  source: CreditSource;
  id: string;
  number: string;
  date: string;
  /** Not yet matched to any document. */
  available: Fils;
}

export interface ApplyCreditInput {
  source: CreditSource;
  sourceId: string;
  /** Invoice (customer credits) or bill (vendor credits). */
  documentId: string;
  amount: Fils;
}

function customerCredits(s: AccountsState, customerId: string): AvailableCredit[] {
  const receipts = s.receipts
    .filter((r) => r.customerId === customerId && r.status === 'POSTED')
    .map((r) => ({ source: 'RECEIPT' as const, id: r.id, number: r.number, date: r.date, available: r.amount - sumFils(r.allocations.map((a) => a.amount)) }));
  const notes = s.creditNotes
    .filter((c) => c.customerId === customerId && c.status === 'POSTED')
    .map((c) => ({ source: 'CREDIT_NOTE' as const, id: c.id, number: c.number, date: c.date, available: c.total - c.allocated }));
  return [...receipts, ...notes].filter((c) => c.available > 0).sort((a, b) => a.date.localeCompare(b.date));
}

function vendorCredits(s: AccountsState, vendorId: string): AvailableCredit[] {
  const payments = s.payments
    .filter((p) => p.vendorId === vendorId && p.status === 'POSTED')
    .map((p) => ({ source: 'PAYMENT' as const, id: p.id, number: p.number, date: p.date, available: p.amount - sumFils(p.allocations.map((a) => a.amount)) }));
  const returns = s.purchaseReturns
    .filter((r) => r.vendorId === vendorId && r.status === 'POSTED')
    .map((r) => ({ source: 'PURCHASE_RETURN' as const, id: r.id, number: r.number, date: r.date, available: r.total - r.allocated }));
  return [...payments, ...returns].filter((c) => c.available > 0).sort((a, b) => a.date.localeCompare(b.date));
}

/** Adds to an allocation list, merging with an existing line for the same document. */
function addAllocation(list: Array<{ documentId: string; documentNumber: string; amount: Fils }>, documentId: string, documentNumber: string, amount: Fils) {
  const existing = list.find((a) => a.documentId === documentId);
  if (existing) existing.amount += amount;
  else list.push({ documentId, documentNumber, amount });
}

export const creditService = {
  async forCustomer(customerId: string): Promise<AvailableCredit[]> {
    assertFeatureEnabled('accounts.sales');
    await sleep(120);
    return customerCredits(readState(), customerId);
  },

  async forVendor(vendorId: string): Promise<AvailableCredit[]> {
    assertFeatureEnabled('accounts.purchases');
    await sleep(120);
    return vendorCredits(readState(), vendorId);
  },

  async apply(input: ApplyCreditInput): Promise<void> {
    const customerSide = input.source === 'RECEIPT' || input.source === 'CREDIT_NOTE';
    assertFeatureEnabled(customerSide ? 'accounts.sales' : 'accounts.purchases');
    await sleep(250);
    transact((s) => {
      if (!(input.amount > 0)) throw new Error('Amount must be more than zero');
      if (customerSide) {
        const inv = s.invoices.find((i) => i.id === input.documentId);
        if (!inv || inv.status !== 'POSTED') throw new Error('Choose a posted invoice');
        const credit = customerCredits(s, inv.customerId).find((c) => c.id === input.sourceId && c.source === input.source);
        if (!credit) throw new Error('That credit is not available for this customer');
        if (input.amount > credit.available) throw new Error(`Only ${formatKwd(credit.available)} of ${credit.number} is unused`);
        if (input.amount > inv.total - inv.paid) throw new Error(`${inv.number}: only ${formatKwd(inv.total - inv.paid)} is outstanding`);
        if (input.source === 'RECEIPT') {
          addAllocation(s.receipts.find((r) => r.id === input.sourceId)!.allocations, inv.id, inv.number, input.amount);
        } else {
          const note = s.creditNotes.find((c) => c.id === input.sourceId)!;
          note.applications = note.applications ?? [];
          addAllocation(note.applications, inv.id, inv.number, input.amount);
          note.allocated += input.amount;
        }
        inv.paid += input.amount;
        logActivity({ action: 'UPDATED', module: 'Accounts', target: `Invoice ${inv.number}`, details: `${formatKwd(input.amount)} applied from ${credit.number}` });
      } else {
        const bill = s.bills.find((b) => b.id === input.documentId);
        if (!bill || bill.status !== 'POSTED') throw new Error('Choose a posted bill');
        const credit = vendorCredits(s, bill.vendorId).find((c) => c.id === input.sourceId && c.source === input.source);
        if (!credit) throw new Error('That credit is not available for this vendor');
        if (input.amount > credit.available) throw new Error(`Only ${formatKwd(credit.available)} of ${credit.number} is unused`);
        if (input.amount > bill.total - bill.paid) throw new Error(`${bill.number}: only ${formatKwd(bill.total - bill.paid)} is outstanding`);
        if (input.source === 'PAYMENT') {
          addAllocation(s.payments.find((p) => p.id === input.sourceId)!.allocations, bill.id, bill.number, input.amount);
        } else {
          const ret = s.purchaseReturns.find((r) => r.id === input.sourceId)!;
          ret.applications = ret.applications ?? [];
          addAllocation(ret.applications, bill.id, bill.number, input.amount);
          ret.allocated += input.amount;
        }
        bill.paid += input.amount;
        logActivity({ action: 'UPDATED', module: 'Accounts', target: `Bill ${bill.number}`, details: `${formatKwd(input.amount)} applied from ${credit.number}` });
      }
    });
  },
};
