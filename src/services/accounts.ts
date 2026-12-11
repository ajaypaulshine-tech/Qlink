/**
 * The one place the Accounts screens pick their data source (same switch as services/index.ts):
 * `VITE_USE_MOCK=true` → the in-memory mock, otherwise the backend under /api/v1/accounts.
 * Both must keep the same shape, which the `typeof` annotations enforce at compile time.
 */
import { env } from '@/config/environment';
import * as mock from './mock/accounts';
import * as api from './api/accounts';

const pick = <T>(mocked: T, real: T): T => (env.useMock ? mocked : real);

export const chartService: typeof mock.chartService = pick(mock.chartService, api.chartService);
export const customerService: typeof mock.customerService = pick(mock.customerService, api.customerService);
export const vendorService: typeof mock.vendorService = pick(mock.vendorService, api.vendorService);
export const itemService: typeof mock.itemService = pick(mock.itemService, api.itemService);
export const jobService: typeof mock.jobService = pick(mock.jobService, api.jobService);
export const seriesService: typeof mock.seriesService = pick(mock.seriesService, api.seriesService);
export const accountsSettingsService: typeof mock.accountsSettingsService = pick(mock.accountsSettingsService, api.accountsSettingsService);
export const quotationService: typeof mock.quotationService = pick(mock.quotationService, api.quotationService);
export const invoiceService: typeof mock.invoiceService = pick(mock.invoiceService, api.invoiceService);
export const deliveryNoteService: typeof mock.deliveryNoteService = pick(mock.deliveryNoteService, api.deliveryNoteService);
export const creditNoteService: typeof mock.creditNoteService = pick(mock.creditNoteService, api.creditNoteService);
export const receiptService: typeof mock.receiptService = pick(mock.receiptService, api.receiptService);
export const ledgerService: typeof mock.ledgerService = pick(mock.ledgerService, api.ledgerService);
export const billService: typeof mock.billService = pick(mock.billService, api.billService);
export const purchaseReturnService: typeof mock.purchaseReturnService = pick(mock.purchaseReturnService, api.purchaseReturnService);
export const vendorPaymentService: typeof mock.vendorPaymentService = pick(mock.vendorPaymentService, api.vendorPaymentService);
export const voucherService: typeof mock.voucherService = pick(mock.voucherService, api.voucherService);
export const bankingService: typeof mock.bankingService = pick(mock.bankingService, api.bankingService);
export const reconciliationService: typeof mock.reconciliationService = pick(mock.reconciliationService, api.reconciliationService);
export const adjustmentService: typeof mock.adjustmentService = pick(mock.adjustmentService, api.adjustmentService);
export const creditService: typeof mock.creditService = pick(mock.creditService, api.creditService);
export const reportsService: typeof mock.reportsService = pick(mock.reportsService, api.reportsService);
export const dashboardAccountsService: typeof mock.dashboardAccountsService = pick(mock.dashboardAccountsService, api.dashboardAccountsService);
export const migrationService: typeof mock.migrationService = pick(mock.migrationService, api.migrationService);

/** "Restore demo books" only means something for the in-memory mock; against the server it does nothing. */
export const resetAccountsState: () => void = env.useMock ? mock.resetAccountsState : () => undefined;

// Pure helpers and types the screens use: always the mock module's (no I/O).
export { isExpenseTarget } from './mock/accounts';
export type * from './mock/accounts';
