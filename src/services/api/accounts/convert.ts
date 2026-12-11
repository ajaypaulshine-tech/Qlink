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
