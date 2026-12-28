import { Plus, Trash2 } from 'lucide-react';
import type { Item } from '@/types/accounts';
import { formatMoney, formatQty, lineAmount, marginPercent, sumFils, valueOf, type Fils } from '@/lib/money';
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
  /** Document currency (default KWD). Rates and amounts are entered in it; item prices are converted at `exchangeRate`. */
  currency?: string;
  /** KWD for one unit of `currency`. */
  exchangeRate?: number;
}

/** Line grid shared by quotations, invoices, credit notes, bills and returns. */
export function LineItemsEditor({ lines, onChange, items, priceField, showMargin, costOf, errors = {}, allowedItemIds, allowEmpty, totalLabel = 'Total', currency = 'KWD', exchangeRate = 1 }: Props) {
  const foreign = currency !== 'KWD';
  // Margin compares the KWD value of a foreign amount with the KWD cost.
  const inKwd = (fils: Fils) => (foreign ? Math.round(fils * exchangeRate) : fils);
  const money = (fils: Fils, code = false) => (foreign
    ? <span className="tabular-nums whitespace-nowrap">{formatMoney(fils, code ? currency : '').trim()}</span>
    : <Kwd value={fils} code={code} />);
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
    const price = item ? item[priceField] : 0;
    update(key, { itemId, rate: foreign && exchangeRate > 0 ? Math.round(price / exchangeRate) : price });
  };

  const total = sumFils(lines.map((l) => lineAmount(l.qty, l.rate)));
  const totalCost = sumFils(lines.map((l) => valueOf(l.qty, unitCost(l))));
  const totalMargin = inKwd(total) - totalCost;

  return (
    <div className="space-y-3">
      <div className="overflow-x-auto scrollbar-thin rounded-xl border border-surface-100">
        <table className="w-full text-sm min-w-[880px]">
          <thead>
            <tr>
              <th className="table-th px-3 w-8">#</th>
              <th className="table-th px-3 min-w-[220px]">Item (English)</th>
              <th className="table-th px-3 min-w-[170px] text-right">Item (Arabic)</th>
              <th className="table-th px-3 w-28 text-right">Qty</th>
              <th className="table-th px-3 w-32 text-right">Rate ({currency})</th>
              <th className="table-th px-3 w-32 text-right">Amount</th>
              {showMargin && <th className="table-th px-3 w-28 text-right">Margin</th>}
              <th className="table-th px-3 w-10 text-right" aria-label="Remove" />
            </tr>
          </thead>
          <tbody>
            {lines.length === 0 && (
              <tr><td colSpan={showMargin ? 8 : 7} className="px-3 py-5 text-center text-sm text-surface-400">No item lines</td></tr>
            )}
            {lines.map((l, idx) => {
              const item = byId.get(l.itemId);
              const amount = lineAmount(l.qty, l.rate);
              const margin = inKwd(amount) - valueOf(l.qty, unitCost(l));
              const error = errors[l.key];
              return (
                <tr key={l.key} className="align-top">
                  <td className="table-td px-3 text-surface-400 tabular-nums">{idx + 1}</td>
                  <td className="table-td px-3">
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
                  <td className="table-td px-3 text-right">
                    {item ? <ArabicText className="text-surface-700">{item.nameAr}</ArabicText> : <span className="text-surface-300">-</span>}
                  </td>
                  <td className="table-td px-3 text-right">
                    <DecimalInput kind="qty" value={l.qty} onValueChange={(qty) => update(l.key, { qty })} aria-label={`Line ${idx + 1} quantity`} className="text-sm" />
                    {item && <p className="mt-1 text-right text-2xs text-surface-400">{item.uom}</p>}
                  </td>
                  <td className="table-td px-3 text-right">
                    <DecimalInput value={l.rate} onValueChange={(rate) => update(l.key, { rate })} aria-label={`Line ${idx + 1} rate`} className="text-sm" />
                  </td>
                  <td className="table-td px-3 text-right font-medium text-surface-900">
                    {money(amount)}
                  </td>
                  {showMargin && (
                    <td className="table-td px-3 text-right">
                      <Kwd value={margin} className={margin < 0 ? '' : 'text-success-700'} />
                      <p className="text-2xs text-surface-400">{marginPercent(margin, inKwd(amount))}</p>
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
              <td colSpan={5} className="table-td px-3 text-right text-surface-600">{totalLabel}</td>
              <td className="table-td px-3 text-right text-surface-900">
                {money(total, true)}
                {foreign && <p className="text-2xs font-normal text-surface-400">≈ <Kwd value={inKwd(total)} code /></p>}
              </td>
              {showMargin && (
                <td className="table-td px-3 text-right">
                  <Kwd value={totalMargin} className="text-success-700" />
                  <p className="text-2xs font-normal text-surface-400">{marginPercent(totalMargin, inKwd(total))}</p>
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
