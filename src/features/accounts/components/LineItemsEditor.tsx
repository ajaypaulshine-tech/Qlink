import { Plus, Trash2 } from 'lucide-react';
import type { Item } from '@/types/accounts';
import { formatQty, lineAmount, marginPercent, sumFils, valueOf, type Fils } from '@/lib/money';
import { Button } from '@/components/ui/Button';
import { ArabicText, DecimalInput, Kwd } from './Money';
import { blankLine, type EditableLine } from './lines';

interface Props {
  lines: EditableLine[];
  onChange: (lines: EditableLine[]) => void;
  items: Item[];
  /** Which item price fills the rate when an item is picked. */
  priceField: 'sellingPrice' | 'purchasePrice';
  /** Show cost and margin columns (internal screens for users with accounts:viewMargin). */
  showMargin?: boolean;
  /** Cost per unit used for the margin column; defaults to the item's average cost. */
  costOf?: (line: EditableLine, item: Item | undefined) => Fils;
  /** Per-line problems from validation, keyed by line key. */
  errors?: Record<string, string>;
  /** Limit item choices (e.g. only items on the linked invoice). */
  allowedItemIds?: string[];
  /** Let the last line be removed (bills can be all expense lines). */
  allowEmpty?: boolean;
  totalLabel?: string;
}

/** Line grid shared by quotations, invoices, credit notes, bills and returns. */
export function LineItemsEditor({ lines, onChange, items, priceField, showMargin, costOf, errors = {}, allowedItemIds, allowEmpty, totalLabel = 'Total' }: Props) {
  const byId = new Map(items.map((i) => [i.id, i]));
  const choices = items.filter((i) => i.status === 'ACTIVE' && (!allowedItemIds || allowedItemIds.includes(i.id)));
  const unitCost = (l: EditableLine) => {
    const item = byId.get(l.itemId);
    if (costOf) return costOf(l, item);
    if (!item) return 0;
    return item.kind === 'STOCK' && item.avgCost ? item.avgCost : item.purchasePrice;
  };

  const update = (key: string, patch: Partial<EditableLine>) => onChange(lines.map((l) => (l.key === key ? { ...l, ...patch } : l)));
  const pick = (key: string, itemId: string) => {
    const item = byId.get(itemId);
    update(key, { itemId, rate: item ? item[priceField] : 0 });
  };

  const total = sumFils(lines.map((l) => lineAmount(l.qty, l.rate)));
  const totalCost = sumFils(lines.map((l) => valueOf(l.qty, unitCost(l))));

  return (
    <div className="space-y-3">
      <div className="overflow-x-auto scrollbar-thin rounded-xl border border-surface-100">
        <table className="w-full text-sm min-w-[880px]">
          <thead className="bg-surface-50">
            <tr className="text-left text-xs font-semibold uppercase tracking-wider text-surface-500">
              <th className="px-3 py-2.5 w-8">#</th>
              <th className="px-3 py-2.5 min-w-[220px]">Item (English)</th>
              <th className="px-3 py-2.5 min-w-[170px] text-right">Item (Arabic)</th>
              <th className="px-3 py-2.5 w-28 text-right">Qty</th>
              <th className="px-3 py-2.5 w-32 text-right">Rate (KWD)</th>
              <th className="px-3 py-2.5 w-32 text-right">Amount</th>
              {showMargin && <th className="px-3 py-2.5 w-28 text-right">Margin</th>}
              <th className="px-3 py-2.5 w-10 text-right" aria-label="Remove" />
            </tr>
          </thead>
          <tbody className="divide-y divide-surface-100">
            {lines.length === 0 && (
              <tr><td colSpan={showMargin ? 8 : 7} className="px-3 py-5 text-center text-sm text-surface-400">No item lines</td></tr>
            )}
            {lines.map((l, idx) => {
              const item = byId.get(l.itemId);
              const amount = lineAmount(l.qty, l.rate);
              const margin = amount - valueOf(l.qty, unitCost(l));
              const error = errors[l.key];
              return (
                <tr key={l.key} className="align-top">
                  <td className="px-3 py-2.5 text-surface-400 tabular-nums">{idx + 1}</td>
                  <td className="px-3 py-2">
                    <select
                      className={`form-input text-sm ${error && !l.itemId ? 'form-input-error' : ''}`}
                      value={l.itemId}
                      onChange={(e) => pick(l.key, e.target.value)}
                      aria-label={`Line ${idx + 1} item`}
                    >
                      <option value="">Select item…</option>
                      {choices.map((i) => (
                        <option key={i.id} value={i.id}>{i.code} · {i.nameEn}</option>
                      ))}
                      {item && !choices.includes(item) && <option value={item.id}>{item.code} · {item.nameEn}</option>}
                    </select>
                    {item && (
                      <p className="mt-1 text-2xs text-surface-400">
                        {item.kind === 'STOCK' ? `In stock: ${formatQty(item.stockQty)} ${item.uom}` : 'Service'}
                      </p>
                    )}
                    {error && <p className="form-error">{error}</p>}
                  </td>
                  <td className="px-3 py-2.5 text-right">
                    {item ? <ArabicText className="text-surface-700">{item.nameAr}</ArabicText> : <span className="text-surface-300">-</span>}
                  </td>
                  <td className="px-3 py-2 text-right">
                    <DecimalInput kind="qty" value={l.qty} onValueChange={(qty) => update(l.key, { qty })} aria-label={`Line ${idx + 1} quantity`} className="text-sm" />
                    {item && <p className="mt-1 text-right text-2xs text-surface-400">{item.uom}</p>}
                  </td>
                  <td className="px-3 py-2 text-right">
                    <DecimalInput value={l.rate} onValueChange={(rate) => update(l.key, { rate })} aria-label={`Line ${idx + 1} rate`} className="text-sm" />
                  </td>
                  <td className="px-3 py-2.5 text-right font-medium text-surface-900">
                    <Kwd value={amount} />
                  </td>
                  {showMargin && (
                    <td className="px-3 py-2.5 text-right">
                      <Kwd value={margin} className={margin < 0 ? '' : 'text-success-700'} />
                      <p className="text-2xs text-surface-400">{marginPercent(margin, amount)}</p>
                    </td>
                  )}
                  <td className="px-2 py-2 text-right">
                    <button
                      type="button"
                      onClick={() => onChange(lines.filter((x) => x.key !== l.key))}
                      disabled={!allowEmpty && lines.length === 1}
                      className="p-1.5 rounded-lg text-surface-400 hover:text-danger-600 hover:bg-danger-50 disabled:opacity-30"
                      aria-label={`Remove line ${idx + 1}`}
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
          <tfoot className="bg-surface-50 font-semibold">
            <tr>
              <td colSpan={5} className="px-3 py-2.5 text-right text-surface-600">{totalLabel}</td>
              <td className="px-3 py-2.5 text-right text-surface-900"><Kwd value={total} code /></td>
              {showMargin && (
                <td className="px-3 py-2.5 text-right">
                  <Kwd value={total - totalCost} className="text-success-700" />
                  <p className="text-2xs font-normal text-surface-400">{marginPercent(total - totalCost, total)}</p>
                </td>
              )}
              <td />
            </tr>
          </tfoot>
        </table>
      </div>
      <Button type="button" variant="outline" size="sm" leftIcon={<Plus className="h-4 w-4" />}
        onClick={() => onChange([...lines, blankLine()])}>
        Add line
      </Button>
    </div>
  );
}
