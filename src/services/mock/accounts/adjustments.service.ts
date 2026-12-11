import type { StockAdjustment, StockAdjustmentInput, StockAdjustmentLine } from '@/types/accounts';
import { formatKwd, sumFils, valueOf } from '@/lib/money';
import { sleep } from '@/lib/utils';
import { todayISO } from '@/utils/date';
import { logActivity } from '../activityLog.service';
import { assertFeatureEnabled } from '../module.service';
import { assertOpenPeriod, itemById, newId, nextNumber, post, reverseEntries, stockIn, stockOut, stockOutAtCost, systemAccount } from './engine';
import { actorName, readState, transact } from './store';

/**
 * Stock adjustments (BR-INV-02): count corrections, damage, samples.
 *   Stock added:   Dr Inventory / Cr Stock adjustments   (at the given cost, default average cost)
 *   Stock removed: Dr Stock adjustments / Cr Inventory   (at the average cost)
 */

const guard = () => assertFeatureEnabled('accounts.inventory');

export const adjustmentService = {
  async list(params?: { itemId?: string }): Promise<StockAdjustment[]> {
    guard();
    await sleep(180);
    return readState()
      .adjustments.filter((a) => !params?.itemId || a.lines.some((l) => l.itemId === params.itemId))
      .sort((a, b) => b.date.localeCompare(a.date) || b.number.localeCompare(a.number));
  },

  async get(id: string): Promise<StockAdjustment> {
    guard();
    await sleep(120);
    const a = readState().adjustments.find((x) => x.id === id);
    if (!a) throw new Error('Stock adjustment not found');
    return a;
  },

  async create(input: StockAdjustmentInput): Promise<StockAdjustment> {
    guard();
    await sleep(350);
    return transact((s) => {
      assertOpenPeriod(s, input.date);
      const reason = input.reason.trim();
      if (reason.length < 3) throw new Error('Give a reason for the adjustment');
      const inputs = input.lines.filter((l) => l.qty !== 0);
      if (!inputs.length) throw new Error('Change the quantity of at least one item');
      if (new Set(inputs.map((l) => l.itemId)).size !== inputs.length) throw new Error('Each item can appear only once');

      const id = newId(s, 'sa');
      const number = nextNumber(s, 'STOCK_ADJUSTMENT');
      const meta = { date: input.date, docType: 'STOCK_ADJUSTMENT' as const, sourceId: id, number, partyName: reason };
      const lines: StockAdjustmentLine[] = inputs.map((l, i) => {
        const item = itemById(s, l.itemId);
        if (item.kind !== 'STOCK') throw new Error(`${item.code} is a service and has no stock`);
        let unitCost: number;
        if (l.qty > 0) {
          unitCost = l.unitCost ?? (item.avgCost || item.purchasePrice);
          if (unitCost < 0) throw new Error(`${item.code}: cost cannot be negative`);
          stockIn(s, item, l.qty, unitCost, meta);
        } else {
          unitCost = stockOut(s, item, -l.qty, meta);
        }
        const value = l.qty > 0 ? valueOf(l.qty, unitCost) : -valueOf(-l.qty, unitCost);
        return { id: `ln-${i + 1}`, itemId: item.id, itemCode: item.code, nameEn: item.nameEn, nameAr: item.nameAr, uom: item.uom, qty: l.qty, unitCost, value };
      });

      const added = sumFils(lines.filter((l) => l.value > 0).map((l) => l.value));
      const removed = -sumFils(lines.filter((l) => l.value < 0).map((l) => l.value));
      const inventory = systemAccount(s, 'INVENTORY').id;
      const adjust = systemAccount(s, 'STOCK_ADJUSTMENT').id;
      const net = added - removed;
      if (net !== 0) {
        post(s, {
          ...meta,
          narration: `Stock adjustment: ${reason}`,
          createdBy: actorName(),
          lines: net > 0
            ? [{ accountId: inventory, debit: net, credit: 0 }, { accountId: adjust, debit: 0, credit: net }]
            : [{ accountId: adjust, debit: -net, credit: 0 }, { accountId: inventory, debit: 0, credit: -net }],
        });
      }
      const doc: StockAdjustment = {
        id, number, date: input.date, reason, notes: input.notes?.trim() || undefined, lines, total: net,
        status: 'POSTED', createdAt: new Date().toISOString(), createdBy: actorName(),
      };
      s.adjustments.push(doc);
      logActivity({ action: 'CREATED', module: 'Accounts', target: `Stock adjustment ${number}`, details: `${reason}, ${formatKwd(net)}` });
      return doc;
    });
  },

  async cancel(id: string, reason: string): Promise<StockAdjustment> {
    guard();
    await sleep(300);
    return transact((s) => {
      const doc = s.adjustments.find((x) => x.id === id);
      if (!doc) throw new Error('Stock adjustment not found');
      if (doc.status !== 'POSTED') throw new Error('Only posted adjustments can be cancelled');
      if (reason.trim().length < 3) throw new Error('Give a reason for cancelling');
      assertOpenPeriod(s, todayISO());
      const meta = { date: todayISO(), docType: 'STOCK_ADJUSTMENT' as const, sourceId: doc.id, number: `${doc.number} (cancelled)`, partyName: doc.reason };
      for (const l of doc.lines) {
        const item = itemById(s, l.itemId);
        if (l.qty > 0) stockOutAtCost(s, item, l.qty, l.unitCost, meta);
        else stockIn(s, item, -l.qty, l.unitCost, meta);
      }
      reverseEntries(s, doc.id, doc.number, actorName());
      doc.status = 'CANCELLED';
      doc.cancelledAt = new Date().toISOString();
      doc.cancelReason = reason.trim();
      logActivity({ action: 'CANCELLED', module: 'Accounts', target: `Stock adjustment ${doc.number}`, details: reason.trim() });
      return doc;
    });
  },
};
