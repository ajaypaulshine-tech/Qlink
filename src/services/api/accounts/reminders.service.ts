import type { DueCustomer, ReminderChannel, ReminderSettings } from '@/types/accounts';
import { get, post, put } from '../http';
import { nullToUndefined, toFils } from './convert';

/** Payment reminders over HTTP. Money arrives as "123.500" strings. */

const BASE = '/accounts/reminders';

type WireCustomer = Omit<DueCustomer, 'totalDue' | 'overdueAmount' | 'invoices'> & {
  totalDue: string;
  overdueAmount: string;
  invoices: Array<Omit<DueCustomer['invoices'][number], 'balance'> & { balance: string }>;
};

function toCustomer(row: WireCustomer): DueCustomer {
  return {
    ...nullToUndefined(row),
    totalDue: toFils(row.totalDue),
    overdueAmount: toFils(row.overdueAmount),
    invoices: row.invoices.map((i) => ({ ...i, balance: toFils(i.balance) })),
  };
}

export const reminderService = {
  async list(asOf?: string): Promise<{ asOf: string; customers: DueCustomer[] }> {
    const body = await get<{ asOf: string; customers: WireCustomer[] }>(BASE, asOf ? { asOf } : undefined);
    return { asOf: body.asOf, customers: body.customers.map(toCustomer) };
  },
  async record(customerId: string, channel: ReminderChannel, note?: string): Promise<DueCustomer> {
    return toCustomer(await post<WireCustomer>(BASE, { customerId, channel, note }));
  },
  async settings(): Promise<ReminderSettings> {
    return get<ReminderSettings>(`${BASE}/settings`);
  },
  async saveSettings(input: Pick<ReminderSettings, 'daysBefore' | 'repeatDays' | 'message'>): Promise<ReminderSettings> {
    return put<ReminderSettings>(`${BASE}/settings`, input);
  },
};
