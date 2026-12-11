import type {
  ExpenseLine,
  JournalLine,
  OpenDocument,
  PurchaseBill,
  PurchaseBillInput,
  PurchaseReturn,
  PurchaseReturnInput,
  Vendor,
  VendorPayment,
  VendorPaymentInput,
} from '@/types/accounts';
import { formatKwd, formatQty, sumFils, valueOf, type Fils } from '@/lib/money';
import { sleep } from '@/lib/utils';
import { todayISO } from '@/utils/date';
import { logActivity } from '../activityLog.service';
import { assertFeatureEnabled } from '../module.service';
import {
  accountById,
  assertOpenPeriod,
  buildLines,
  daysBetween,
  itemById,
  linesTotal,
  newId,
  nextNumber,
  paymentStatus,
  post,
  reverseEntries,
  stockIn,
  stockOut,
  stockOutAtCost,
  systemAccount,
} from './engine';
import { actorName, readState, transact, type AccountsState } from './store';

/**
 * Purchases: vendor bills, purchase returns (vendor credits) and vendor payments.
 * Posting rules are listed in docs/ACCOUNTS_API.md § 7.
 */

const guard = () => assertFeatureEnabled('accounts.purchases');

function audit(action: string, target: string, details = '') {
  logActivity({ action, module: 'Accounts', target, details });
}

function vendorOf(state: AccountsState, id: string): Vendor {
  const v = state.vendors.find((x) => x.id === id);
  if (!v) throw new Error('Vendor not found');
  return v;
}

function assertJob(state: AccountsState, jobId?: string) {
  if (!jobId) return;
  const job = state.jobs.find((j) => j.id === jobId);
  if (!job) throw new Error('Job not found');
  if (job.status !== 'OPEN') throw new Error(`Job ${job.code} is closed`);
}

function findBill(state: AccountsState, id: string): PurchaseBill {
  const bill = state.bills.find((b) => b.id === id);
  if (!bill) throw new Error('Bill not found');
  return bill;
}

/** Accounts a bill's expense line may post to: active, non-group expense or asset accounts that no document posts to by itself. */
export function isExpenseTarget(a: { isGroup: boolean; status: string; type: string; systemKey?: string; isBank?: boolean; isCash?: boolean }): boolean {
  const reserved = ['RECEIVABLES', 'PAYABLES', 'INVENTORY', 'OPENING_EQUITY', 'RETAINED_EARNINGS'];
  return !a.isGroup && a.status === 'ACTIVE' && (a.type === 'EXPENSE' || a.type === 'ASSET') &&
    !reserved.includes(a.systemKey ?? '') && !a.isBank && !a.isCash;
}

function buildExpenseLines(state: AccountsState, inputs: PurchaseBillInput['expenseLines']): ExpenseLine[] {
  return inputs.map((input, i) => {
    const account = accountById(state, input.accountId);
    if (!isExpenseTarget(account)) throw new Error(`Expense line ${i + 1}: "${account.name}" cannot take a bill expense`);
    if (!(input.amount > 0)) throw new Error(`Expense line ${i + 1}: amount must be more than zero`);
    const description = input.description.trim();
    if (!description) throw new Error(`Expense line ${i + 1}: add a description`);
    return { id: `ex-${i + 1}`, accountId: account.id, accountCode: account.code, accountName: account.name, description, amount: input.amount };
  });
}

// ── Bills ────────────────────────────────────────────────────────────────────

export interface BillView extends PurchaseBill {
  paymentStatus: ReturnType<typeof paymentStatus> | 'DRAFT' | 'CANCELLED';
  balance: Fils;
}

function toView(bill: PurchaseBill): BillView {
  return {
    ...bill,
    expenseLines: bill.expenseLines ?? [],
    paymentStatus: bill.status === 'POSTED' ? paymentStatus(bill.total, bill.paid, bill.dueDate) : bill.status,
    balance: bill.status === 'POSTED' ? bill.total - bill.paid : 0,
  };
}

/** Builds and checks the bill's lines from the form input; shared by create and update. */
function billContent(s: AccountsState, input: PurchaseBillInput) {
  const vendor = vendorOf(s, input.vendorId);
  if (vendor.status !== 'ACTIVE') throw new Error(`${vendor.name} is inactive`);
  assertJob(s, input.jobId);
  if (input.dueDate < input.date) throw new Error('Due date cannot be before the bill date');
  if (input.lines.length === 0 && input.expenseLines.length === 0) throw new Error('Add at least one item or expense line');
  const lines = input.lines.length ? buildLines(s, input.lines) : [];
  const expenseLines = buildExpenseLines(s, input.expenseLines);
  return {
    vendorId: vendor.id,
    vendorRef: input.vendorRef?.trim() || undefined,
    date: input.date,
    dueDate: input.dueDate,
    jobId: input.jobId || undefined,
    reference: input.reference,
    notes: input.notes,
    lines,
    expenseLines,
    total: linesTotal(lines) + sumFils(expenseLines.map((e) => e.amount)),
  };
}

/**
 * Purchase bill posting:
 *   Dr Inventory                     stock lines (received at the bill rate; re-averages cost)
 *   Dr Direct job expenses           service lines
 *   Dr <chosen account>              expense lines
 *   Cr Payables (vendor)             total
 */
function postBill(s: AccountsState, bill: PurchaseBill) {
  assertOpenPeriod(s, bill.date);
  if (bill.total <= 0) throw new Error('A bill total must be more than zero');
  const vendor = vendorOf(s, bill.vendorId);
  // The same vendor invoice entered twice is almost always a mistake.
  if (bill.vendorRef) {
    const dup = s.bills.find(
      (b) => b.id !== bill.id && b.vendorId === vendor.id && b.status === 'POSTED' && b.vendorRef?.toLowerCase() === bill.vendorRef!.toLowerCase()
    );
    if (dup) throw new Error(`Vendor invoice ${bill.vendorRef} from ${vendor.name} is already entered as ${dup.number}`);
  }
  bill.number = nextNumber(s, 'PURCHASE_BILL');
  const meta = { date: bill.date, docType: 'PURCHASE_BILL' as const, sourceId: bill.id, number: bill.number, partyName: vendor.name };

  const jl: JournalLine[] = [];
  let stockValue = 0;
  for (const l of bill.lines) {
    const item = itemById(s, l.itemId);
    if (item.kind === 'STOCK') {
      l.unitCost = l.rate;
      stockIn(s, item, l.qty, l.rate, meta);
      stockValue += l.amount;
    } else {
      jl.push({ accountId: systemAccount(s, 'PURCHASES_EXPENSE').id, debit: l.amount, credit: 0, jobId: bill.jobId, memo: l.itemCode });
    }
  }
  if (stockValue) jl.unshift({ accountId: systemAccount(s, 'INVENTORY').id, debit: stockValue, credit: 0, memo: 'Goods received' });
  for (const e of bill.expenseLines ?? []) {
    jl.push({ accountId: e.accountId, debit: e.amount, credit: 0, jobId: bill.jobId, memo: e.description });
  }
  jl.push({ accountId: systemAccount(s, 'PAYABLES').id, debit: 0, credit: bill.total, vendorId: vendor.id, jobId: bill.jobId });
  post(s, { ...meta, narration: `Purchase bill from ${vendor.name}${bill.vendorRef ? ` (${bill.vendorRef})` : ''}`, createdBy: actorName(), lines: jl });
  bill.status = 'POSTED';
  bill.postedAt = new Date().toISOString();
  audit('CREATED', `Bill ${bill.number}`, `${vendor.name}, ${formatKwd(bill.total)}`);
}

export const billService = {
  async list(params?: { vendorId?: string; status?: string; jobId?: string; search?: string; from?: string; to?: string }): Promise<BillView[]> {
    guard();
    await sleep(200);
    const q = params?.search?.trim().toLowerCase();
    return readState()
      .bills.map(toView)
      .filter(
        (v) =>
          (!params?.vendorId || v.vendorId === params.vendorId) &&
          (!params?.jobId || v.jobId === params.jobId) &&
          (!params?.status || v.paymentStatus === params.status || v.status === params.status) &&
          (!params?.from || v.date >= params.from) &&
          (!params?.to || v.date <= params.to) &&
          (!q || v.number.toLowerCase().includes(q) || (v.vendorRef ?? '').toLowerCase().includes(q) || (v.reference ?? '').toLowerCase().includes(q))
      )
      .sort((a, b) => b.date.localeCompare(a.date) || b.number.localeCompare(a.number));
  },

  async get(id: string): Promise<BillView> {
    guard();
    await sleep(120);
    return toView(findBill(readState(), id));
  },

  async create(input: PurchaseBillInput, opts: { post: boolean }): Promise<PurchaseBill> {
    guard();
    await sleep(350);
    return transact((s) => {
      const bill: PurchaseBill = {
        id: newId(s, 'pb'),
        number: '',
        ...billContent(s, input),
        status: 'DRAFT',
        paid: 0,
        createdAt: new Date().toISOString(),
        createdBy: actorName(),
      };
      s.bills.push(bill);
      if (opts.post) postBill(s, bill);
      else audit('CREATED', 'Draft purchase bill', formatKwd(bill.total));
      return bill;
    });
  },

  async update(id: string, input: PurchaseBillInput, opts: { post: boolean }): Promise<PurchaseBill> {
    guard();
    await sleep(350);
    return transact((s) => {
      const bill = findBill(s, id);
      if (bill.status !== 'DRAFT') throw new Error('Only draft bills can be edited. Cancel a posted bill and enter it again.');
      Object.assign(bill, billContent(s, input));
      if (opts.post) postBill(s, bill);
      return bill;
    });
  },

  async post(id: string): Promise<PurchaseBill> {
    guard();
    await sleep(350);
    return transact((s) => {
      const bill = findBill(s, id);
      if (bill.status !== 'DRAFT') throw new Error('Only draft bills can be posted');
      postBill(s, bill);
      return bill;
    });
  },

  async deleteDraft(id: string): Promise<void> {
    guard();
    await sleep(200);
    transact((s) => {
      const bill = findBill(s, id);
      if (bill.status !== 'DRAFT') throw new Error('Only drafts can be deleted. Cancel a posted bill instead.');
      s.bills = s.bills.filter((b) => b.id !== id);
    });
  },

  /** Reverses the postings and takes the received goods back out at the cost they came in at. */
  async cancel(id: string, reason: string): Promise<PurchaseBill> {
    guard();
    await sleep(350);
    return transact((s) => {
      const bill = findBill(s, id);
      if (bill.status !== 'POSTED') throw new Error('Only posted bills can be cancelled');
      if (bill.paid > 0) throw new Error('This bill has payments or returns against it. Cancel those first.');
      if (s.purchaseReturns.some((r) => r.billId === id && r.status === 'POSTED')) throw new Error('Cancel the purchase returns linked to this bill first');
      if (reason.trim().length < 3) throw new Error('Give a reason for cancelling');
      assertOpenPeriod(s, todayISO());
      const vendor = vendorOf(s, bill.vendorId);
      for (const l of bill.lines) {
        stockOutAtCost(s, itemById(s, l.itemId), l.qty, l.unitCost ?? l.rate, {
          date: todayISO(), docType: 'PURCHASE_BILL', sourceId: bill.id, number: `${bill.number} (cancelled)`, partyName: vendor.name,
        });
      }
      reverseEntries(s, bill.id, bill.number, actorName());
      bill.status = 'CANCELLED';
      bill.cancelledAt = new Date().toISOString();
      bill.cancelReason = reason.trim();
      audit('CANCELLED', `Bill ${bill.number}`, reason.trim());
      return bill;
    });
  },

  /** Unpaid posted bills of a vendor, oldest first (for payments and returns). */
  async openForVendor(vendorId: string): Promise<OpenDocument[]> {
    guard();
    await sleep(150);
    return openBills(readState(), vendorId);
  },
};

export function openBills(s: AccountsState, vendorId?: string, asOf = todayISO()): OpenDocument[] {
  return s.bills
    .filter((b) => b.status === 'POSTED' && b.total > b.paid && (!vendorId || b.vendorId === vendorId) && b.date <= asOf)
    .sort((a, b) => a.date.localeCompare(b.date) || a.number.localeCompare(b.number))
    .map((b) => ({
      id: b.id,
      number: b.number,
      date: b.date,
      dueDate: b.dueDate,
      total: b.total,
      paid: b.paid,
      balance: b.total - b.paid,
      daysOverdue: Math.max(0, daysBetween(b.dueDate, asOf)),
    }));
}

// ── Purchase returns (vendor credits) ────────────────────────────────────────

export const purchaseReturnService = {
  async list(params?: { vendorId?: string; billId?: string }): Promise<PurchaseReturn[]> {
    guard();
    await sleep(180);
    return readState()
      .purchaseReturns.filter((r) => (!params?.vendorId || r.vendorId === params.vendorId) && (!params?.billId || r.billId === params.billId))
      .sort((a, b) => b.date.localeCompare(a.date) || b.number.localeCompare(a.number));
  },

  async get(id: string): Promise<PurchaseReturn> {
    guard();
    await sleep(120);
    const r = readState().purchaseReturns.find((x) => x.id === id);
    if (!r) throw new Error('Purchase return not found');
    return r;
  },

  /**
   * Purchase return posting:
   *   Dr Payables (vendor)             total (what the vendor credits us)
   *   Cr Inventory                     stock lines at the cost they came in at
   *   Cr Direct job expenses           service lines
   *   Cr/Dr Stock adjustments          any difference between the credit and that cost
   * Then matched against the linked bill; any excess stays as credit with the vendor.
   */
  async create(input: PurchaseReturnInput): Promise<PurchaseReturn> {
    guard();
    await sleep(350);
    return transact((s) => {
      const vendor = vendorOf(s, input.vendorId);
      assertJob(s, input.jobId);
      assertOpenPeriod(s, input.date);
      const lines = buildLines(s, input.lines);
      const bill = input.billId ? findBill(s, input.billId) : undefined;
      if (bill) {
        if (bill.vendorId !== vendor.id) throw new Error('That bill belongs to another vendor');
        if (bill.status !== 'POSTED') throw new Error('Returns can only be made against posted bills');
        // Cannot return more than was billed (minus earlier returns).
        for (const l of lines) {
          const billed = sumFils(bill.lines.filter((x) => x.itemId === l.itemId).map((x) => x.qty));
          if (!billed) throw new Error(`${l.itemCode} is not on bill ${bill.number}`);
          const returned = sumFils(
            s.purchaseReturns.filter((r) => r.billId === bill.id && r.status === 'POSTED').flatMap((r) => r.lines).filter((x) => x.itemId === l.itemId).map((x) => x.qty)
          );
          if (l.qty + returned > billed) throw new Error(`${l.itemCode}: only ${formatQty(billed - returned)} ${l.uom} can still be returned on ${bill.number}`);
        }
      }
      const total = linesTotal(lines);
      if (total <= 0) throw new Error('A return total must be more than zero');

      const doc: PurchaseReturn = {
        id: newId(s, 'pr'),
        number: nextNumber(s, 'PURCHASE_RETURN'),
        vendorId: vendor.id,
        billId: bill?.id,
        date: input.date,
        jobId: input.jobId || bill?.jobId,
        reference: input.reference,
        notes: input.notes,
        lines,
        total,
        allocated: 0,
        status: 'POSTED',
        createdAt: new Date().toISOString(),
        createdBy: actorName(),
        postedAt: new Date().toISOString(),
      };
      const meta = { date: doc.date, docType: 'PURCHASE_RETURN' as const, sourceId: doc.id, number: doc.number, partyName: vendor.name };
      const jl: JournalLine[] = [
        { accountId: systemAccount(s, 'PAYABLES').id, debit: total, credit: 0, vendorId: vendor.id, jobId: doc.jobId },
      ];
      let stockValue = 0;
      let stockAmount = 0;
      for (const l of doc.lines) {
        const item = itemById(s, l.itemId);
        if (item.kind === 'STOCK') {
          // Goods leave at the cost they arrived at on the linked bill; otherwise at the current average.
          const billCost = bill?.lines.find((x) => x.itemId === l.itemId)?.unitCost;
          if (billCost !== undefined) {
            stockOutAtCost(s, item, l.qty, billCost, meta);
            l.unitCost = billCost;
          } else {
            l.unitCost = stockOut(s, item, l.qty, meta);
          }
          stockValue += valueOf(l.qty, l.unitCost);
          stockAmount += l.amount;
        } else {
          jl.push({ accountId: systemAccount(s, 'PURCHASES_EXPENSE').id, debit: 0, credit: l.amount, jobId: doc.jobId, memo: l.itemCode });
        }
      }
      if (stockValue) jl.push({ accountId: systemAccount(s, 'INVENTORY').id, debit: 0, credit: stockValue, memo: 'Returned to vendor' });
      const difference = stockAmount - stockValue;
      if (difference) {
        jl.push({
          accountId: systemAccount(s, 'STOCK_ADJUSTMENT').id,
          debit: difference < 0 ? -difference : 0,
          credit: difference > 0 ? difference : 0,
          memo: 'Return price differs from cost',
        });
      }
      post(s, { ...meta, narration: `Purchase return to ${vendor.name}`, createdBy: actorName(), lines: jl });
      if (bill) {
        const amount = Math.min(total, bill.total - bill.paid);
        bill.paid += amount;
        doc.allocated = amount;
      }
      s.purchaseReturns.push(doc);
      audit('CREATED', `Purchase return ${doc.number}`, `${vendor.name}, ${formatKwd(total)}`);
      return doc;
    });
  },

  async cancel(id: string, reason: string): Promise<PurchaseReturn> {
    guard();
    await sleep(300);
    return transact((s) => {
      const doc = s.purchaseReturns.find((x) => x.id === id);
      if (!doc) throw new Error('Purchase return not found');
      if (doc.status !== 'POSTED') throw new Error('Only posted returns can be cancelled');
      if (reason.trim().length < 3) throw new Error('Give a reason for cancelling');
      const vendor = vendorOf(s, doc.vendorId);
      reverseEntries(s, doc.id, doc.number, actorName());
      for (const l of doc.lines) {
        stockIn(s, itemById(s, l.itemId), l.qty, l.unitCost ?? l.rate, {
          date: todayISO(), docType: 'PURCHASE_RETURN', sourceId: doc.id, number: `${doc.number} (cancelled)`, partyName: vendor.name,
        });
      }
      // Give back what was taken off bills: the linked one, then any applied later.
      const applied = sumFils((doc.applications ?? []).map((x) => x.amount));
      for (const x of doc.applications ?? []) findBill(s, x.documentId).paid -= x.amount;
      if (doc.billId && doc.allocated - applied) findBill(s, doc.billId).paid -= doc.allocated - applied;
      doc.allocated = 0;
      doc.applications = [];
      doc.status = 'CANCELLED';
      doc.cancelledAt = new Date().toISOString();
      doc.cancelReason = reason.trim();
      audit('CANCELLED', `Purchase return ${doc.number}`, reason.trim());
      return doc;
    });
  },
};

// ── Vendor payments ──────────────────────────────────────────────────────────

export const vendorPaymentService = {
  async list(params?: { vendorId?: string; from?: string; to?: string }): Promise<VendorPayment[]> {
    guard();
    await sleep(180);
    return readState()
      .payments.filter(
        (p) => (!params?.vendorId || p.vendorId === params.vendorId) && (!params?.from || p.date >= params.from) && (!params?.to || p.date <= params.to)
      )
      .sort((a, b) => b.date.localeCompare(a.date) || b.number.localeCompare(a.number));
  },

  async get(id: string): Promise<VendorPayment> {
    guard();
    await sleep(120);
    const p = readState().payments.find((x) => x.id === id);
    if (!p) throw new Error('Payment not found');
    return p;
  },

  /**
   * Vendor payment posting:
   *   Dr Payables (vendor)             amount
   *   Cr Cash or Bank                  amount
   * Allocations mark bills paid / partially paid; the rest is an advance to the vendor.
   */
  async create(input: VendorPaymentInput): Promise<VendorPayment> {
    guard();
    await sleep(350);
    return transact((s) => {
      const vendor = vendorOf(s, input.vendorId);
      assertOpenPeriod(s, input.date);
      if (!(input.amount > 0)) throw new Error('Amount must be more than zero');
      const account = accountById(s, input.accountId);
      if (input.method === 'CASH' && !account.isCash) throw new Error('Choose a cash account');
      if (input.method === 'BANK' && !account.isBank) throw new Error('Choose a bank account');
      const allocations = input.allocations.filter((a) => a.amount > 0);
      const allocatedTotal = sumFils(allocations.map((a) => a.amount));
      if (allocatedTotal > input.amount) throw new Error(`Allocated ${formatKwd(allocatedTotal)} is more than the amount paid`);
      const resolved = allocations.map((a) => {
        const bill = findBill(s, a.documentId);
        if (bill.vendorId !== vendor.id) throw new Error(`${bill.number} belongs to another vendor`);
        if (bill.status !== 'POSTED') throw new Error(`${bill.number || 'Draft'} is not a posted bill`);
        if (a.amount > bill.total - bill.paid) throw new Error(`${bill.number}: only ${formatKwd(bill.total - bill.paid)} is outstanding`);
        return { bill, amount: a.amount };
      });

      const docType = input.method === 'CASH' ? 'CASH_PAYMENT' : 'BANK_PAYMENT';
      const payment: VendorPayment = {
        id: newId(s, 'vp'),
        number: nextNumber(s, docType),
        date: input.date,
        vendorId: vendor.id,
        method: input.method,
        accountId: account.id,
        amount: input.amount,
        reference: input.reference,
        notes: input.notes,
        allocations: resolved.map(({ bill, amount }) => ({ documentId: bill.id, documentNumber: bill.number, amount })),
        status: 'POSTED',
        createdAt: new Date().toISOString(),
        createdBy: actorName(),
      };
      post(s, {
        date: payment.date,
        docType,
        sourceId: payment.id,
        number: payment.number,
        narration: `Payment to ${vendor.name}${input.reference ? ` (${input.reference})` : ''}`,
        createdBy: actorName(),
        lines: [
          { accountId: systemAccount(s, 'PAYABLES').id, debit: input.amount, credit: 0, vendorId: vendor.id },
          { accountId: account.id, debit: 0, credit: input.amount },
        ],
      });
      for (const { bill, amount } of resolved) bill.paid += amount;
      s.payments.push(payment);
      audit('CREATED', `Payment ${payment.number}`, `${vendor.name}, ${formatKwd(payment.amount)}`);
      return payment;
    });
  },

  async cancel(id: string, reason: string): Promise<VendorPayment> {
    guard();
    await sleep(300);
    return transact((s) => {
      const p = s.payments.find((x) => x.id === id);
      if (!p) throw new Error('Payment not found');
      if (p.status !== 'POSTED') throw new Error('Only posted payments can be cancelled');
      if (reason.trim().length < 3) throw new Error('Give a reason for cancelling');
      const entry = s.entries.find((e) => e.sourceId === p.id && !e.reversalOf);
      if (entry?.clearedOn?.[p.accountId]) throw new Error('This payment is reconciled with a bank statement. Un-reconcile it first.');
      reverseEntries(s, p.id, p.number, actorName());
      for (const a of p.allocations) findBill(s, a.documentId).paid -= a.amount;
      p.status = 'CANCELLED';
      p.cancelledAt = new Date().toISOString();
      audit('CANCELLED', `Payment ${p.number}`, reason.trim());
      return p;
    });
  },
};
