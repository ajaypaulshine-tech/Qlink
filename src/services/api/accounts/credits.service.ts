import { get, post } from '../http';
import { fromFils, nullToUndefined, toFils, unwrap, withFx } from './convert';
import type { ApplyCreditInput, AvailableCredit } from '@/types/accounts';

/** Applying unused credit over HTTP. */

const BASE = '/accounts';

type ApiCredit = Omit<AvailableCredit, 'available'> & { available: string };

const toCredit = (row: ApiCredit): AvailableCredit =>
  withFx({ ...nullToUndefined(row), available: toFils(row.available) }, row as unknown as Record<string, unknown>);

export const creditService = {
  async forCustomer(customerId: string): Promise<AvailableCredit[]> {
    return unwrap(await get<ApiCredit[]>(`${BASE}/customers/${customerId}/credits`)).map(toCredit);
  },

  async forVendor(vendorId: string): Promise<AvailableCredit[]> {
    return unwrap(await get<ApiCredit[]>(`${BASE}/vendors/${vendorId}/credits`)).map(toCredit);
  },

  async apply(input: ApplyCreditInput): Promise<void> {
    await post(`${BASE}/credits/apply`, { ...input, amount: fromFils(input.amount) });
  },
};
