import type { Account } from '@/types/accounts';
import type { PrintBank } from './DocumentTemplate';

/** Active bank accounts whose bank details can print on documents, in chart order. */
export function printableBanks(chart: Account[]): Account[] {
  return chart.filter((a) => a.isBank && !a.isGroup && a.status === 'ACTIVE' && a.bankDetails);
}

/**
 * The bank printed on invoices and quotations: the one chosen in print settings, or the first printable bank
 * account when none is chosen, so the details appear without any setup.
 */
export function printBank(chart: Account[], chosenId: string | undefined, accountName: string): PrintBank | undefined {
  const banks = printableBanks(chart);
  const details = (banks.find((a) => a.id === chosenId) ?? banks[0])?.bankDetails;
  return details && { bankName: details.bankName, accountName, accountNumber: details.accountNumber, iban: details.iban };
}
