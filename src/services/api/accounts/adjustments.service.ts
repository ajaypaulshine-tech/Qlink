import type { StockAdjustment, StockAdjustmentInput, StockAdjustmentLine } from '@/types/accounts';
import { get, post } from '../http';
import { fromFils, fromQty, nullToUndefined, toFils, toQty, unwrap } from './convert';

/** Stock adjustments over HTTP: same signatures as services/mock/accounts/adjustments.service.ts. */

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
