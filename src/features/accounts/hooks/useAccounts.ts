import { useEffect, useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import {
  accountsSettingsService,
  billService,
  purchaseOrderService,
  chartService,
  creditNoteService,
  customerService,
  deliveryNoteService,
  invoiceService,
  itemService,
  jobService,
  vehicleService,
  attachmentService,
  ledgerService,
  purchaseReturnService,
  quotationService,
  receiptService,
  seriesService,
  renumberService,
  vendorPaymentService,
  vendorService,
  adjustmentService,
  materialIssueService,
  bankingService,
  creditService,
  dashboardAccountsService,
  migrationService,
  reconciliationService,
  reportsService,
  voucherService,
  type AccountInput,
  type ApplyCreditInput,
  type BankAccountInput,
  type ImportKind,
  type ImportRow,
  type ItemInput,
  type PartyInput,
} from '@/services/accounts';
import type {
  CreditNoteInput,
  DeliveryNoteInput,
  ItemKind,
  Job,
  VehicleInput,
  NumberSeries,
  PurchaseBillInput,
  PurchaseOrderInput,
  PurchaseOrderStatus,
  PurchaseReturnInput,
  QuotationStatus,
  ReceiptInput,
  QuotationInput,
  SalesDocInput,
  VendorPaymentInput,
  ContraInput,
  JournalVoucherInput,
  MoneyInOutInput,
  StockAdjustmentInput,
  MaterialIssueInput,
  VoucherKind,
  RenumberInput,
} from '@/types/accounts';
import type { AccountsSettings, AttachKind } from '@/types/accounts';

/**
 * Query hooks for the Accounts package. Every successful mutation refreshes all queries
 * (lib/queryClient.ts), so balances, statuses and stock stay in step across screens.
 */
export const accKeys = {
  all: ['accounts'] as const,
  chart: () => [...accKeys.all, 'chart'] as const,
  balances: (asOf?: string) => [...accKeys.all, 'balances', asOf] as const,
  customers: (p?: object) => [...accKeys.all, 'customers', p] as const,
  customer: (id: string) => [...accKeys.all, 'customer', id] as const,
  items: (p?: object) => [...accKeys.all, 'items', p] as const,
  jobs: () => [...accKeys.all, 'jobs'] as const,
  vehicles: () => [...accKeys.all, 'vehicles'] as const,
  attachments: (kind: AttachKind, docId: string) => [...accKeys.all, 'attachments', kind, docId] as const,
  employees: () => [...accKeys.all, 'employees'] as const,
  series: () => [...accKeys.all, 'series'] as const,
  settings: () => [...accKeys.all, 'settings'] as const,
  company: () => [...accKeys.all, 'company'] as const,
  quotations: (p?: object) => [...accKeys.all, 'quotations', p] as const,
  quotation: (id: string) => [...accKeys.all, 'quotation', id] as const,
  invoices: (p?: object) => [...accKeys.all, 'invoices', p] as const,
  invoice: (id: string) => [...accKeys.all, 'invoice', id] as const,
  openInvoices: (customerId: string) => [...accKeys.all, 'openInvoices', customerId] as const,
  deliveryNotes: (p?: object) => [...accKeys.all, 'deliveryNotes', p] as const,
  deliveryNote: (id: string) => [...accKeys.all, 'deliveryNote', id] as const,
  remaining: (invoiceId: string) => [...accKeys.all, 'remaining', invoiceId] as const,
  creditNotes: (p?: object) => [...accKeys.all, 'creditNotes', p] as const,
  creditNote: (id: string) => [...accKeys.all, 'creditNote', id] as const,
  receipts: (p?: object) => [...accKeys.all, 'receipts', p] as const,
  receipt: (id: string) => [...accKeys.all, 'receipt', id] as const,
  entries: (p?: object) => [...accKeys.all, 'entries', p] as const,
  trialBalance: (p: object) => [...accKeys.all, 'trialBalance', p] as const,
  ledger: (p: object) => [...accKeys.all, 'ledger', p] as const,
  itemLedger: (id: string) => [...accKeys.all, 'itemLedger', id] as const,
  vendors: (p?: object) => [...accKeys.all, 'vendors', p] as const,
  vendor: (id: string) => [...accKeys.all, 'vendor', id] as const,
  bills: (p?: object) => [...accKeys.all, 'bills', p] as const,
  bill: (id: string) => [...accKeys.all, 'bill', id] as const,
  purchaseOrders: (p?: object) => [...accKeys.all, 'purchaseOrders', p] as const,
  purchaseOrder: (id: string) => [...accKeys.all, 'purchaseOrder', id] as const,
  openBills: (vendorId: string) => [...accKeys.all, 'openBills', vendorId] as const,
  purchaseReturns: (p?: object) => [...accKeys.all, 'purchaseReturns', p] as const,
  purchaseReturn: (id: string) => [...accKeys.all, 'purchaseReturn', id] as const,
  payments: (p?: object) => [...accKeys.all, 'payments', p] as const,
  payment: (id: string) => [...accKeys.all, 'payment', id] as const,
  bankAccounts: () => [...accKeys.all, 'bankAccounts'] as const,
  vouchers: (p?: object) => [...accKeys.all, 'vouchers', p] as const,
  voucher: (id: string) => [...accKeys.all, 'voucher', id] as const,
  reconciliation: (accountId: string, date: string) => [...accKeys.all, 'reconciliation', accountId, date] as const,
  adjustments: (p?: object) => [...accKeys.all, 'adjustments', p] as const,
  adjustment: (id: string) => [...accKeys.all, 'adjustment', id] as const,
  materialIssues: (p?: object) => [...accKeys.all, 'materialIssues', p] as const,
  materialIssue: (id: string) => [...accKeys.all, 'materialIssue', id] as const,
  credits: (side: string, partyId: string) => [...accKeys.all, 'credits', side, partyId] as const,
  report: (name: string, p: object) => [...accKeys.all, 'report', name, p] as const,
  dashboard: () => [...accKeys.all, 'dashboard'] as const,
};

// Accounting data changes with every posting, so always show fresh numbers, including when the user comes back
// to a tab left open while they posted in another one.
const fresh = { staleTime: 0, refetchOnWindowFocus: true };

// ── Setup ────────────────────────────────────────────────────────────────────
export const useChart = () => useQuery({ queryKey: accKeys.chart(), queryFn: () => chartService.list(), ...fresh });
export const useAccountBalances = (asOf?: string) =>
  useQuery({ queryKey: accKeys.balances(asOf), queryFn: () => chartService.balances(asOf), ...fresh });
export const useSaveAccount = () =>
  useMutation({ mutationFn: ({ id, input }: { id?: string; input: AccountInput }) => (id ? chartService.update(id, input) : chartService.create(input)) });
export const useDeleteAccount = () => useMutation({ mutationFn: (id: string) => chartService.remove(id) });

export const useCustomers = (p?: { search?: string; status?: string }) =>
  useQuery({ queryKey: accKeys.customers(p), queryFn: () => customerService.list(p), ...fresh });
export const useCustomer = (id: string) =>
  useQuery({ queryKey: accKeys.customer(id), queryFn: () => customerService.get(id), enabled: !!id, ...fresh });
export const useSaveCustomer = () =>
  useMutation({ mutationFn: ({ id, input }: { id?: string; input: PartyInput }) => (id ? customerService.update(id, input) : customerService.create(input)) });

export const useItems = (p?: { search?: string; kind?: ItemKind; status?: string }) =>
  useQuery({ queryKey: accKeys.items(p), queryFn: () => itemService.list(p), ...fresh });
export const useSaveItem = () =>
  useMutation({ mutationFn: ({ id, input }: { id?: string; input: ItemInput }) => (id ? itemService.update(id, input) : itemService.create(input)) });

export const useVehicles = () => useQuery({ queryKey: accKeys.vehicles(), queryFn: () => vehicleService.list(), ...fresh });
export const useSaveVehicle = () => useMutation({ mutationFn: (input: VehicleInput) => vehicleService.save(input) });
// ── Attachments ──────────────────────────────────────────────────────────────

export const useAttachments = (kind: AttachKind, docId: string) =>
  useQuery({ queryKey: accKeys.attachments(kind, docId), queryFn: () => attachmentService.list(kind, docId), enabled: !!docId });
export const useUploadAttachment = () =>
  useMutation({ mutationFn: ({ kind, docId, file }: { kind: AttachKind; docId: string; file: File }) => attachmentService.upload(kind, docId, file) });
export const useRemoveAttachment = () =>
  useMutation({ mutationFn: ({ kind, docId, id }: { kind: AttachKind; docId: string; id: string }) => attachmentService.remove(kind, docId, id) });

/** Uploads the files picked on a form once the document is saved; returns one message per file that failed. */
export function useAttachPicked() {
  const upload = useUploadAttachment();
  return async (kind: AttachKind, docId: string, files: File[]): Promise<string[]> => {
    const failed: string[] = [];
    for (const file of files) {
      try {
        await upload.mutateAsync({ kind, docId, file });
      } catch (err) {
        failed.push(`${file.name}: ${err instanceof Error ? err.message : 'not attached'}`);
      }
    }
    return failed;
  };
}

/** One attachment as an object URL for <img> or <iframe>; revoked when no longer shown. */
export function useAttachmentUrl(kind: AttachKind, docId: string, id: string | undefined) {
  const { data: blob, isLoading, error } = useQuery({
    queryKey: [...accKeys.attachments(kind, docId), 'file', id],
    queryFn: () => attachmentService.blob(kind, docId, id!),
    enabled: !!id,
    staleTime: Infinity,
    meta: { keepOnMutation: true },
  });
  const [url, setUrl] = useState<string>();
  useEffect(() => {
    if (!blob) return setUrl(undefined);
    const next = URL.createObjectURL(blob);
    setUrl(next);
    return () => URL.revokeObjectURL(next);
  }, [blob]);
  return { url, isLoading, error: error as Error | null };
}

export const useAccountsEmployees = () => useQuery({ queryKey: accKeys.employees(), queryFn: () => vehicleService.employees(), ...fresh });
export const useJobs = () => useQuery({ queryKey: accKeys.jobs(), queryFn: () => jobService.list(), ...fresh });
export const useSaveJob = () =>
  useMutation({ mutationFn: (input: { id?: string; code: string; name: string; customerId?: string; status: Job['status'] }) => jobService.save(input) });

export const useSeries = () => useQuery({ queryKey: accKeys.series(), queryFn: () => seriesService.list(), ...fresh });
export const useUpdateSeries = () =>
  useMutation({
    mutationFn: ({ docType, input }: { docType: NumberSeries['docType']; input: { prefix: string; nextNumber: number; padding: number } }) =>
      seriesService.update(docType, input),
  });

export const useRenumberHistory = (search?: string) =>
  useQuery({ queryKey: [...accKeys.all, 'renumber-history', search] as const, queryFn: () => renumberService.history(search), ...fresh });
export const useRenumberPreview = () => useMutation({ mutationFn: (input: RenumberInput) => renumberService.preview(input) });
export const useRenumber = () => useMutation({ mutationFn: (input: RenumberInput) => renumberService.apply(input) });

export const useAccountsSettings = () => useQuery({ queryKey: accKeys.settings(), queryFn: () => accountsSettingsService.get(), ...fresh });
export const usePrintCompany = () => useQuery({ queryKey: accKeys.company(), queryFn: () => accountsSettingsService.company() });
export const useUpdateAccountsSettings = () => useMutation({ mutationFn: (patch: Partial<AccountsSettings>) => accountsSettingsService.update(patch) });

// ── Sales ────────────────────────────────────────────────────────────────────
export const useQuotations = (p?: { customerId?: string; status?: QuotationStatus; search?: string }) =>
  useQuery({ queryKey: accKeys.quotations(p), queryFn: () => quotationService.list(p), ...fresh });
export const useQuotation = (id: string) =>
  useQuery({ queryKey: accKeys.quotation(id), queryFn: () => quotationService.get(id), enabled: !!id, ...fresh });
export const useSaveQuotation = () =>
  useMutation({ mutationFn: ({ id, input }: { id?: string; input: QuotationInput }) => (id ? quotationService.update(id, input) : quotationService.create(input)) });
export const useSetQuotationStatus = () =>
  useMutation({ mutationFn: ({ id, status }: { id: string; status: Exclude<QuotationStatus, 'CONVERTED'> }) => quotationService.setStatus(id, status) });
export const useConvertQuotation = () =>
  useMutation({ mutationFn: ({ id, proforma = false }: { id: string; proforma?: boolean }) => quotationService.convertToInvoice(id, { proforma }) });

export const useInvoices = (p?: { customerId?: string; status?: string; jobId?: string; search?: string; from?: string; to?: string }) =>
  useQuery({ queryKey: accKeys.invoices(p), queryFn: () => invoiceService.list(p), ...fresh });
export const useInvoice = (id: string) =>
  useQuery({ queryKey: accKeys.invoice(id), queryFn: () => invoiceService.get(id), enabled: !!id, ...fresh });
export const useSaveInvoice = () =>
  useMutation({
    mutationFn: ({ id, input, post }: { id?: string; input: SalesDocInput; post: boolean }) =>
      id ? invoiceService.update(id, input, { post }) : invoiceService.create(input, { post }),
  });
export const usePostInvoice = () => useMutation({ mutationFn: (id: string) => invoiceService.post(id) });
export const useDeleteDraftInvoice = () => useMutation({ mutationFn: (id: string) => invoiceService.deleteDraft(id) });
export const useCancelInvoice = () => useMutation({ mutationFn: ({ id, reason }: { id: string; reason: string }) => invoiceService.cancel(id, reason) });
export const useOpenInvoices = (customerId: string) =>
  useQuery({ queryKey: accKeys.openInvoices(customerId), queryFn: () => invoiceService.openForCustomer(customerId), enabled: !!customerId, ...fresh });

export const useDeliveryNotes = (p?: { invoiceId?: string; customerId?: string }) =>
  useQuery({ queryKey: accKeys.deliveryNotes(p), queryFn: () => deliveryNoteService.list(p), ...fresh });
export const useDeliveryNote = (id: string) =>
  useQuery({ queryKey: accKeys.deliveryNote(id), queryFn: () => deliveryNoteService.get(id), enabled: !!id, ...fresh });
export const useRemainingToDeliver = (invoiceId: string) =>
  useQuery({ queryKey: accKeys.remaining(invoiceId), queryFn: () => deliveryNoteService.remaining(invoiceId), enabled: !!invoiceId, ...fresh });
export const useCreateDeliveryNote = () => useMutation({ mutationFn: (input: DeliveryNoteInput) => deliveryNoteService.create(input) });

export const useCreditNotes = (p?: { customerId?: string; invoiceId?: string }) =>
  useQuery({ queryKey: accKeys.creditNotes(p), queryFn: () => creditNoteService.list(p), ...fresh });
export const useCreditNote = (id: string) =>
  useQuery({ queryKey: accKeys.creditNote(id), queryFn: () => creditNoteService.get(id), enabled: !!id, ...fresh });
export const useCreateCreditNote = () => useMutation({ mutationFn: (input: CreditNoteInput) => creditNoteService.create(input) });
export const useCancelCreditNote = () => useMutation({ mutationFn: ({ id, reason }: { id: string; reason: string }) => creditNoteService.cancel(id, reason) });

export const useReceipts = (p?: { customerId?: string; from?: string; to?: string }) =>
  useQuery({ queryKey: accKeys.receipts(p), queryFn: () => receiptService.list(p), ...fresh });
export const useReceipt = (id: string) =>
  useQuery({ queryKey: accKeys.receipt(id), queryFn: () => receiptService.get(id), enabled: !!id, ...fresh });
export const useCreateReceipt = () => useMutation({ mutationFn: (input: ReceiptInput) => receiptService.create(input) });
export const useCancelReceipt = () => useMutation({ mutationFn: ({ id, reason }: { id: string; reason: string }) => receiptService.cancel(id, reason) });

// ── Purchases ────────────────────────────────────────────────────────────────
export const useVendors = (p?: { search?: string; status?: string }) =>
  useQuery({ queryKey: accKeys.vendors(p), queryFn: () => vendorService.list(p), ...fresh });
export const useVendor = (id: string) =>
  useQuery({ queryKey: accKeys.vendor(id), queryFn: () => vendorService.get(id), enabled: !!id, ...fresh });
export const useSaveVendor = () =>
  useMutation({ mutationFn: ({ id, input }: { id?: string; input: PartyInput }) => (id ? vendorService.update(id, input) : vendorService.create(input)) });

export const useBills = (p?: { vendorId?: string; status?: string; jobId?: string; search?: string; from?: string; to?: string }) =>
  useQuery({ queryKey: accKeys.bills(p), queryFn: () => billService.list(p), ...fresh });
export const useBill = (id: string) =>
  useQuery({ queryKey: accKeys.bill(id), queryFn: () => billService.get(id), enabled: !!id, ...fresh });
export const useSaveBill = () =>
  useMutation({
    mutationFn: ({ id, input, post }: { id?: string; input: PurchaseBillInput; post: boolean }) =>
      id ? billService.update(id, input, { post }) : billService.create(input, { post }),
  });
export const usePostBill = () => useMutation({ mutationFn: (id: string) => billService.post(id) });
export const useDeleteDraftBill = () => useMutation({ mutationFn: (id: string) => billService.deleteDraft(id) });
export const useCancelBill = () => useMutation({ mutationFn: ({ id, reason }: { id: string; reason: string }) => billService.cancel(id, reason) });

export const usePurchaseOrders = (p?: { vendorId?: string; status?: PurchaseOrderStatus; search?: string }) =>
  useQuery({ queryKey: accKeys.purchaseOrders(p), queryFn: () => purchaseOrderService.list(p), ...fresh });
export const usePurchaseOrder = (id: string) =>
  useQuery({ queryKey: accKeys.purchaseOrder(id), queryFn: () => purchaseOrderService.get(id), enabled: !!id, ...fresh });
export const useSavePurchaseOrder = () =>
  useMutation({ mutationFn: ({ id, input }: { id?: string; input: PurchaseOrderInput }) => (id ? purchaseOrderService.update(id, input) : purchaseOrderService.create(input)) });
export const useSetPurchaseOrderStatus = () =>
  useMutation({ mutationFn: ({ id, status }: { id: string; status: 'DRAFT' | 'SENT' }) => purchaseOrderService.setStatus(id, status) });
export const useCancelPurchaseOrder = () =>
  useMutation({ mutationFn: ({ id, reason }: { id: string; reason: string }) => purchaseOrderService.cancel(id, reason) });
export const useConvertPurchaseOrder = () => useMutation({ mutationFn: (id: string) => purchaseOrderService.convertToBill(id) });
export const useOpenBills = (vendorId: string) =>
  useQuery({ queryKey: accKeys.openBills(vendorId), queryFn: () => billService.openForVendor(vendorId), enabled: !!vendorId, ...fresh });

export const usePurchaseReturns = (p?: { vendorId?: string; billId?: string }) =>
  useQuery({ queryKey: accKeys.purchaseReturns(p), queryFn: () => purchaseReturnService.list(p), ...fresh });
export const usePurchaseReturn = (id: string) =>
  useQuery({ queryKey: accKeys.purchaseReturn(id), queryFn: () => purchaseReturnService.get(id), enabled: !!id, ...fresh });
export const useCreatePurchaseReturn = () => useMutation({ mutationFn: (input: PurchaseReturnInput) => purchaseReturnService.create(input) });
export const useCancelPurchaseReturn = () =>
  useMutation({ mutationFn: ({ id, reason }: { id: string; reason: string }) => purchaseReturnService.cancel(id, reason) });

export const useVendorPayments = (p?: { vendorId?: string; from?: string; to?: string }) =>
  useQuery({ queryKey: accKeys.payments(p), queryFn: () => vendorPaymentService.list(p), ...fresh });
export const useVendorPayment = (id: string) =>
  useQuery({ queryKey: accKeys.payment(id), queryFn: () => vendorPaymentService.get(id), enabled: !!id, ...fresh });
export const useCreateVendorPayment = () => useMutation({ mutationFn: (input: VendorPaymentInput) => vendorPaymentService.create(input) });
export const useCancelVendorPayment = () =>
  useMutation({ mutationFn: ({ id, reason }: { id: string; reason: string }) => vendorPaymentService.cancel(id, reason) });

// ── Banking and vouchers ─────────────────────────────────────────────────────
export const useBankAccounts = () => useQuery({ queryKey: accKeys.bankAccounts(), queryFn: () => bankingService.accounts(), ...fresh });
export const useCreateBankAccount = () => useMutation({ mutationFn: (input: BankAccountInput) => bankingService.createBankAccount(input) });
export const useVouchers = (p?: { kind?: VoucherKind; accountId?: string; from?: string; to?: string; search?: string }) =>
  useQuery({ queryKey: accKeys.vouchers(p), queryFn: () => voucherService.list(p), ...fresh });
export const useVoucher = (id: string) => useQuery({ queryKey: accKeys.voucher(id), queryFn: () => voucherService.get(id), enabled: !!id, ...fresh });
export const useMoneyInOut = () => useMutation({ mutationFn: (input: MoneyInOutInput) => voucherService.moneyInOut(input) });
export const useContra = () => useMutation({ mutationFn: (input: ContraInput) => voucherService.contra(input) });
export const useJournalVoucher = () => useMutation({ mutationFn: (input: JournalVoucherInput) => voucherService.journal(input) });
export const useCancelVoucher = () => useMutation({ mutationFn: ({ id, reason }: { id: string; reason: string }) => voucherService.cancel(id, reason) });
export const useReconciliation = (accountId: string, statementDate: string) =>
  useQuery({ queryKey: accKeys.reconciliation(accountId, statementDate), queryFn: () => reconciliationService.get(accountId, statementDate), enabled: !!accountId && !!statementDate, ...fresh });
export const useSetCleared = () =>
  useMutation({ mutationFn: ({ accountId, entryIds, clearedOn }: { accountId: string; entryIds: string[]; clearedOn: string | null }) => reconciliationService.setCleared(accountId, entryIds, clearedOn) });

// ── Stock adjustments ────────────────────────────────────────────────────────
export const useAdjustments = (p?: { itemId?: string }) => useQuery({ queryKey: accKeys.adjustments(p), queryFn: () => adjustmentService.list(p), ...fresh });
export const useAdjustment = (id: string) => useQuery({ queryKey: accKeys.adjustment(id), queryFn: () => adjustmentService.get(id), enabled: !!id, ...fresh });
export const useCreateAdjustment = () => useMutation({ mutationFn: (input: StockAdjustmentInput) => adjustmentService.create(input) });
export const useCancelAdjustment = () => useMutation({ mutationFn: ({ id, reason }: { id: string; reason: string }) => adjustmentService.cancel(id, reason) });

// ── Material issues ──────────────────────────────────────────────────────────
export const useMaterialIssues = (p?: { jobId?: string }) => useQuery({ queryKey: accKeys.materialIssues(p), queryFn: () => materialIssueService.list(p), ...fresh });
export const useMaterialIssue = (id: string) => useQuery({ queryKey: accKeys.materialIssue(id), queryFn: () => materialIssueService.get(id), enabled: !!id, ...fresh });
export const useCreateMaterialIssue = () => useMutation({ mutationFn: (input: MaterialIssueInput) => materialIssueService.create(input) });
export const useCancelMaterialIssue = () => useMutation({ mutationFn: ({ id, reason }: { id: string; reason: string }) => materialIssueService.cancel(id, reason) });

// ── Credits ──────────────────────────────────────────────────────────────────
export const useAvailableCredits = (side: 'customer' | 'vendor', partyId: string) =>
  useQuery({
    queryKey: accKeys.credits(side, partyId),
    queryFn: () => (side === 'customer' ? creditService.forCustomer(partyId) : creditService.forVendor(partyId)),
    enabled: !!partyId,
    ...fresh,
  });
export const useApplyCredit = () => useMutation({ mutationFn: (input: ApplyCreditInput) => creditService.apply(input) });

// ── Reports and dashboard ────────────────────────────────────────────────────
export const useProfitAndLoss = (p: { from: string; to: string }) => useQuery({ queryKey: accKeys.report('pl', p), queryFn: () => reportsService.profitAndLoss(p), ...fresh });
export const useBalanceSheet = (p: { asOf: string }) => useQuery({ queryKey: accKeys.report('bs', p), queryFn: () => reportsService.balanceSheet(p), ...fresh });
export const useAgeing = (p: { side: 'customers' | 'vendors'; asOf: string }) => useQuery({ queryKey: accKeys.report('ageing', p), queryFn: () => reportsService.ageing(p), ...fresh });
export const useJobCosting = () => useQuery({ queryKey: accKeys.report('jobs', {}), queryFn: () => reportsService.jobCosting(), ...fresh });
export const useJobCostingDetail = (jobId: string) =>
  useQuery({ queryKey: accKeys.report('job', { jobId }), queryFn: () => reportsService.jobDetail(jobId), enabled: !!jobId, ...fresh });
export const useItemActivity = (itemId: string, p: { from: string; to: string }) =>
  useQuery({ queryKey: accKeys.report('item', { itemId, ...p }), queryFn: () => reportsService.itemActivity(itemId, p), enabled: !!itemId, ...fresh });
export const useExpenseTags = (p: { from: string; to: string }) =>
  useQuery({ queryKey: accKeys.report('expense-tags', p), queryFn: () => reportsService.expenseTags(p), ...fresh });
export const useStockReport = (p: { from: string; to: string }) => useQuery({ queryKey: accKeys.report('stock', p), queryFn: () => reportsService.stock(p), ...fresh });
export const useAnalysis = (p: { side: 'sales' | 'purchases'; by: 'party' | 'item'; from: string; to: string }) =>
  useQuery({ queryKey: accKeys.report('analysis', p), queryFn: () => reportsService.analysis(p), ...fresh });
export const useAccountsDashboard = () => useQuery({ queryKey: accKeys.dashboard(), queryFn: () => dashboardAccountsService.get(), ...fresh });

// ── Migration ────────────────────────────────────────────────────────────────
export const useCheckImport = () => useMutation({ mutationFn: ({ kind, rows }: { kind: ImportKind; rows: ImportRow[] }) => migrationService.check(kind, rows) });
export const useRunImport = () => useMutation({ mutationFn: ({ kind, rows }: { kind: ImportKind; rows: ImportRow[] }) => migrationService.import(kind, rows) });

// ── Ledger ───────────────────────────────────────────────────────────────────
export const useJournalEntries = (p?: { from?: string; to?: string; docType?: string; search?: string }) =>
  useQuery({ queryKey: accKeys.entries(p), queryFn: () => ledgerService.entries(p), ...fresh });
export const useTrialBalance = (p: { from?: string; to: string }) =>
  useQuery({ queryKey: accKeys.trialBalance(p), queryFn: () => ledgerService.trialBalance(p), ...fresh });
export const useAccountLedger = (p: { accountId?: string; customerId?: string; vendorId?: string; from?: string; to?: string }, enabled = true) =>
  useQuery({ queryKey: accKeys.ledger(p), queryFn: () => ledgerService.accountLedger(p), enabled, ...fresh });
export const useItemLedger = (itemId: string) =>
  useQuery({ queryKey: accKeys.itemLedger(itemId), queryFn: () => ledgerService.itemLedger(itemId), enabled: !!itemId, ...fresh });
