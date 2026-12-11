import type { DocLine } from '@/types/accounts';
import type { Fils, Qty } from '@/lib/money';

export interface EditableLine {
  key: string;
  itemId: string;
  qty: Qty;
  rate: Fils;
}

let keySeq = 0;
export const newLineKey = () => `l${++keySeq}`;

export const blankLine = (): EditableLine => ({ key: newLineKey(), itemId: '', qty: 1000, rate: 0 });

export const fromDocLines = (lines: DocLine[]): EditableLine[] =>
  lines.map((l) => ({ key: newLineKey(), itemId: l.itemId, qty: l.qty, rate: l.rate }));

/** Per-line problems a form can show before sending (the service re-checks everything). */
export function lineErrors(lines: EditableLine[]): Record<string, string> {
  const errors: Record<string, string> = {};
  for (const l of lines) {
    if (!l.itemId) errors[l.key] = 'Pick an item';
    else if (!(l.qty > 0)) errors[l.key] = 'Quantity must be more than zero';
    else if (l.rate < 0) errors[l.key] = 'Rate cannot be negative';
  }
  return errors;
}
