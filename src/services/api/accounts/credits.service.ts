import { get, post } from '../http';
import { fromFils, toFils, unwrap } from './convert';
import type { ApplyCreditInput, AvailableCredit } from '../../mock/accounts';

/** Applying unused credit over HTTP: same signatures as services/mock/accounts/credits.service.ts. */

const BASE = '/accounts';

type ApiCredit = Omit<AvailableCredit, 'available'> & { available: string };

const toCredit = (row: ApiCredit): AvailableCredit => ({ ...row, available: toFils(row.available) });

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
