import type { MaterialIssue, MaterialIssueInput, MaterialIssueLine, StockAdjustment, StockAdjustmentInput, StockAdjustmentLine } from '@/types/accounts';
import { get, post } from '../http';
import { fromFils, fromQty, nullToUndefined, toFils, toQty, unwrap } from './convert';

/** Stock adjustments over HTTP. */

const BASE = '/accounts/stock-adjustments';

interface ApiAdjustmentLine extends Omit<StockAdjustmentLine, 'qty' | 'unitCost' | 'value'> {
  qty: string;
  unitCost: string;
  value: string;
}

interface ApiAdjustment extends Omit<StockAdjustment, 'lines' | 'total'> {
  lines: ApiAdjustmentLine[];
  total: string;
}

const toLine = (l: ApiAdjustmentLine): StockAdjustmentLine => ({ ...l, qty: toQty(l.qty), unitCost: toFils(l.unitCost), value: toFils(l.value) });

const toAdjustment = (row: ApiAdjustment): StockAdjustment =>
  nullToUndefined({ ...row, lines: row.lines.map(toLine), total: toFils(row.total) }) as unknown as StockAdjustment;

export const adjustmentService = {
  async list(params?: { itemId?: string }): Promise<StockAdjustment[]> {
    return unwrap(await get<ApiAdjustment[]>(BASE, params)).map(toAdjustment);
  },

  async get(id: string): Promise<StockAdjustment> {
    return toAdjustment(await get<ApiAdjustment>(`${BASE}/${id}`));
  },

  async create(input: StockAdjustmentInput): Promise<StockAdjustment> {
    const lines = input.lines.map((l) => ({ itemId: l.itemId, qty: fromQty(l.qty), unitCost: l.unitCost === undefined ? undefined : fromFils(l.unitCost) }));
    return toAdjustment(await post<ApiAdjustment>(BASE, { ...input, lines }));
  },

  async cancel(id: string, reason: string): Promise<StockAdjustment> {
    return toAdjustment(await post<ApiAdjustment>(`${BASE}/${id}/cancel`, { reason }));
  },
};

// ── Material issues (stock sent to a job, not billed) ────────────────────────

const ISSUES = '/accounts/material-issues';

interface ApiIssueLine extends Omit<MaterialIssueLine, 'qty' | 'unitCost' | 'value'> {
  qty: string;
  unitCost: string;
  value: string;
}

interface ApiIssue extends Omit<MaterialIssue, 'lines' | 'total'> {
  lines: ApiIssueLine[];
  total: string;
}

const toIssue = (row: ApiIssue): MaterialIssue =>
  nullToUndefined({
    ...row,
    lines: row.lines.map((l) => ({ ...l, qty: toQty(l.qty), unitCost: toFils(l.unitCost), value: toFils(l.value) })),
    total: toFils(row.total),
  }) as unknown as MaterialIssue;

export const materialIssueService = {
  async list(params?: { jobId?: string }): Promise<MaterialIssue[]> {
    return unwrap(await get<ApiIssue[]>(ISSUES, params)).map(toIssue);
  },

  async get(id: string): Promise<MaterialIssue> {
    return toIssue(await get<ApiIssue>(`${ISSUES}/${id}`));
  },

  async create(input: MaterialIssueInput): Promise<MaterialIssue> {
    const lines = input.lines.map((l) => ({
      ...l, qty: fromQty(l.qty),
      unitCost: l.unitCost === undefined ? undefined : fromFils(l.unitCost),
      value: l.value === undefined ? undefined : fromFils(l.value),
    }));
    return toIssue(await post<ApiIssue>(ISSUES, { ...input, lines }));
  },

  async cancel(id: string, reason: string): Promise<MaterialIssue> {
    return toIssue(await post<ApiIssue>(`${ISSUES}/${id}/cancel`, { reason }));
  },
};
