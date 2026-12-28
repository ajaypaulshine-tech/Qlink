import type {
  Allocation,
  DocLine,
  ExpenseLine,
  OpenDocument,
  PurchaseBill,
  PurchaseBillInput,
  PurchaseOrder,
  PurchaseOrderInput,
  PurchaseOrderStatus,
  PurchaseReturn,
  PurchaseReturnInput,
  VendorPayment,
  VendorPaymentInput,
} from '@/types/accounts';
import { del, get, post, put } from '../http';
import { fromFils, fromQty, fxBody, nullToUndefined, optFils, toFils, toQty, unwrap, withFx } from './convert';
import type { BillView } from '@/types/accounts';

/** Purchases over HTTP. */

const BASE = '/accounts';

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
  unitCost?: string | null;
}

interface ApiExpense {
  id: string;
  accountId: string;
  accountCode: string;
  accountName: string;
  description: string;
  amount: string;
}

interface ApiAllocation {
  documentId: string;
  documentNumber: string;
  amount: string;
  narration?: string | null;
}

interface ApiDocBase {
  id: string;
  number?: string | null;
  date: string;
  jobId?: string | null;
  reference?: string | null;
  notes?: string | null;
  total: string;
  status: 'DRAFT' | 'POSTED' | 'CANCELLED';
  createdAt: string;
  createdBy: string;
  postedAt?: string | null;
  cancelledAt?: string | null;
  cancelReason?: string | null;
}

interface ApiBill extends ApiDocBase {
  vendorId: string;
  vendorRef?: string | null;
  dueDate: string;
  lines: ApiLine[];
  expenseLines: ApiExpense[];
  paid: string;
  opening?: boolean;
  paymentStatus: BillView['paymentStatus'];
  balance: string;
}

interface ApiReturn extends ApiDocBase {
  vendorId: string;
  billId?: string | null;
  lines: ApiLine[];
  allocated: string;
  applications: ApiAllocation[];
}

interface ApiPayment {
  id: string;
  number: string;
  date: string;
  vendorId: string;
  method: 'CASH' | 'BANK';
  accountId: string;
  amount: string;
  reference?: string | null;
  notes?: string | null;
  allocations: ApiAllocation[];
  status: 'DRAFT' | 'POSTED' | 'CANCELLED';
  createdAt: string;
  createdBy: string;
  cancelledAt?: string | null;
}

interface ApiOrder {
  id: string;
  number: string;
  vendorId: string;
  date: string;
  expectedDate: string;
  jobId?: string | null;
  reference?: string | null;
  deliveryAddress?: string | null;
  notes?: string | null;
  lines: ApiLine[];
  total: string;
  status: PurchaseOrderStatus;
  billId?: string | null;
  createdAt: string;
  createdBy: string;
}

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

const toLine = (row: ApiLine): DocLine =>
  withFx(nullToUndefined({ ...row, qty: toQty(row.qty), rate: toFils(row.rate), amount: toFils(row.amount), unitCost: row.unitCost == null ? undefined : toFils(row.unitCost) }) as DocLine, row as unknown as Record<string, unknown>);

const toExpense = (row: ApiExpense): ExpenseLine => withFx(nullToUndefined({ ...row, amount: toFils(row.amount) }) as ExpenseLine, row as unknown as Record<string, unknown>);

const toAllocation = (row: ApiAllocation): Allocation => ({ ...row, amount: toFils(row.amount), narration: row.narration ?? undefined, fxAmount: optFils((row as { fxAmount?: string | null }).fxAmount) });

/** A draft has no number: the UI expects an empty string. */
const toBill = (row: ApiBill): BillView =>
  withFx(nullToUndefined({
    ...row,
    number: row.number ?? '',
    lines: row.lines.map(toLine),
    expenseLines: row.expenseLines.map(toExpense),
    total: toFils(row.total),
    paid: toFils(row.paid),
    balance: toFils(row.balance),
  }) as unknown as BillView, row as unknown as Record<string, unknown>);

const toReturn = (row: ApiReturn): PurchaseReturn =>
  withFx(nullToUndefined({
    ...row,
    number: row.number ?? '',
    lines: row.lines.map(toLine),
    total: toFils(row.total),
    allocated: toFils(row.allocated),
    applications: row.applications.map(toAllocation),
  }) as unknown as PurchaseReturn, row as unknown as Record<string, unknown>);

const toPayment = (row: ApiPayment): VendorPayment =>
  withFx(nullToUndefined({ ...row, amount: toFils(row.amount), allocations: row.allocations.map(toAllocation) }) as unknown as VendorPayment, row as unknown as Record<string, unknown>);

const toOrder = (row: ApiOrder): PurchaseOrder =>
  withFx(nullToUndefined({ ...row, lines: row.lines.map(toLine), total: toFils(row.total) }) as unknown as PurchaseOrder, row as unknown as Record<string, unknown>);

const toLineBody = (lines: PurchaseBillInput['lines']) => lines.map((l) => ({ itemId: l.itemId, qty: fromQty(l.qty), rate: fromFils(l.rate) }));

const toBillBody = ({ currencyCode, exchangeRate, ...input }: PurchaseBillInput) => ({
  ...input,
  ...fxBody({ currencyCode, exchangeRate }),
  lines: toLineBody(input.lines),
  expenseLines: input.expenseLines.map((e) => ({ ...e, amount: fromFils(e.amount) })),
});

export const billService = {
  async list(params?: { vendorId?: string; status?: string; jobId?: string; search?: string; from?: string; to?: string }): Promise<BillView[]> {
    return unwrap(await get<ApiBill[] | { data: ApiBill[] }>(`${BASE}/bills`, params)).map(toBill);
  },

  async get(id: string): Promise<BillView> {
    return toBill(await get<ApiBill>(`${BASE}/bills/${id}`));
  },

  async create(input: PurchaseBillInput, opts: { post: boolean }): Promise<PurchaseBill> {
    return toBill(await post<ApiBill>(`${BASE}/bills?post=${opts.post}`, toBillBody(input)));
  },

  async update(id: string, input: PurchaseBillInput, opts: { post: boolean }): Promise<PurchaseBill> {
    return toBill(await put<ApiBill>(`${BASE}/bills/${id}?post=${opts.post}`, toBillBody(input)));
  },

  async post(id: string): Promise<PurchaseBill> {
    return toBill(await post<ApiBill>(`${BASE}/bills/${id}/post`));
  },

  async deleteDraft(id: string): Promise<void> {
    await del(`${BASE}/bills/${id}`);
  },

  async cancel(id: string, reason: string): Promise<PurchaseBill> {
    return toBill(await post<ApiBill>(`${BASE}/bills/${id}/cancel`, { reason }));
  },

  /** Unpaid posted bills of a vendor, oldest first (for payments and returns). */
  async openForVendor(vendorId: string): Promise<OpenDocument[]> {
    const rows = unwrap(await get<ApiOpenDocument[] | { data: ApiOpenDocument[] }>(`${BASE}/vendors/${vendorId}/open-bills`));
    return rows.map((r) => withFx({ ...nullToUndefined(r), total: toFils(r.total), paid: toFils(r.paid), balance: toFils(r.balance) } as unknown as OpenDocument, r as unknown as Record<string, unknown>));
  },
};

export const purchaseReturnService = {
  async list(params?: { vendorId?: string; billId?: string }): Promise<PurchaseReturn[]> {
    return unwrap(await get<ApiReturn[] | { data: ApiReturn[] }>(`${BASE}/purchase-returns`, params)).map(toReturn);
  },

  async get(id: string): Promise<PurchaseReturn> {
    return toReturn(await get<ApiReturn>(`${BASE}/purchase-returns/${id}`));
  },

  async create(input: PurchaseReturnInput): Promise<PurchaseReturn> {
    return toReturn(await post<ApiReturn>(`${BASE}/purchase-returns`, { ...input, lines: toLineBody(input.lines) }));
  },

  async cancel(id: string, reason: string): Promise<PurchaseReturn> {
    return toReturn(await post<ApiReturn>(`${BASE}/purchase-returns/${id}/cancel`, { reason }));
  },
};

export const vendorPaymentService = {
  async list(params?: { vendorId?: string; from?: string; to?: string }): Promise<VendorPayment[]> {
    return unwrap(await get<ApiPayment[] | { data: ApiPayment[] }>(`${BASE}/vendor-payments`, params)).map(toPayment);
  },

  async get(id: string): Promise<VendorPayment> {
    return toPayment(await get<ApiPayment>(`${BASE}/vendor-payments/${id}`));
  },

  async create(input: VendorPaymentInput): Promise<VendorPayment> {
    return toPayment(
      await post<ApiPayment>(`${BASE}/vendor-payments`, {
        ...input,
        currencyCode: undefined,
        exchangeRate: undefined,
        ...fxBody(input),
        amount: fromFils(input.amount),
        allocations: input.allocations.map((a) => ({ documentId: a.documentId, amount: fromFils(a.amount), narration: a.narration })),
      })
    );
  },

  async cancel(id: string, reason: string): Promise<VendorPayment> {
    return toPayment(await post<ApiPayment>(`${BASE}/vendor-payments/${id}/cancel`, { reason }));
  },
};

export const purchaseOrderService = {
  async list(params?: { vendorId?: string; status?: PurchaseOrderStatus; search?: string }): Promise<PurchaseOrder[]> {
    return unwrap(await get<ApiOrder[] | { data: ApiOrder[] }>(`${BASE}/purchase-orders`, params)).map(toOrder);
  },

  async get(id: string): Promise<PurchaseOrder> {
    return toOrder(await get<ApiOrder>(`${BASE}/purchase-orders/${id}`));
  },

  async create(input: PurchaseOrderInput): Promise<PurchaseOrder> {
    return toOrder(await post<ApiOrder>(`${BASE}/purchase-orders`, { ...input, exchangeRate: undefined, ...fxBody(input), lines: toLineBody(input.lines) }));
  },

  async update(id: string, input: PurchaseOrderInput): Promise<PurchaseOrder> {
    return toOrder(await put<ApiOrder>(`${BASE}/purchase-orders/${id}`, { ...input, exchangeRate: undefined, ...fxBody(input), lines: toLineBody(input.lines) }));
  },

  async setStatus(id: string, status: 'DRAFT' | 'SENT'): Promise<PurchaseOrder> {
    return toOrder(await post<ApiOrder>(`${BASE}/purchase-orders/${id}/status`, { status }));
  },

  async cancel(id: string, reason: string): Promise<PurchaseOrder> {
    return toOrder(await post<ApiOrder>(`${BASE}/purchase-orders/${id}/cancel`, { reason }));
  },

  /** Creates a draft bill with the order's vendor, job and lines; returns that bill. */
  async convertToBill(id: string): Promise<BillView> {
    return toBill(await post<ApiBill>(`${BASE}/purchase-orders/${id}/convert`));
  },
};
