import { parseKwd, toKwdString } from '@/lib/money';
import type { Fils, Qty } from '@/lib/money';

/**
 * Boundary conversions for the Accounts API (docs/ACCOUNTS_API.md 2.4). The API speaks decimal
 * strings with up to 3 places ("1234.500", "1.5"); the frontend keeps integer fils and
 * integer thousandths. Convert here, never in components.
 */

/** API amount/quantity string → integer fils / thousandths. */
export const toFils = (value: string | number | null | undefined): Fils => parseKwd(value);
export const toQty = (value: string | number | null | undefined): Qty => parseKwd(value);

/** Integer fils / thousandths → API string. */
export const fromFils = (value: Fils): string => toKwdString(value);
export const fromQty = (value: Qty): string => toKwdString(value);

/** Same, for optional values: undefined stays undefined (the field is omitted from the body). */
export const optFils = (value: string | null | undefined): Fils | undefined => (value == null ? undefined : parseKwd(value));
export const optString = (value: Fils | undefined): string | undefined => (value === undefined ? undefined : toKwdString(value));

/** The server sends `null` for empty fields; the frontend types use `undefined`. */
export function nullToUndefined<T extends object>(row: T): T {
  return Object.fromEntries(Object.entries(row).map(([k, v]) => [k, v === null ? undefined : v])) as T;
}

/** Server list responses may be a bare array or `{ data: [...] }` (spec 2.7). */
export function unwrap<T>(body: T[] | { data: T[] }): T[] {
  return Array.isArray(body) ? body : body.data;
}

/** Foreign-currency fields every priced document and line may carry (see types `FxFields` / `FxLineFields`). */
const FX_MONEY = ['fxTotal', 'fxDiscount', 'fxPaid', 'fxGain', 'fxRate', 'fxAmount', 'fxAvailable'] as const;

/**
 * Converts a document's or line's foreign amounts ("123.45" → thousandths) and its exchange rate (string → number).
 * KWD documents come back with `currencyCode: 'KWD'`, `exchangeRate: 1` and no foreign amounts.
 */
export function withFx<T extends object>(row: T, raw: Record<string, unknown>): T {
  const out = { ...row } as Record<string, unknown>;
  for (const key of FX_MONEY) if (raw[key] != null) out[key] = parseKwd(raw[key] as string);
  if (raw.exchangeRate != null) out.exchangeRate = Number(raw.exchangeRate);
  return out as T;
}

/** The currency fields of a request body: omitted for KWD (the party's currency then applies server side). */
export function fxBody(input: { currencyCode?: string; exchangeRate?: number }): Record<string, string> {
  if (!input.currencyCode) return {};
  if (input.currencyCode === 'KWD') return { currencyCode: 'KWD' };
  return { currencyCode: input.currencyCode, ...(input.exchangeRate ? { exchangeRate: String(input.exchangeRate) } : {}) };
}
