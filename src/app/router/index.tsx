import { createBrowserRouter, Navigate } from 'react-router-dom';
import { FullPageLoader, HomeRedirect, ProtectedRoute } from './ProtectedRoute';
import { RoleRoute } from './RoleRoute';
import { FeatureRoute } from './FeatureRoute';
import type { RouteObject } from 'react-router-dom';
import type { FeatureKey, ModuleKey } from '@/config/modules';
import { SUPER_ADMIN_ROLES } from '@/config/permissions';
import { NotFoundPage, UnauthorizedPage } from '@/components/common/ErrorPages';

// Layouts
import { SuperAdminLayout } from '@/components/layout/SuperAdminLayout';
import { AdminLayout } from '@/components/layout/AdminLayout';
import { HRLayout } from '@/components/layout/HRLayout';

// Auth
import { LoginPage } from '@/features/auth/pages/LoginPage';

/**
 * Pages load on first visit (one chunk each), so the login screen does not download the whole app.
 * Layouts and the login page stay in the main bundle.
 */
function page<M extends Record<string, unknown>>(load: () => Promise<M>, name: keyof M & string) {
  return async () => ({ Component: (await load())[name] as React.ComponentType });
}

/** Wraps a route in the company's module / feature check (see config/modules.ts). */
function gated(guard: { features?: FeatureKey[]; module?: ModuleKey; redirectToFirstAvailable?: boolean }, route: RouteObject): RouteObject {
  return { element: <FeatureRoute {...guard} />, children: [route] };
}

export const router = createBrowserRouter([
  { path: '/login', element: <LoginPage /> },
  { path: '/unauthorized', element: <UnauthorizedPage /> },
  { path: '/404', element: <NotFoundPage /> },

  // Protected routes
  {
    element: <ProtectedRoute />,
    hydrateFallbackElement: <FullPageLoader />,
    children: [
      // Root redirect
      { index: true, element: <HomeRedirect /> },

      // Printable documents (A4, no app chrome)
      {
        element: <RoleRoute allowedRoles={['ADMIN', 'ACCOUNTANT']} />,
        children: [
          gated({ module: 'accounts' }, { path: '/print/accounts/:kind/:id', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'PrintDocumentPage') }),
          gated({ features: ['accounts.payroll'] }, { path: '/print/payroll/:id', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'PayslipsPage') }),
          gated({ features: ['accounts.reminders'] }, { path: '/print/reminder/:customerId', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'ReminderLetterPage') }),
        ],
      },

      // SUPER ADMIN
      {
        element: <RoleRoute allowedRoles={SUPER_ADMIN_ROLES} />,
        children: [
          {
            path: '/super-admin',
            element: <SuperAdminLayout />,
            children: [
              { index: true, element: <Navigate to="/super-admin/dashboard" replace /> },
              { path: 'dashboard', lazy: page(() => import('@/features/dashboard/pages/SuperAdminDashboard'), 'SuperAdminDashboard') },
              { path: 'companies', lazy: page(() => import('@/features/companies/pages/CompaniesPage'), 'CompaniesPage') },
              { path: 'companies/:companyId', lazy: page(() => import('@/features/companies/pages/CompanyDetailPage'), 'CompanyDetailPage') },
              { path: 'sub-companies', lazy: page(() => import('@/features/sub-companies/pages/SubCompaniesPage'), 'SubCompaniesPage') },
              { path: 'sub-companies/:subCompanyId', lazy: page(() => import('@/features/sub-companies/pages/SubCompanyDetailPage'), 'SubCompanyDetailPage') },
              { path: 'devices', lazy: page(() => import('@/features/devices/pages/DevicesPage'), 'DevicesPage') },
              { path: 'devices/:deviceId', lazy: page(() => import('@/features/devices/pages/DeviceDetailPage'), 'DeviceDetailPage') },
              { path: 'users', lazy: page(() => import('@/features/users/pages/UsersPage'), 'UsersPage') },
              { path: 'activity-logs', lazy: page(() => import('@/features/activity-logs/pages/ActivityLogsPage'), 'ActivityLogsPage') },
            ],
          },
        ],
      },

      // ADMIN, and ACCOUNTANT for the Accounts package and their profile only
      {
        element: <RoleRoute allowedRoles={['ADMIN', 'ACCOUNTANT']} />,
        children: [
          {
            path: '/admin',
            element: <AdminLayout />,
            children: [
              { index: true, element: <HomeRedirect /> },
              { path: 'profile', lazy: page(() => import('@/features/profile/pages/ProfilePage'), 'ProfilePage') },
              {
                element: <RoleRoute allowedRoles={['ADMIN']} />,
                children: [
                  gated({ module: 'time', redirectToFirstAvailable: true }, { path: 'dashboard', lazy: page(() => import('@/features/dashboard/pages/AdminDashboard'), 'AdminDashboard') }),
                  gated({ features: ['time.attendance'] }, { path: 'attendance', lazy: page(() => import('@/features/attendance/pages/AttendancePage'), 'AttendancePage') }),
                  gated({ features: ['time.attendance'] }, { path: 'attendance/monthly', lazy: page(() => import('@/features/attendance/pages/MonthlyAttendancePage'), 'MonthlyAttendancePage') }),
                  gated({ features: ['time.attendance'] }, { path: 'attendance/:employeeId', lazy: page(() => import('@/features/attendance/pages/AttendanceDetailPage'), 'AttendanceDetailPage') }),
                  gated({ features: ['time.requests', 'time.leaves'] }, { path: 'requests', lazy: page(() => import('@/features/requests/pages/RequestsPage'), 'RequestsPage') }),
                  gated({ features: ['time.leaves'] }, { path: 'leaves', lazy: page(() => import('@/features/leaves/pages/LeavePage'), 'LeavePage') }),
                  { path: 'employees', lazy: page(() => import('@/features/employees/pages/EmployeesPage'), 'EmployeesPage') },
                  { path: 'employees/:employeeId', lazy: page(() => import('@/features/employees/pages/EmployeeDetailPage'), 'EmployeeDetailPage') },
                  gated({ features: ['time.devices'] }, { path: 'devices', lazy: page(() => import('@/features/devices/pages/DevicesPage'), 'DevicesPage') }),
                  gated({ features: ['time.devices'] }, { path: 'devices/:deviceId', lazy: page(() => import('@/features/devices/pages/DeviceDetailPage'), 'DeviceDetailPage') }),
                  gated({ features: ['time.reports'] }, { path: 'reports', lazy: page(() => import('@/features/reports/pages/ReportsPage'), 'ReportsPage') }),
                  { path: 'users', lazy: page(() => import('@/features/users/pages/UsersPage'), 'UsersPage') },
                  { path: 'configuration', lazy: page(() => import('@/features/configuration/pages/ConfigurationPage'), 'ConfigurationPage') },
                  { path: 'configuration/:section', lazy: page(() => import('@/features/configuration/pages/ConfigurationPage'), 'ConfigurationPage') },
                ],
              },
              // Accounts package (module 'accounts'); each area also needs its own feature.
              gated({ module: 'accounts' }, { path: 'accounts', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'AccountsIndex') }),
              gated({ features: ['accounts.sales'] }, {
                path: 'accounts/sales',
                children: [
                  { index: true, lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'SalesPage') },
                  { path: ':tab', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'SalesPage') },
                  { path: 'invoices/new', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'InvoiceFormPage') },
                  { path: 'invoices/:id', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'InvoiceViewPage') },
                  { path: 'invoices/:id/edit', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'InvoiceFormPage') },
                  { path: 'quotations/new', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'QuotationFormPage') },
                  { path: 'quotations/:id', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'QuotationViewPage') },
                  { path: 'quotations/:id/edit', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'QuotationFormPage') },
                  { path: 'credit-notes/new', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'CreditNoteFormPage') },
                  { path: 'credit-notes/:id', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'CreditNoteViewPage') },
                  { path: 'receipts/new', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'ReceiptFormPage') },
                  { path: 'receipts/:id', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'ReceiptViewPage') },
                  { path: 'delivery-notes/new', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'DeliveryNoteFormPage') },
                  { path: 'delivery-notes/:id', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'DeliveryNoteViewPage') },
                  { path: 'customers/:id', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'CustomerStatementPage') },
                ],
              }),
              gated({ module: 'accounts' }, { path: 'accounts/dashboard', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'AccountsDashboardPage') }),
              gated({ features: ['accounts.banking'] }, {
                path: 'accounts/banking',
                children: [
                  { index: true, lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'BankingPage') },
                  { path: ':tab', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'BankingPage') },
                  { path: 'transactions/new', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'MoneyVoucherFormPage') },
                  { path: 'vouchers/:id', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'VoucherViewPage') },
                ],
              }),
              gated({ features: ['accounts.reports'] }, {
                path: 'accounts/reports',
                children: [
                  { index: true, lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'AccountsReportsPage') },
                  { path: ':tab', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'AccountsReportsPage') },
                ],
              }),
              gated({ features: ['accounts.purchases'] }, {
                path: 'accounts/purchases',
                children: [
                  { index: true, lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'PurchasesPage') },
                  { path: ':tab', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'PurchasesPage') },
                  { path: 'orders/new', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'PurchaseOrderFormPage') },
                  { path: 'orders/:id', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'PurchaseOrderViewPage') },
                  { path: 'orders/:id/edit', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'PurchaseOrderFormPage') },
                  { path: 'bills/new', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'BillFormPage') },
                  { path: 'bills/:id', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'BillViewPage') },
                  { path: 'bills/:id/edit', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'BillFormPage') },
                  { path: 'returns/new', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'PurchaseReturnFormPage') },
                  { path: 'returns/:id', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'PurchaseReturnViewPage') },
                  { path: 'payments/new', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'VendorPaymentFormPage') },
                  { path: 'payments/:id', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'VendorPaymentViewPage') },
                  { path: 'vendors/:id', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'VendorStatementPage') },
                ],
              }),
              gated({ features: ['accounts.inventory'] }, {
                path: 'accounts/inventory',
                children: [
                  { index: true, lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'InventoryPage') },
                  { path: 'items/:id', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'ItemLedgerPage') },
                  { path: ':tab', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'InventoryPage') },
                  { path: 'adjustments/new', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'AdjustmentFormPage') },
                  { path: 'adjustments/:id', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'AdjustmentViewPage') },
                  { path: 'issues/new', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'MaterialIssueFormPage') },
                  { path: 'issues/:id', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'MaterialIssueViewPage') },
                ],
              }),
              gated({ features: ['accounts.reminders'] }, { path: 'accounts/reminders', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'RemindersPage') }),
              gated({ features: ['accounts.payroll'] }, {
                path: 'accounts/payroll',
                children: [
                  { index: true, lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'PayrollPage') },
                  { path: ':tab', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'PayrollPage') },
                  { path: 'runs/:id', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'PayrollRunPage') },
                ],
              }),
              gated({ features: ['accounts.accounting'] }, {
                path: 'accounts/accounting',
                children: [
                  { index: true, lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'AccountingPage') },
                  { path: ':tab', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'AccountingPage') },
                  { path: 'vouchers/new', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'JournalVoucherFormPage') },
                  { path: 'vouchers/:id', lazy: page(() => import('@/features/accounts/AccountsRoutes'), 'VoucherViewPage') },
                ],
              }),
            ],
          },
        ],
      },

      // HR
      {
        element: <RoleRoute allowedRoles={['HR']} />,
        children: [
          {
            path: '/hr',
            element: <HRLayout />,
            children: [
              { index: true, element: <Navigate to="/hr/dashboard" replace /> },
              gated({ module: 'time', redirectToFirstAvailable: true }, { path: 'dashboard', lazy: page(() => import('@/features/dashboard/pages/HRDashboard'), 'HRDashboard') }),
              { path: 'profile', lazy: page(() => import('@/features/profile/pages/ProfilePage'), 'ProfilePage') },
              gated({ features: ['time.attendance'] }, { path: 'attendance', lazy: page(() => import('@/features/attendance/pages/AttendancePage'), 'AttendancePage') }),
              gated({ features: ['time.attendance'] }, { path: 'attendance/monthly', lazy: page(() => import('@/features/attendance/pages/MonthlyAttendancePage'), 'MonthlyAttendancePage') }),
              gated({ features: ['time.attendance'] }, { path: 'attendance/:employeeId', lazy: page(() => import('@/features/attendance/pages/AttendanceDetailPage'), 'AttendanceDetailPage') }),
              gated({ features: ['time.requests', 'time.leaves'] }, { path: 'requests', lazy: page(() => import('@/features/requests/pages/RequestsPage'), 'RequestsPage') }),
              gated({ features: ['time.leaves'] }, { path: 'leaves', lazy: page(() => import('@/features/leaves/pages/LeavePage'), 'LeavePage') }),
              { path: 'employees', lazy: page(() => import('@/features/employees/pages/EmployeesPage'), 'EmployeesPage') },
              { path: 'employees/:employeeId', lazy: page(() => import('@/features/employees/pages/EmployeeDetailPage'), 'EmployeeDetailPage') },
              gated({ features: ['time.reports'] }, { path: 'reports', lazy: page(() => import('@/features/reports/pages/ReportsPage'), 'ReportsPage') }),
              { path: 'configuration', lazy: page(() => import('@/features/configuration/pages/ConfigurationPage'), 'ConfigurationPage') },
              { path: 'configuration/:section', lazy: page(() => import('@/features/configuration/pages/ConfigurationPage'), 'ConfigurationPage') },
            ],
          },
        ],
      },
    ],
  },
  { path: '*', element: <NotFoundPage /> },
]);
