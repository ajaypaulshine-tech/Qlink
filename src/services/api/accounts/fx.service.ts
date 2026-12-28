import type { Currency, ExchangeRate, Revaluation } from '@/types/accounts';
import { get, post, put } from '../http';
import { nullToUndefined, toFils } from './convert';

/** Currencies, exchange rates and month-end revaluation over HTTP. Rates arrive as "0.30720000" strings. */

const num = (v: unknown) => (v == null ? undefined : Number(v));

const toCurrency = (row: Record<string, unknown>): Currency =>
  ({ ...nullToUndefined(row), rate: num(row.rate) }) as Currency;
const toRate = (row: Record<string, unknown>): ExchangeRate => ({ ...nullToUndefined(row), rate: Number(row.rate) }) as ExchangeRate;

function toRevaluation(row: Record<string, unknown>): Revaluation {
  const r = nullToUndefined(row) as unknown as Revaluation & { totalDifference: string; lines: Array<Record<string, string>> };
  return {
    ...r,
    totalDifference: toFils(r.totalDifference),
    lines: (row.lines as Array<Record<string, string>>).map((l) => ({
      ...(l as unknown as Revaluation['lines'][number]),
      fxBalance: toFils(l.fxBalance), bookBalance: toFils(l.bookBalance), revaluedBalance: toFils(l.revaluedBalance),
      difference: toFils(l.difference), closingRate: Number(l.closingRate),
    })),
  };
}

export const fxService = {
  async currencies(): Promise<Currency[]> {
    return (await get<Record<string, unknown>[]>('/accounts/currencies')).map(toCurrency);
  },
  async saveCurrency(input: { code: string; name: string; decimals: number; status: Currency['status']; rate?: number; rateDate?: string }): Promise<Currency> {
    return toCurrency(await put('/accounts/currencies', { ...input, rate: input.rate === undefined ? null : String(input.rate) }));
  },
  async rates(code: string): Promise<ExchangeRate[]> {
    return (await get<Record<string, unknown>[]>(`/accounts/currencies/${code}/rates`)).map(toRate);
  },
  async saveRate(code: string, date: string, rate: number): Promise<ExchangeRate[]> {
    return (await post<Record<string, unknown>[]>(`/accounts/currencies/${code}/rates`, { date, rate: String(rate) })).map(toRate);
  },
  /** The rate a document in `code` dated `date` takes (1 for KWD). */
  async rateOn(code: string, date: string): Promise<number> {
    return Number((await get<{ rate: string }>(`/accounts/currencies/${code}/rate`, { date })).rate);
  },
  async revaluations(): Promise<Revaluation[]> {
    return (await get<Record<string, unknown>[]>('/accounts/fx-revaluations')).map(toRevaluation);
  },
  async previewRevaluation(periodEnd: string, rates: Record<string, number>): Promise<Revaluation> {
    return toRevaluation(await post('/accounts/fx-revaluations/preview', { periodEnd, rates: stringRates(rates) }));
  },
  async postRevaluation(periodEnd: string, rates: Record<string, number>): Promise<Revaluation> {
    return toRevaluation(await post('/accounts/fx-revaluations', { periodEnd, rates: stringRates(rates) }));
  },
  async cancelRevaluation(id: string, reason: string): Promise<Revaluation> {
    return toRevaluation(await post(`/accounts/fx-revaluations/${id}/cancel`, { reason }));
  },
};

const stringRates = (rates: Record<string, number>) => Object.fromEntries(Object.entries(rates).map(([k, v]) => [k, String(v)]));
