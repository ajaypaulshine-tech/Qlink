import type {
  Allocation,
  CreditNote,
  CreditNoteInput,
  DeliveryNote,
  DeliveryNoteInput,
  DocLine,
  OpenDocument,
  Quotation,
  QuotationInput,
  QuotationStatus,
  Receipt,
  ReceiptInput,
  SalesDocInput,
  SalesInvoice,
} from '@/types/accounts';
import type { Qty } from '@/lib/money';
import { get, post, put, del } from '../http';
import { fromFils, fromQty, fxBody, nullToUndefined, optFils, toFils, toQty, unwrap, withFx } from './convert';
import type { InvoiceView } from '@/types/accounts';

/** Sales over HTTP. */

const BASE = '/accounts';

// ── Wire shapes (money and quantities are decimal strings) ───────────────────

interface ApiLine {
  id: string;
  itemId: string;
  itemCode: string;
  nameEn: string;
  nameAr: string;
  uom: string;
  qty: string;
  rate: string;
  amount: string;
  /** Present only for users with accounts:viewMargin. */
  unitCost?: string | null;
  estUnitCost?: string | null;
}

interface ApiAllocation {
  documentId: string;
  documentNumber: string;
  amount: string;
  narration?: string | null;
}

type Wire<T extends object, Overrides> = Omit<T, keyof Overrides> & Overrides;

const toLine = (l: ApiLine): DocLine =>
  withFx(nullToUndefined({
    ...l,
    qty: toQty(l.qty),
    rate: toFils(l.rate),
    amount: toFils(l.amount),
    unitCost: l.unitCost == null ? undefined : toFils(l.unitCost),
    estUnitCost: l.estUnitCost == null ? undefined : toFils(l.estUnitCost),
  }), l as unknown as Record<string, unknown>);

const toAllocation = (a: ApiAllocation): Allocation => ({ ...a, amount: toFils(a.amount), narration: a.narration ?? undefined, fxAmount: optFils((a as { fxAmount?: string | null }).fxAmount) });

const toBody = ({ currencyCode, exchangeRate, ...input }: SalesDocInput) => ({
  ...input,
  ...fxBody({ currencyCode, exchangeRate }),
  jobId: input.jobId || null,
  discount: fromFils(input.discount ?? 0),
  lines: input.lines.map((l) => ({ itemId: l.itemId, qty: fromQty(l.qty), rate: fromFils(l.rate) })),
});

const toLineBody = (lines: CreditNoteInput['lines']) => lines.map((l) => ({ itemId: l.itemId, qty: fromQty(l.qty), rate: fromFils(l.rate) }));

// ── Quotations ───────────────────────────────────────────────────────────────

type ApiQuotation = Wire<Quotation, { lines: ApiLine[]; discount: string; total: string }>;

const toQuotation = (q: ApiQuotation): Quotation =>
  withFx(nullToUndefined({ ...q, lines: q.lines.map(toLine), discount: toFils(q.discount), total: toFils(q.total) }), q as unknown as Record<string, unknown>);

// ── Invoices ─────────────────────────────────────────────────────────────────

type ApiInvoice = Wire<InvoiceView, { number?: string | null; lines: ApiLine[]; discount: string; total: string; paid: string; balance: string; cost?: string | null; margin?: string | null }>;

const toInvoice = (i: ApiInvoice): InvoiceView =>
  withFx(nullToUndefined({
    ...i,
    number: i.number ?? '',
    lines: i.lines.map(toLine),
    discount: toFils(i.discount),
    total: toFils(i.total),
    paid: toFils(i.paid),
    balance: toFils(i.balance),
    cost: toFils(i.cost),
    margin: toFils(i.margin),
  }), i as unknown as Record<string, unknown>);

interface ApiOpenDocument {
  id: string;
  number: string;
  date: string;
  dueDate: string;
  total: string;
  paid: string;
  balance: string;
  daysOverdue: number;
  currencyCode?: string | null;
  exchangeRate?: string | number | null;
  fxTotal?: string | null;
  fxPaid?: string | null;
}

const toOpenDocument = (d: ApiOpenDocument): OpenDocument =>
  withFx({
    ...nullToUndefined(d),
    total: toFils(d.total),
    paid: toFils(d.paid),
    balance: toFils(d.balance),
  } as unknown as OpenDocument, d as unknown as Record<string, unknown>);

export const quotationService = {
  async list(params?: { customerId?: string; status?: QuotationStatus; search?: string }): Promise<Quotation[]> {
    return unwrap(await get<ApiQuotation[]>(`${BASE}/quotations`, params)).map(toQuotation);
  },

  async get(id: string): Promise<Quotation> {
    return toQuotation(await get<ApiQuotation>(`${BASE}/quotations/${id}`));
  },

  /** Quotations are numbered when saved; they never post to the ledger. */
  async create(input: QuotationInput): Promise<Quotation> {
    return toQuotation(await post<ApiQuotation>(`${BASE}/quotations`, toBody(input)));
  },

  async update(id: string, input: QuotationInput): Promise<Quotation> {
    return toQuotation(await put<ApiQuotation>(`${BASE}/quotations/${id}`, toBody(input)));
  },

  async setStatus(id: string, status: Exclude<QuotationStatus, 'CONVERTED'>): Promise<Quotation> {
    return toQuotation(await post<ApiQuotation>(`${BASE}/quotations/${id}/status`, { status }));
  },

  /** One click: copies customer, job and lines into a draft invoice (BR-SAL-02). */
  /** A draft invoice, or with `proforma` a PI- numbered proforma invoice. */
  async convertToInvoice(id: string, opts?: { proforma?: boolean }): Promise<SalesInvoice> {
    return toInvoice(await post<ApiInvoice>(`${BASE}/quotations/${id}/convert?proforma=${!!opts?.proforma}`));
  },
};

export type { InvoiceView };

export const invoiceService = {
  async list(params?: { customerId?: string; status?: string; jobId?: string; search?: string; from?: string; to?: string }): Promise<InvoiceView[]> {
    return unwrap(await get<ApiInvoice[]>(`${BASE}/invoices`, params)).map(toInvoice);
  },

  async get(id: string): Promise<InvoiceView> {
    return toInvoice(await get<ApiInvoice>(`${BASE}/invoices/${id}`));
  },

  async create(input: SalesDocInput, opts: { post: boolean }): Promise<SalesInvoice> {
    return toInvoice(await post<ApiInvoice>(`${BASE}/invoices?post=${opts.post}`, toBody(input)));
  },

  async update(id: string, input: SalesDocInput, opts: { post: boolean }): Promise<SalesInvoice> {
    return toInvoice(await put<ApiInvoice>(`${BASE}/invoices/${id}?post=${opts.post}`, toBody(input)));
  },

  async post(id: string): Promise<SalesInvoice> {
    return toInvoice(await post<ApiInvoice>(`${BASE}/invoices/${id}/post`));
  },

  async deleteDraft(id: string): Promise<void> {
    await del(`${BASE}/invoices/${id}`);
  },

  /** Reverses the postings and puts sold stock back at the cost it left at. */
  async cancel(id: string, reason: string): Promise<SalesInvoice> {
    return toInvoice(await post<ApiInvoice>(`${BASE}/invoices/${id}/cancel`, { reason }));
  },

  /** Unpaid posted invoices of a customer, oldest first (for receipts and credit notes). */
  async openForCustomer(customerId: string): Promise<OpenDocument[]> {
    return unwrap(await get<ApiOpenDocument[]>(`${BASE}/customers/${customerId}/open-invoices`)).map(toOpenDocument);
  },
};

// ── Delivery notes ───────────────────────────────────────────────────────────

type ApiDeliveryNote = Wire<DeliveryNote, { lines: Array<Omit<ApiLine, 'rate' | 'amount'>> }>;

const toDeliveryNote = (d: ApiDeliveryNote): DeliveryNote =>
  nullToUndefined({ ...d, lines: d.lines.map((l) => ({ ...l, qty: toQty(l.qty) })) });

interface ApiRemaining {
  itemId: string;
  itemCode: string;
  nameEn: string;
  nameAr: string;
  uom: string;
  invoiced: string;
  delivered: string;
}

export const deliveryNoteService = {
  async list(params?: { invoiceId?: string; customerId?: string }): Promise<DeliveryNote[]> {
    return unwrap(await get<ApiDeliveryNote[]>(`${BASE}/delivery-notes`, params)).map(toDeliveryNote);
  },

  async get(id: string): Promise<DeliveryNote> {
    return toDeliveryNote(await get<ApiDeliveryNote>(`${BASE}/delivery-notes/${id}`));
  },

  /** What is still left to deliver on an invoice, per item. */
  async remaining(invoiceId: string): Promise<Array<{ itemId: string; itemCode: string; nameEn: string; nameAr: string; uom: string; invoiced: Qty; delivered: Qty }>> {
    const rows = unwrap(await get<ApiRemaining[]>(`${BASE}/invoices/${invoiceId}/delivery-remaining`));
    return rows.map((r) => ({ ...r, invoiced: toQty(r.invoiced), delivered: toQty(r.delivered) }));
  },

  /** Stock already left on the invoice; the note only documents the hand-over (no postings). */
  async create(input: DeliveryNoteInput): Promise<DeliveryNote> {
    const body = { ...input, lines: input.lines.map((l) => ({ itemId: l.itemId, qty: fromQty(l.qty) })) };
    return toDeliveryNote(await post<ApiDeliveryNote>(`${BASE}/delivery-notes`, body));
  },
};

// ── Credit notes ─────────────────────────────────────────────────────────────

type ApiCreditNote = Wire<CreditNote, { lines: ApiLine[]; total: string; allocated: string; applications?: ApiAllocation[] }>;

const toCreditNote = (c: ApiCreditNote): CreditNote =>
  withFx(nullToUndefined({
    ...c,
    lines: c.lines.map(toLine),
    total: toFils(c.total),
    allocated: toFils(c.allocated),
    applications: c.applications?.map(toAllocation),
  }), c as unknown as Record<string, unknown>);

export const creditNoteService = {
  async list(params?: { customerId?: string; invoiceId?: string }): Promise<CreditNote[]> {
    return unwrap(await get<ApiCreditNote[]>(`${BASE}/credit-notes`, params)).map(toCreditNote);
  },

  async get(id: string): Promise<CreditNote> {
    return toCreditNote(await get<ApiCreditNote>(`${BASE}/credit-notes/${id}`));
  },

  /** Posted when saved; matched against the linked invoice, any excess stays as customer credit. */
  async create(input: CreditNoteInput): Promise<CreditNote> {
    return toCreditNote(await post<ApiCreditNote>(`${BASE}/credit-notes`, { ...input, jobId: input.jobId || null, lines: toLineBody(input.lines) }));
  },

  async cancel(id: string, reason: string): Promise<CreditNote> {
    return toCreditNote(await post<ApiCreditNote>(`${BASE}/credit-notes/${id}/cancel`, { reason }));
  },
};

// ── Receipts ─────────────────────────────────────────────────────────────────

type ApiReceipt = Wire<Receipt, { amount: string; allocations: ApiAllocation[] }>;

const toReceipt = (r: ApiReceipt): Receipt =>
  withFx(nullToUndefined({ ...r, amount: toFils(r.amount), allocations: r.allocations.map(toAllocation) }), r as unknown as Record<string, unknown>);

export const receiptService = {
  async list(params?: { customerId?: string; from?: string; to?: string }): Promise<Receipt[]> {
    return unwrap(await get<ApiReceipt[]>(`${BASE}/receipts`, params)).map(toReceipt);
  },

  async get(id: string): Promise<Receipt> {
    return toReceipt(await get<ApiReceipt>(`${BASE}/receipts/${id}`));
  },

  /** Posted when saved; allocations mark invoices paid, the rest stays on account. */
  async create(input: ReceiptInput): Promise<Receipt> {
    const { currencyCode, exchangeRate, ...rest } = input;
    const body = {
      ...rest,
      ...fxBody({ currencyCode, exchangeRate }),
      amount: fromFils(input.amount),
      allocations: input.allocations.map((a) => ({ documentId: a.documentId, amount: fromFils(a.amount), narration: a.narration })),
    };
    return toReceipt(await post<ApiReceipt>(`${BASE}/receipts`, body));
  },

  async cancel(id: string, reason: string): Promise<Receipt> {
    return toReceipt(await post<ApiReceipt>(`${BASE}/receipts/${id}/cancel`, { reason }));
  },
};
