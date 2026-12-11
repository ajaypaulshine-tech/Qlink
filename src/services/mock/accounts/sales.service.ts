import type {
  CreditNote,
  CreditNoteInput,
  Customer,
  DeliveryNote,
  DeliveryNoteInput,
  DocLine,
  JournalLine,
  OpenDocument,
  Quotation,
  QuotationStatus,
  Receipt,
  ReceiptInput,
  SalesDocInput,
  SalesInvoice,
} from '@/types/accounts';
import { formatKwd, formatQty, sumFils, valueOf, type Fils, type Qty } from '@/lib/money';
import { sleep } from '@/lib/utils';
import { todayISO } from '@/utils/date';
import { logActivity } from '../activityLog.service';
import { assertFeatureEnabled } from '../module.service';
import {
  accountById,
  addDays,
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
 * Sales: quotations, invoices, delivery notes, credit notes (sales returns) and customer receipts.
 * Posting rules are listed in docs/ACCOUNTS_API.md § Posting rules.
 */

const guard = () => assertFeatureEnabled('accounts.sales');

function audit(action: string, target: string, details = '') {
  logActivity({ action, module: 'Accounts', target, details });
}

function customerOf(state: AccountsState, id: string): Customer {
  const c = state.customers.find((x) => x.id === id);
  if (!c) throw new Error('Customer not found');
  return c;
}

function assertJob(state: AccountsState, jobId?: string) {
  if (!jobId) return;
  const job = state.jobs.find((j) => j.id === jobId);
  if (!job) throw new Error('Job not found');
  if (job.status !== 'OPEN') throw new Error(`Job ${job.code} is closed`);
}

function findInvoice(state: AccountsState, id: string): SalesInvoice {
  const inv = state.invoices.find((i) => i.id === id);
  if (!inv) throw new Error('Invoice not found');
  return inv;
}

/** Estimated cost per unit for a quotation line: current average cost, or the purchase price. */
function estimateCost(state: AccountsState, itemId: string): Fils {
  const item = itemById(state, itemId);
  return item.kind === 'STOCK' && item.avgCost ? item.avgCost : item.purchasePrice;
}

// ── Quotations ───────────────────────────────────────────────────────────────

export const quotationService = {
  async list(params?: { customerId?: string; status?: QuotationStatus; search?: string }): Promise<Quotation[]> {
    guard();
    await sleep(200);
    const q = params?.search?.trim().toLowerCase();
    return readState()
      .quotations.filter(
        (d) =>
          (!params?.customerId || d.customerId === params.customerId) &&
          (!params?.status || d.status === params.status) &&
          (!q || d.number.toLowerCase().includes(q) || (d.reference ?? '').toLowerCase().includes(q))
      )
      .sort((a, b) => b.date.localeCompare(a.date) || b.number.localeCompare(a.number));
  },

  async get(id: string): Promise<Quotation> {
    guard();
    await sleep(120);
    const d = readState().quotations.find((x) => x.id === id);
    if (!d) throw new Error('Quotation not found');
    return d;
  },

  /** Quotations are numbered when saved; they never post to the ledger. */
  async create(input: SalesDocInput): Promise<Quotation> {
    guard();
    await sleep(300);
    return transact((s) => {
      customerOf(s, input.customerId);
      assertJob(s, input.jobId);
      if (input.dueDate < input.date) throw new Error('Valid-until cannot be before the quotation date');
      const lines = buildLines(s, input.lines).map((l) => ({ ...l, estUnitCost: estimateCost(s, l.itemId) }));
      const doc: Quotation = {
        id: newId(s, 'qt'),
        number: nextNumber(s, 'QUOTATION'),
        customerId: input.customerId,
        date: input.date,
        validUntil: input.dueDate,
        jobId: input.jobId || undefined,
        reference: input.reference,
        notes: input.notes,
        lines,
        total: linesTotal(lines),
        status: 'DRAFT',
        createdAt: new Date().toISOString(),
        createdBy: actorName(),
      };
      s.quotations.push(doc);
      audit('CREATED', `Quotation ${doc.number}`, formatKwd(doc.total));
      return doc;
    });
  },

  async update(id: string, input: SalesDocInput): Promise<Quotation> {
    guard();
    await sleep(300);
    return transact((s) => {
      const doc = s.quotations.find((x) => x.id === id);
      if (!doc) throw new Error('Quotation not found');
      if (doc.status === 'CONVERTED') throw new Error('A converted quotation cannot be edited');
      customerOf(s, input.customerId);
      assertJob(s, input.jobId);
      const lines = buildLines(s, input.lines).map((l) => ({ ...l, estUnitCost: estimateCost(s, l.itemId) }));
      Object.assign(doc, {
        customerId: input.customerId,
        date: input.date,
        validUntil: input.dueDate,
        jobId: input.jobId || undefined,
        reference: input.reference,
        notes: input.notes,
        lines,
        total: linesTotal(lines),
      });
      audit('UPDATED', `Quotation ${doc.number}`);
      return doc;
    });
  },

  async setStatus(id: string, status: Exclude<QuotationStatus, 'CONVERTED'>): Promise<Quotation> {
    guard();
    await sleep(200);
    return transact((s) => {
      const doc = s.quotations.find((x) => x.id === id);
      if (!doc) throw new Error('Quotation not found');
      if (doc.status === 'CONVERTED') throw new Error('This quotation has already been converted');
      doc.status = status;
      audit('UPDATED', `Quotation ${doc.number}`, `Marked ${status.toLowerCase()}`);
      return doc;
    });
  },

  /** One click: copies customer, job and lines into a draft invoice (BR-SAL-02). */
  async convertToInvoice(id: string): Promise<SalesInvoice> {
    guard();
    await sleep(350);
    return transact((s) => {
      const q = s.quotations.find((x) => x.id === id);
      if (!q) throw new Error('Quotation not found');
      if (q.status === 'CONVERTED') throw new Error('This quotation has already been converted');
      if (q.status === 'REJECTED') throw new Error('A rejected quotation cannot be invoiced');
      const customer = customerOf(s, q.customerId);
      const date = todayISO();
      const lines = buildLines(s, q.lines.map((l) => ({ itemId: l.itemId, qty: l.qty, rate: l.rate })));
      const invoice: SalesInvoice = {
        id: newId(s, 'inv'),
        number: '',
        customerId: q.customerId,
        date,
        dueDate: addDays(date, customer.paymentTermsDays),
        jobId: q.jobId,
        reference: q.reference ?? q.number,
        notes: q.notes,
        lines,
        total: linesTotal(lines),
        status: 'DRAFT',
        quotationId: q.id,
        paid: 0,
        createdAt: new Date().toISOString(),
        createdBy: actorName(),
      };
      s.invoices.push(invoice);
      q.status = 'CONVERTED';
      q.invoiceId = invoice.id;
      audit('CREATED', `Draft invoice from ${q.number}`);
      return invoice;
    });
  },
};

// ── Invoices ─────────────────────────────────────────────────────────────────

export interface InvoiceView extends SalesInvoice {
  paymentStatus: ReturnType<typeof paymentStatus> | 'DRAFT' | 'CANCELLED';
  balance: Fils;
  /** Selling amount minus cost, per the costs captured at posting (estimated for drafts). */
  margin: Fils;
  cost: Fils;
}

function lineCost(s: AccountsState, l: DocLine): Fils {
  const unit = l.unitCost ?? estimateCost(s, l.itemId);
  return valueOf(l.qty, unit);
}

function toView(s: AccountsState, inv: SalesInvoice): InvoiceView {
  const cost = sumFils(inv.lines.map((l) => lineCost(s, l)));
  return {
    ...inv,
    paymentStatus: inv.status === 'POSTED' ? paymentStatus(inv.total, inv.paid, inv.dueDate) : inv.status,
    balance: inv.status === 'POSTED' ? inv.total - inv.paid : 0,
    cost,
    margin: inv.total - cost,
  };
}

function validateInvoiceInput(s: AccountsState, input: SalesDocInput) {
  const customer = customerOf(s, input.customerId);
  if (customer.status !== 'ACTIVE') throw new Error(`${customer.name} is inactive`);
  assertJob(s, input.jobId);
  if (input.dueDate < input.date) throw new Error('Due date cannot be before the invoice date');
}

export const invoiceService = {
  async list(params?: { customerId?: string; status?: string; jobId?: string; search?: string; from?: string; to?: string }): Promise<InvoiceView[]> {
    guard();
    await sleep(200);
    const s = readState();
    const q = params?.search?.trim().toLowerCase();
    return s.invoices
      .map((inv) => toView(s, inv))
      .filter(
        (v) =>
          (!params?.customerId || v.customerId === params.customerId) &&
          (!params?.jobId || v.jobId === params.jobId) &&
          (!params?.status || v.paymentStatus === params.status || v.status === params.status) &&
          (!params?.from || v.date >= params.from) &&
          (!params?.to || v.date <= params.to) &&
          (!q || v.number.toLowerCase().includes(q) || (v.reference ?? '').toLowerCase().includes(q))
      )
      .sort((a, b) => b.date.localeCompare(a.date) || b.number.localeCompare(a.number));
  },

  async get(id: string): Promise<InvoiceView> {
    guard();
    await sleep(120);
    const s = readState();
    return toView(s, findInvoice(s, id));
  },

  async create(input: SalesDocInput, opts: { post: boolean }): Promise<SalesInvoice> {
    guard();
    await sleep(350);
    return transact((s) => {
      validateInvoiceInput(s, input);
      const lines = buildLines(s, input.lines);
      const inv: SalesInvoice = {
        id: newId(s, 'inv'),
        number: '',
        customerId: input.customerId,
        date: input.date,
        dueDate: input.dueDate,
        jobId: input.jobId || undefined,
        reference: input.reference,
        notes: input.notes,
        lines,
        total: linesTotal(lines),
        status: 'DRAFT',
        paid: 0,
        createdAt: new Date().toISOString(),
        createdBy: actorName(),
      };
      s.invoices.push(inv);
      if (opts.post) postInvoice(s, inv);
      else audit('CREATED', 'Draft sales invoice', formatKwd(inv.total));
      return inv;
    });
  },

  async update(id: string, input: SalesDocInput, opts: { post: boolean }): Promise<SalesInvoice> {
    guard();
    await sleep(350);
    return transact((s) => {
      const inv = findInvoice(s, id);
      if (inv.status !== 'DRAFT') throw new Error('Only draft invoices can be edited. Cancel a posted invoice and create a new one.');
      validateInvoiceInput(s, input);
      const lines = buildLines(s, input.lines);
      Object.assign(inv, {
        customerId: input.customerId,
        date: input.date,
        dueDate: input.dueDate,
        jobId: input.jobId || undefined,
        reference: input.reference,
        notes: input.notes,
        lines,
        total: linesTotal(lines),
      });
      if (opts.post) postInvoice(s, inv);
      return inv;
    });
  },

  async post(id: string): Promise<SalesInvoice> {
    guard();
    await sleep(350);
    return transact((s) => {
      const inv = findInvoice(s, id);
      if (inv.status !== 'DRAFT') throw new Error('Only draft invoices can be posted');
      postInvoice(s, inv);
      return inv;
    });
  },

  async deleteDraft(id: string): Promise<void> {
    guard();
    await sleep(200);
    transact((s) => {
      const inv = findInvoice(s, id);
      if (inv.status !== 'DRAFT') throw new Error('Only drafts can be deleted. Cancel a posted invoice instead.');
      s.invoices = s.invoices.filter((i) => i.id !== id);
      const q = s.quotations.find((x) => x.invoiceId === id);
      if (q) {
        q.status = 'ACCEPTED';
        q.invoiceId = undefined;
      }
    });
  },

  /** Reverses the postings and puts sold stock back at the cost it left at. */
  async cancel(id: string, reason: string): Promise<SalesInvoice> {
    guard();
    await sleep(350);
    return transact((s) => {
      const inv = findInvoice(s, id);
      if (inv.status !== 'POSTED') throw new Error('Only posted invoices can be cancelled');
      if (inv.paid > 0) throw new Error('This invoice has payments or credit notes against it. Cancel those first.');
      if (s.creditNotes.some((c) => c.invoiceId === id && c.status === 'POSTED')) throw new Error('Cancel the credit notes linked to this invoice first');
      if (reason.trim().length < 3) throw new Error('Give a reason for cancelling');
      assertOpenPeriod(s, todayISO());
      reverseEntries(s, inv.id, inv.number, actorName());
      const customer = customerOf(s, inv.customerId);
      for (const l of inv.lines) {
        stockIn(s, itemById(s, l.itemId), l.qty, l.unitCost ?? 0, {
          date: todayISO(), docType: 'SALES_INVOICE', sourceId: inv.id, number: `${inv.number} (cancelled)`, partyName: customer.name,
        });
      }
      inv.status = 'CANCELLED';
      inv.cancelledAt = new Date().toISOString();
      inv.cancelReason = reason.trim();
      audit('CANCELLED', `Invoice ${inv.number}`, reason.trim());
      return inv;
    });
  },

  /** Unpaid posted invoices of a customer, oldest first (for receipts and credit notes). */
  async openForCustomer(customerId: string): Promise<OpenDocument[]> {
    guard();
    await sleep(150);
    return openInvoices(readState(), customerId);
  },
};

export function openInvoices(s: AccountsState, customerId?: string, asOf = todayISO()): OpenDocument[] {
  return s.invoices
    .filter((i) => i.status === 'POSTED' && i.total > i.paid && (!customerId || i.customerId === customerId) && i.date <= asOf)
    .sort((a, b) => a.date.localeCompare(b.date) || a.number.localeCompare(b.number))
    .map((i) => ({
      id: i.id,
      number: i.number,
      date: i.date,
      dueDate: i.dueDate,
      total: i.total,
      paid: i.paid,
      balance: i.total - i.paid,
      daysOverdue: Math.max(0, daysBetween(i.dueDate, asOf)),
    }));
}

/**
 * Sales invoice posting:
 *   Dr Receivables (customer)        total
 *   Cr Sales / Service income        per line
 *   Dr Cost of goods sold            stock lines at average cost
 *   Cr Inventory                     same
 */
function postInvoice(s: AccountsState, inv: SalesInvoice) {
  assertOpenPeriod(s, inv.date);
  if (inv.total <= 0) throw new Error('An invoice total must be more than zero');
  const customer = customerOf(s, inv.customerId);
  inv.number = nextNumber(s, 'SALES_INVOICE');
  const meta = { date: inv.date, docType: 'SALES_INVOICE' as const, sourceId: inv.id, number: inv.number, partyName: customer.name };

  const lines: JournalLine[] = [
    { accountId: systemAccount(s, 'RECEIVABLES').id, debit: inv.total, credit: 0, customerId: customer.id, jobId: inv.jobId },
  ];
  let cogs = 0;
  for (const l of inv.lines) {
    const item = itemById(s, l.itemId);
    const income = systemAccount(s, item.kind === 'STOCK' ? 'SALES' : 'SERVICE_INCOME').id;
    lines.push({ accountId: income, debit: 0, credit: l.amount, jobId: inv.jobId, memo: l.itemCode });
    l.unitCost = stockOut(s, item, l.qty, meta);
    if (item.kind === 'STOCK') cogs += valueOf(l.qty, l.unitCost);
  }
  if (cogs) {
    lines.push({ accountId: systemAccount(s, 'COGS').id, debit: cogs, credit: 0, jobId: inv.jobId, memo: 'Cost of goods sold' });
    lines.push({ accountId: systemAccount(s, 'INVENTORY').id, debit: 0, credit: cogs, memo: 'Cost of goods sold' });
  }
  post(s, { ...meta, narration: `Sales invoice to ${customer.name}`, createdBy: actorName(), lines });
  inv.status = 'POSTED';
  inv.postedAt = new Date().toISOString();
  audit('CREATED', `Invoice ${inv.number}`, `${customer.name}, ${formatKwd(inv.total)}`);
}

// ── Delivery notes ───────────────────────────────────────────────────────────

/** Quantity of each item already delivered against an invoice. */
function deliveredQty(s: AccountsState, invoiceId: string): Map<string, Qty> {
  const out = new Map<string, Qty>();
  for (const dn of s.deliveryNotes) {
    if (dn.invoiceId !== invoiceId) continue;
    for (const l of dn.lines) out.set(l.itemId, (out.get(l.itemId) ?? 0) + l.qty);
  }
  return out;
}

export const deliveryNoteService = {
  async list(params?: { invoiceId?: string; customerId?: string }): Promise<DeliveryNote[]> {
    guard();
    await sleep(180);
    return readState()
      .deliveryNotes.filter((d) => (!params?.invoiceId || d.invoiceId === params.invoiceId) && (!params?.customerId || d.customerId === params.customerId))
      .sort((a, b) => b.date.localeCompare(a.date) || b.number.localeCompare(a.number));
  },

  async get(id: string): Promise<DeliveryNote> {
    guard();
    await sleep(120);
    const dn = readState().deliveryNotes.find((d) => d.id === id);
    if (!dn) throw new Error('Delivery note not found');
    return dn;
  },

  /** What is still left to deliver on an invoice, per item. */
  async remaining(invoiceId: string): Promise<Array<{ itemId: string; itemCode: string; nameEn: string; nameAr: string; uom: string; invoiced: Qty; delivered: Qty }>> {
    guard();
    await sleep(120);
    const s = readState();
    const inv = findInvoice(s, invoiceId);
    const done = deliveredQty(s, invoiceId);
    const byItem = new Map<string, { itemId: string; itemCode: string; nameEn: string; nameAr: string; uom: string; invoiced: Qty; delivered: Qty }>();
    for (const l of inv.lines) {
      const item = itemById(s, l.itemId);
      if (item.kind !== 'STOCK') continue;
      const row = byItem.get(l.itemId) ?? { itemId: l.itemId, itemCode: l.itemCode, nameEn: l.nameEn, nameAr: l.nameAr, uom: l.uom, invoiced: 0, delivered: done.get(l.itemId) ?? 0 };
      row.invoiced += l.qty;
      byItem.set(l.itemId, row);
    }
    return [...byItem.values()];
  },

  /** Stock already left on the invoice; the note only documents the hand-over (no postings). */
  async create(input: DeliveryNoteInput): Promise<DeliveryNote> {
    guard();
    await sleep(300);
    return transact((s) => {
      const inv = findInvoice(s, input.invoiceId);
      if (inv.status !== 'POSTED') throw new Error('Delivery notes can only be made from posted invoices');
      const done = deliveredQty(s, inv.id);
      const lines = input.lines.filter((l) => l.qty > 0);
      if (lines.length === 0) throw new Error('Enter a quantity to deliver for at least one item');
      const dnLines = lines.map((l, i) => {
        const invoiced = sumFils(inv.lines.filter((x) => x.itemId === l.itemId).map((x) => x.qty));
        const left = invoiced - (done.get(l.itemId) ?? 0);
        const src = inv.lines.find((x) => x.itemId === l.itemId);
        if (!src) throw new Error('That item is not on the invoice');
        if (l.qty > left) throw new Error(`${src.itemCode}: only ${formatQty(left)} ${src.uom} left to deliver`);
        return { id: `ln-${i + 1}`, itemId: l.itemId, itemCode: src.itemCode, nameEn: src.nameEn, nameAr: src.nameAr, uom: src.uom, qty: l.qty };
      });
      const dn: DeliveryNote = {
        id: newId(s, 'dn'),
        number: nextNumber(s, 'DELIVERY_NOTE'),
        date: input.date,
        invoiceId: inv.id,
        customerId: inv.customerId,
        deliveryAddress: input.deliveryAddress,
        notes: input.notes,
        lines: dnLines,
        createdAt: new Date().toISOString(),
        createdBy: actorName(),
      };
      s.deliveryNotes.push(dn);
      audit('CREATED', `Delivery note ${dn.number}`, `for ${inv.number}`);
      return dn;
    });
  },
};

// ── Credit notes (sales returns) ─────────────────────────────────────────────

export const creditNoteService = {
  async list(params?: { customerId?: string; invoiceId?: string }): Promise<CreditNote[]> {
    guard();
    await sleep(180);
    return readState()
      .creditNotes.filter((c) => (!params?.customerId || c.customerId === params.customerId) && (!params?.invoiceId || c.invoiceId === params.invoiceId))
      .sort((a, b) => b.date.localeCompare(a.date) || b.number.localeCompare(a.number));
  },

  async get(id: string): Promise<CreditNote> {
    guard();
    await sleep(120);
    const c = readState().creditNotes.find((x) => x.id === id);
    if (!c) throw new Error('Credit note not found');
    return c;
  },

  /**
   * Sales return posting:
   *   Dr Sales returns                 total
   *   Cr Receivables (customer)        total
   *   Dr Inventory / Cr COGS           restocked items at the cost they were sold at
   * Then matched against the linked invoice; any excess stays as customer credit.
   */
  async create(input: CreditNoteInput): Promise<CreditNote> {
    guard();
    await sleep(350);
    return transact((s) => {
      const customer = customerOf(s, input.customerId);
      assertJob(s, input.jobId);
      assertOpenPeriod(s, input.date);
      const lines = buildLines(s, input.lines);
      const invoice = input.invoiceId ? findInvoice(s, input.invoiceId) : undefined;
      if (invoice) {
        if (invoice.customerId !== customer.id) throw new Error('That invoice belongs to another customer');
        if (invoice.status !== 'POSTED') throw new Error('Credit notes can only be raised against posted invoices');
        // Cannot return more than was invoiced (minus earlier returns).
        for (const l of lines) {
          const sold = sumFils(invoice.lines.filter((x) => x.itemId === l.itemId).map((x) => x.qty));
          if (!sold) throw new Error(`${l.itemCode} is not on invoice ${invoice.number}`);
          const returned = sumFils(
            s.creditNotes.filter((c) => c.invoiceId === invoice.id && c.status === 'POSTED').flatMap((c) => c.lines).filter((x) => x.itemId === l.itemId).map((x) => x.qty)
          );
          if (l.qty + returned > sold) throw new Error(`${l.itemCode}: only ${formatQty(sold - returned)} ${l.uom} can still be returned on ${invoice.number}`);
        }
      }
      const total = linesTotal(lines);
      if (total <= 0) throw new Error('A credit note total must be more than zero');

      const doc: CreditNote = {
        id: newId(s, 'cn'),
        number: nextNumber(s, 'SALES_RETURN'),
        customerId: customer.id,
        invoiceId: invoice?.id,
        date: input.date,
        jobId: input.jobId || invoice?.jobId,
        reference: input.reference,
        notes: input.notes,
        restock: input.restock,
        lines,
        total,
        allocated: 0,
        status: 'POSTED',
        createdAt: new Date().toISOString(),
        createdBy: actorName(),
        postedAt: new Date().toISOString(),
      };
      const meta = { date: doc.date, docType: 'SALES_RETURN' as const, sourceId: doc.id, number: doc.number, partyName: customer.name };
      const jl: JournalLine[] = [
        { accountId: systemAccount(s, 'SALES_RETURNS').id, debit: total, credit: 0, jobId: doc.jobId },
        { accountId: systemAccount(s, 'RECEIVABLES').id, debit: 0, credit: total, customerId: customer.id, jobId: doc.jobId },
      ];
      if (doc.restock) {
        let value = 0;
        for (const l of doc.lines) {
          const item = itemById(s, l.itemId);
          if (item.kind !== 'STOCK') continue;
          // Use the cost the goods left at on the linked invoice; otherwise the current average.
          l.unitCost = invoice?.lines.find((x) => x.itemId === l.itemId)?.unitCost ?? item.avgCost;
          stockIn(s, item, l.qty, l.unitCost, meta);
          value += valueOf(l.qty, l.unitCost);
        }
        if (value) {
          jl.push({ accountId: systemAccount(s, 'INVENTORY').id, debit: value, credit: 0, memo: 'Returned to stock' });
          jl.push({ accountId: systemAccount(s, 'COGS').id, debit: 0, credit: value, jobId: doc.jobId, memo: 'Returned to stock' });
        }
      }
      post(s, { ...meta, narration: `Sales return from ${customer.name}`, createdBy: actorName(), lines: jl });
      if (invoice) {
        const amount = Math.min(total, invoice.total - invoice.paid);
        invoice.paid += amount;
        doc.allocated = amount;
      }
      s.creditNotes.push(doc);
      audit('CREATED', `Credit note ${doc.number}`, `${customer.name}, ${formatKwd(total)}`);
      return doc;
    });
  },

  async cancel(id: string, reason: string): Promise<CreditNote> {
    guard();
    await sleep(300);
    return transact((s) => {
      const doc = s.creditNotes.find((x) => x.id === id);
      if (!doc) throw new Error('Credit note not found');
      if (doc.status !== 'POSTED') throw new Error('Only posted credit notes can be cancelled');
      if (reason.trim().length < 3) throw new Error('Give a reason for cancelling');
      const customer = customerOf(s, doc.customerId);
      reverseEntries(s, doc.id, doc.number, actorName());
      if (doc.restock) {
        for (const l of doc.lines) {
          stockOutAtCost(s, itemById(s, l.itemId), l.qty, l.unitCost ?? 0, {
            date: todayISO(), docType: 'SALES_RETURN', sourceId: doc.id, number: `${doc.number} (cancelled)`, partyName: customer.name,
          });
        }
      }
      // Give back what was taken off invoices: the linked one, then any applied later.
      const applied = sumFils((doc.applications ?? []).map((x) => x.amount));
      for (const x of doc.applications ?? []) findInvoice(s, x.documentId).paid -= x.amount;
      if (doc.invoiceId && doc.allocated - applied) findInvoice(s, doc.invoiceId).paid -= doc.allocated - applied;
      doc.allocated = 0;
      doc.applications = [];
      doc.status = 'CANCELLED';
      doc.cancelledAt = new Date().toISOString();
      doc.cancelReason = reason.trim();
      audit('CANCELLED', `Credit note ${doc.number}`, reason.trim());
      return doc;
    });
  },
};

// ── Receipts ─────────────────────────────────────────────────────────────────

export const receiptService = {
  async list(params?: { customerId?: string; from?: string; to?: string }): Promise<Receipt[]> {
    guard();
    await sleep(180);
    return readState()
      .receipts.filter(
        (r) => (!params?.customerId || r.customerId === params.customerId) && (!params?.from || r.date >= params.from) && (!params?.to || r.date <= params.to)
      )
      .sort((a, b) => b.date.localeCompare(a.date) || b.number.localeCompare(a.number));
  },

  async get(id: string): Promise<Receipt> {
    guard();
    await sleep(120);
    const r = readState().receipts.find((x) => x.id === id);
    if (!r) throw new Error('Receipt not found');
    return r;
  },

  /**
   * Customer receipt posting:
   *   Dr Cash or Bank                  amount
   *   Cr Receivables (customer)        amount
   * Allocations mark invoices paid / partially paid (BR-ACC-05); the rest stays on account.
   */
  async create(input: ReceiptInput): Promise<Receipt> {
    guard();
    await sleep(350);
    return transact((s) => {
      const customer = customerOf(s, input.customerId);
      assertOpenPeriod(s, input.date);
      if (!(input.amount > 0)) throw new Error('Amount must be more than zero');
      const account = accountById(s, input.accountId);
      if (input.method === 'CASH' && !account.isCash) throw new Error('Choose a cash account');
      if (input.method === 'BANK' && !account.isBank) throw new Error('Choose a bank account');
      const allocations = input.allocations.filter((a) => a.amount > 0);
      const allocatedTotal = sumFils(allocations.map((a) => a.amount));
      if (allocatedTotal > input.amount) throw new Error(`Allocated ${formatKwd(allocatedTotal)} is more than the amount received`);
      const resolved = allocations.map((a) => {
        const inv = findInvoice(s, a.documentId);
        if (inv.customerId !== customer.id) throw new Error(`${inv.number} belongs to another customer`);
        if (inv.status !== 'POSTED') throw new Error(`${inv.number || 'Draft'} is not a posted invoice`);
        if (a.amount > inv.total - inv.paid) throw new Error(`${inv.number}: only ${formatKwd(inv.total - inv.paid)} is outstanding`);
        return { inv, amount: a.amount };
      });

      const docType = input.method === 'CASH' ? 'CASH_RECEIPT' : 'BANK_RECEIPT';
      const receipt: Receipt = {
        id: newId(s, 'rc'),
        number: nextNumber(s, docType),
        date: input.date,
        customerId: customer.id,
        method: input.method,
        accountId: account.id,
        amount: input.amount,
        reference: input.reference,
        notes: input.notes,
        allocations: resolved.map(({ inv, amount }) => ({ documentId: inv.id, documentNumber: inv.number, amount })),
        status: 'POSTED',
        createdAt: new Date().toISOString(),
        createdBy: actorName(),
      };
      post(s, {
        date: receipt.date,
        docType,
        sourceId: receipt.id,
        number: receipt.number,
        narration: `Receipt from ${customer.name}${input.reference ? ` (${input.reference})` : ''}`,
        createdBy: actorName(),
        lines: [
          { accountId: account.id, debit: input.amount, credit: 0 },
          { accountId: systemAccount(s, 'RECEIVABLES').id, debit: 0, credit: input.amount, customerId: customer.id },
        ],
      });
      for (const { inv, amount } of resolved) inv.paid += amount;
      s.receipts.push(receipt);
      audit('CREATED', `Receipt ${receipt.number}`, `${customer.name}, ${formatKwd(receipt.amount)}`);
      return receipt;
    });
  },

  async cancel(id: string, reason: string): Promise<Receipt> {
    guard();
    await sleep(300);
    return transact((s) => {
      const r = s.receipts.find((x) => x.id === id);
      if (!r) throw new Error('Receipt not found');
      if (r.status !== 'POSTED') throw new Error('Only posted receipts can be cancelled');
      if (reason.trim().length < 3) throw new Error('Give a reason for cancelling');
      const bankEntry = s.entries.find((e) => e.sourceId === r.id && !e.reversalOf);
      if (bankEntry?.clearedOn?.[r.accountId]) throw new Error('This receipt is reconciled with a bank statement. Un-reconcile it first.');
      reverseEntries(s, r.id, r.number, actorName());
      for (const a of r.allocations) findInvoice(s, a.documentId).paid -= a.amount;
      r.status = 'CANCELLED';
      r.cancelledAt = new Date().toISOString();
      audit('CANCELLED', `Receipt ${r.number}`, reason.trim());
      return r;
    });
  },
};
