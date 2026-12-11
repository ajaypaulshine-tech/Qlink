import { post } from '../http';
import { fromFils, fromQty, nullToUndefined } from './convert';
import type { ImportCheck, ImportKind, ImportRow } from '../../mock/accounts';

/** Legacy migration over HTTP: same signatures as services/mock/accounts/migration.service.ts. */

const BASE = '/accounts/import';

const MONEY_FIELDS = new Set(['purchasePrice', 'sellingPrice', 'openingRate', 'amount', 'debit', 'credit']);
const QTY_FIELDS = new Set(['openingQty']);

/** Frontend rows hold integer fils / thousandths; the API takes decimal strings. */
function toBody(rows: ImportRow[]) {
  return {
    rows: rows.map((row) =>
      Object.fromEntries(
        Object.entries(row).map(([key, value]) => {
          if (typeof value === 'number' && MONEY_FIELDS.has(key)) return [key, fromFils(value)];
          if (typeof value === 'number' && QTY_FIELDS.has(key)) return [key, fromQty(value)];
          return [key, value];
        })
      )
    ),
  };
}

export const migrationService = {
  async check(kind: ImportKind, rows: ImportRow[]): Promise<ImportCheck> {
    const raw = await post<ImportCheck>(`${BASE}/${kind}/check`, toBody(rows));
    return { ...raw, rows: raw.rows.map(nullToUndefined) };
  },

  async import(kind: ImportKind, rows: ImportRow[]): Promise<{ imported: number }> {
    return post<{ imported: number }>(`${BASE}/${kind}`, toBody(rows));
  },
};
