import { Navigate } from 'react-router-dom';
import { useFeatureAccess } from '@/features/modules/hooks/useModules';
import { SalesDocFormPage } from './sales/SalesDocFormPage';
import { SalesDocViewPage } from './sales/SalesDocViewPage';
import { PurchaseDocFormPage } from './purchases/PurchaseDocFormPage';
import { PurchaseDocViewPage } from './purchases/PurchaseDocViewPage';
import { ACC } from './components/shared';

/**
 * Route entry points for the Accounts package, loaded as one chunk. Wrappers pass the document
 * kind to the shared form and view pages.
 */
export { SalesPage } from './sales/SalesPage';
export { ReceiptFormPage, ReceiptViewPage } from './sales/ReceiptPages';
export { DeliveryNoteFormPage, DeliveryNoteViewPage } from './sales/DeliveryNotePages';
export { CustomerStatementPage } from './sales/CustomerStatementPage';
export { PurchasesPage } from './purchases/PurchasesPage';
export { VendorPaymentFormPage, VendorPaymentViewPage } from './purchases/VendorPaymentPages';
export { PurchaseOrderFormPage, PurchaseOrderViewPage } from './purchases/PurchaseOrderPages';
export { VendorStatementPage } from './purchases/VendorStatementPage';
export { InventoryPage, ItemLedgerPage } from './inventory/InventoryPages';
export { AdjustmentFormPage, AdjustmentViewPage } from './inventory/AdjustmentPages';
export { MaterialIssueFormPage, MaterialIssueViewPage } from './inventory/MaterialIssuePages';
export { BankingPage } from './banking/BankingPage';
export { MoneyVoucherFormPage } from './banking/MoneyVoucherFormPage';
export { VoucherViewPage } from './banking/VoucherViewPage';
export { JournalVoucherFormPage } from './accounting/JournalVoucherPages';
export { AccountsReportsPage } from './reports/ReportsPage';
export { AccountsDashboardPage } from './dashboard/AccountsDashboardPage';
export { AccountingPage } from './accounting/AccountingPage';
export { PayrollPage } from './payroll/PayrollPage';
export { PayrollRunPage } from './payroll/PayrollRunPage';
export { PayslipsPage } from './payroll/PayslipsPage';
export { RemindersPage } from './reminders/RemindersPage';
export { ReminderLetterPage } from './reminders/ReminderLetterPage';
export { PrintDocumentPage } from './print/PrintDocumentPage';

export const InvoiceFormPage = () => <SalesDocFormPage kind="invoice" />;
export const InvoiceViewPage = () => <SalesDocViewPage kind="invoice" />;
export const QuotationFormPage = () => <SalesDocFormPage kind="quotation" />;
export const QuotationViewPage = () => <SalesDocViewPage kind="quotation" />;
export const CreditNoteFormPage = () => <SalesDocFormPage kind="credit-note" />;
export const CreditNoteViewPage = () => <SalesDocViewPage kind="credit-note" />;
export const BillFormPage = () => <PurchaseDocFormPage kind="bill" />;
export const BillViewPage = () => <PurchaseDocViewPage kind="bill" />;
export const PurchaseReturnFormPage = () => <PurchaseDocFormPage kind="return" />;
export const PurchaseReturnViewPage = () => <PurchaseDocViewPage kind="return" />;

/** /admin/accounts → the Accounts dashboard (every subscriber has it). */
export function AccountsIndex() {
  const access = useFeatureAccess();
  if (access.isLoading) return null;
  if (access.isModuleEnabled('accounts')) return <Navigate to={`${ACC}/dashboard`} replace />;
  const first = (
    [
      ['accounts.sales', 'sales'],
      ['accounts.purchases', 'purchases'],
      ['accounts.inventory', 'inventory'],
      ['accounts.accounting', 'accounting'],
    ] as const
  ).find(([f]) => access.isFeatureEnabled(f));
  return <Navigate to={first ? `${ACC}/${first[1]}` : '/admin/employees'} replace />;
}
