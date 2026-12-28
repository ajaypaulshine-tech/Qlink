import type { LowStockItem } from '@/types/accounts';
import { get, post } from '../http';
import { fromFils, fromQty, nullToUndefined, toFils, toQty } from './convert';

/** Reorder alerts over HTTP: items at their reorder level, and draft purchase orders made from them. */

const BASE = '/accounts/reorder';

type Wire = Record<keyof LowStockItem, string | undefined>;

export const reorderService = {
  async list(): Promise<LowStockItem[]> {
    return (await get<Wire[]>(BASE)).map((row) => {
      const r = nullToUndefined(row);
      return {
        itemId: r.itemId!, code: r.code!, nameEn: r.nameEn!, uom: r.uom!,
        stockQty: toQty(r.stockQty), onOrderQty: toQty(r.onOrderQty), reorderLevel: toQty(r.reorderLevel),
        reorderQty: r.reorderQty === undefined ? undefined : toQty(r.reorderQty), suggestedQty: toQty(r.suggestedQty),
        rate: toFils(r.rate), vendorId: r.vendorId, vendorName: r.vendorName,
      };
    });
  },
  async createOrders(lines: Array<{ itemId: string; vendorId: string; qty: number; rate: number }>): Promise<Array<{ id: string; number: string; vendorId: string; lines: number }>> {
    return post(`${BASE}/purchase-orders`, { lines: lines.map((l) => ({ ...l, qty: fromQty(l.qty), rate: fromFils(l.rate) })) });
  },
};
