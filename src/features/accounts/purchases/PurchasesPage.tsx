import { useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { Plus } from 'lucide-react';
import { PageHeader } from '@/components/common/PageHeader';
import { Tabs } from '@/components/ui/Tabs';
import { Button } from '@/components/ui/Button';
import { Select } from '@/components/ui/Select';
import { Input } from '@/components/ui/Input';
import { DataTable, type Column } from '@/components/tables/DataTable';
import { formatDate } from '@/utils/date';
import type { PartyWithBalance, PurchaseOrder, PurchaseOrderStatus, PurchaseReturn, Vendor, VendorPayment } from '@/types/accounts';
import type { BillView } from '@/services/accounts';
import { useBills, usePurchaseOrders, usePurchaseReturns, useSaveVendor, useVendorPayments, useVendors } from '../hooks/useAccounts';
import { useAccountsAccess, useLookups } from '../hooks/useAccountsAccess';
import { DocStatus, Kwd } from '../components/Money';
import { ACC } from '../components/shared';
import { CustomerFormDialog } from '../sales/CustomerFormDialog';

const TABS = [
  { id: 'orders', label: 'Purchase Orders' },
  { id: 'bills', label: 'Bills' },
  { id: 'returns', label: 'Purchase Returns' },
  { id: 'payments', label: 'Payments' },
  { id: 'vendors', label: 'Vendors' },
];

const NEW_LABEL: Record<string, string> = {
  orders: 'New purchase order',
  bills: 'New bill',
  returns: 'New return',
  payments: 'Record payment',
  vendors: 'New vendor',
};

export function PurchasesPage() {
  const { tab = 'bills' } = useParams<{ tab?: string }>();
  const navigate = useNavigate();
  const { canManage } = useAccountsAccess();
  const saveVendor = useSaveVendor();
  const [vendorDialog, setVendorDialog] = useState<{ open: boolean; vendor?: Vendor }>({ open: false });

  function onNew() {
    if (tab === 'vendors') return setVendorDialog({ open: true });
    navigate(`${ACC}/purchases/${tab}/new`);
  }

  return (
    <div className="page-container">
      <PageHeader
        title="Purchases"
        subtitle="Vendor bills, purchase returns and payments to vendors in KWD"
        breadcrumbs={[{ label: 'Accounts' }, { label: 'Purchases' }]}
        action={canManage && NEW_LABEL[tab] && <Button leftIcon={<Plus className="h-4 w-4" />} onClick={onNew}>{NEW_LABEL[tab]}</Button>}
      />
      <Tabs tabs={TABS} activeTab={tab} onChange={(t) => navigate(`${ACC}/purchases/${t}`, { replace: true })} />

      {tab === 'orders' && <OrderList />}
      {tab === 'bills' && <BillList />}
      {tab === 'returns' && <ReturnList />}
      {tab === 'payments' && <PaymentList />}
      {tab === 'vendors' && <VendorList onEdit={(vendor) => setVendorDialog({ open: true, vendor })} />}

      <CustomerFormDialog
        kind="vendor"
        open={vendorDialog.open}
        vendor={vendorDialog.vendor}
        onClose={() => setVendorDialog({ open: false })}
        onSaveVendor={(args) => saveVendor.mutateAsync(args)}
      />
    </div>
  );
}

const STATUS_FILTER = [
  { label: 'All statuses', value: '' },
  { label: 'Draft', value: 'DRAFT' },
  { label: 'Unpaid', value: 'UNPAID' },
  { label: 'Partially paid', value: 'PARTIAL' },
  { label: 'Overdue', value: 'OVERDUE' },
  { label: 'Paid', value: 'PAID' },
  { label: 'Cancelled', value: 'CANCELLED' },
];

const ORDER_STATUS_FILTER = [
  { label: 'All statuses', value: '' },
  { label: 'Draft', value: 'DRAFT' },
  { label: 'Sent', value: 'SENT' },
  { label: 'Converted to bill', value: 'CONVERTED' },
  { label: 'Cancelled', value: 'CANCELLED' },
];

function OrderList() {
  const navigate = useNavigate();
  const { vendorName, jobCode } = useLookups();
  const [status, setStatus] = useState('');
  const [search, setSearch] = useState('');
  const { data = [], isLoading, error, refetch } = usePurchaseOrders({ status: (status || undefined) as PurchaseOrderStatus | undefined, search: search || undefined });
  const columns: Column<PurchaseOrder>[] = [
    { key: 'number', header: 'Order', sortable: true, sortValue: (r) => r.number, accessor: (r) => <span className="font-medium text-surface-900">{r.number}</span> },
    { key: 'date', header: 'Date', sortable: true, sortValue: (r) => r.date, accessor: (r) => formatDate(r.date) },
    { key: 'vendor', header: 'Vendor', sortable: true, sortValue: (r) => vendorName(r.vendorId), accessor: (r) => vendorName(r.vendorId) },
    { key: 'expected', header: 'Expected', sortable: true, sortValue: (r) => r.expectedDate, accessor: (r) => formatDate(r.expectedDate) },
    { key: 'job', header: 'Job', accessor: (r) => jobCode(r.jobId) || '-' },
    { key: 'reference', header: 'Reference', accessor: (r) => r.reference || '-' },
    { key: 'total', header: 'Total', sortable: true, sortValue: (r) => r.total, className: 'text-right', headerClassName: 'text-right', accessor: (r) => <Kwd value={r.total} /> },
    { key: 'status', header: 'Status', accessor: (r) => <DocStatus status={r.status} /> },
  ];
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-3">
        <div className="w-48"><Select options={ORDER_STATUS_FILTER} value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status" /></div>
        <div className="w-64"><Input placeholder="Search order number or reference" value={search} maxLength={50} onChange={(e) => setSearch(e.target.value)} aria-label="Search purchase orders" /></div>
      </div>
      <DataTable data={data} columns={columns} keyExtractor={(r) => r.id} loading={isLoading} error={error ? (error as Error).message : null} onRetry={refetch}
        onRowClick={(r) => navigate(`${ACC}/purchases/orders/${r.id}`)}
        emptyState={{ title: 'No purchase orders yet', description: 'Create one to order goods from a vendor, then convert it into a bill when their invoice arrives.' }} />
    </div>
  );
}

function BillList() {
  const navigate = useNavigate();
  const { vendorName, jobCode } = useLookups();
  const [status, setStatus] = useState('');
  const [search, setSearch] = useState('');
  const { data = [], isLoading, error, refetch } = useBills({ status: status || undefined, search: search || undefined });
  const columns: Column<BillView>[] = [
    { key: 'number', header: 'Bill', sortable: true, sortValue: (r) => r.number || 'zz', accessor: (r) => <span className="font-medium text-surface-900">{r.number || 'Draft'}</span> },
    { key: 'vendorRef', header: 'Vendor invoice', accessor: (r) => r.vendorRef || '-' },
    { key: 'date', header: 'Date', sortable: true, sortValue: (r) => r.date, accessor: (r) => formatDate(r.date) },
    { key: 'vendor', header: 'Vendor', sortable: true, sortValue: (r) => vendorName(r.vendorId), accessor: (r) => vendorName(r.vendorId) },
    { key: 'job', header: 'Job', accessor: (r) => jobCode(r.jobId) || '-' },
    { key: 'due', header: 'Due', sortable: true, sortValue: (r) => r.dueDate, accessor: (r) => formatDate(r.dueDate) },
    { key: 'total', header: 'Total', sortable: true, sortValue: (r) => r.total, className: 'text-right', headerClassName: 'text-right', accessor: (r) => <Kwd value={r.total} /> },
    { key: 'balance', header: 'Balance', sortable: true, sortValue: (r) => r.balance, className: 'text-right', headerClassName: 'text-right', accessor: (r) => <Kwd value={r.balance} muted /> },
    { key: 'status', header: 'Status', accessor: (r) => <DocStatus status={r.paymentStatus} /> },
  ];
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-3">
        <div className="w-44"><Select options={STATUS_FILTER} value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status" /></div>
        <div className="w-64"><Input placeholder="Search bill, vendor invoice or reference" value={search} maxLength={50} onChange={(e) => setSearch(e.target.value)} aria-label="Search bills" /></div>
      </div>
      <DataTable data={data} columns={columns} keyExtractor={(r) => r.id} loading={isLoading} error={error ? (error as Error).message : null} onRetry={refetch}
        onRowClick={(r) => navigate(`${ACC}/purchases/bills/${r.id}`)}
        emptyState={{ title: 'No bills yet', description: 'Enter a vendor invoice to record stock received or an expense.' }} />
    </div>
  );
}

function ReturnList() {
  const navigate = useNavigate();
  const { vendorName } = useLookups();
  const { data = [], isLoading, error, refetch } = usePurchaseReturns();
  const { data: bills = [] } = useBills();
  const billNo = (id?: string) => bills.find((b) => b.id === id)?.number ?? '-';
  const columns: Column<PurchaseReturn>[] = [
    { key: 'number', header: 'Return', sortable: true, sortValue: (r) => r.number, accessor: (r) => <span className="font-medium text-surface-900">{r.number}</span> },
    { key: 'date', header: 'Date', sortable: true, sortValue: (r) => r.date, accessor: (r) => formatDate(r.date) },
    { key: 'vendor', header: 'Vendor', accessor: (r) => vendorName(r.vendorId) },
    { key: 'bill', header: 'Against bill', accessor: (r) => billNo(r.billId) },
    { key: 'total', header: 'Total', sortable: true, sortValue: (r) => r.total, className: 'text-right', headerClassName: 'text-right', accessor: (r) => <Kwd value={r.total} /> },
    { key: 'status', header: 'Status', accessor: (r) => <DocStatus status={r.status} /> },
  ];
  return <DataTable data={data} columns={columns} keyExtractor={(r) => r.id} loading={isLoading} error={error ? (error as Error).message : null} onRetry={refetch}
    onRowClick={(r) => navigate(`${ACC}/purchases/returns/${r.id}`)}
    emptyState={{ title: 'No purchase returns yet', description: 'Open a posted bill and choose "Return to vendor".' }} />;
}

function PaymentList() {
  const navigate = useNavigate();
  const { vendorName } = useLookups();
  const { data = [], isLoading, error, refetch } = useVendorPayments();
  const columns: Column<VendorPayment>[] = [
    { key: 'number', header: 'Payment', sortable: true, sortValue: (r) => r.number, accessor: (r) => <span className="font-medium text-surface-900">{r.number}</span> },
    { key: 'date', header: 'Date', sortable: true, sortValue: (r) => r.date, accessor: (r) => formatDate(r.date) },
    { key: 'vendor', header: 'Vendor', accessor: (r) => vendorName(r.vendorId) },
    { key: 'method', header: 'Method', accessor: (r) => (r.method === 'CASH' ? 'Cash' : 'Bank') },
    { key: 'amount', header: 'Amount', sortable: true, sortValue: (r) => r.amount, className: 'text-right', headerClassName: 'text-right', accessor: (r) => <Kwd value={r.amount} /> },
    { key: 'unallocated', header: 'Advance', className: 'text-right', headerClassName: 'text-right', accessor: (r) => <Kwd value={r.amount - r.allocations.reduce((s, a) => s + a.amount, 0)} muted /> },
    { key: 'status', header: 'Status', accessor: (r) => <DocStatus status={r.status} /> },
  ];
  return <DataTable data={data} columns={columns} keyExtractor={(r) => r.id} loading={isLoading} error={error ? (error as Error).message : null} onRetry={refetch}
    onRowClick={(r) => navigate(`${ACC}/purchases/payments/${r.id}`)} emptyState={{ title: 'No payments yet' }} />;
}

function VendorList({ onEdit }: { onEdit: (v: Vendor) => void }) {
  const navigate = useNavigate();
  const { canManage } = useAccountsAccess();
  const [search, setSearch] = useState('');
  const { data = [], isLoading, error, refetch } = useVendors({ search: search || undefined });
  const columns: Column<PartyWithBalance<Vendor>>[] = [
    { key: 'code', header: 'Code', sortable: true, sortValue: (r) => r.party.code, accessor: (r) => <span className="font-medium text-surface-900">{r.party.code}</span> },
    { key: 'name', header: 'Vendor', sortable: true, sortValue: (r) => r.party.name, accessor: (r) => r.party.name },
    { key: 'contact', header: 'Contact', accessor: (r) => r.party.contactPerson || '-' },
    { key: 'phone', header: 'Phone', accessor: (r) => r.party.phone || '-' },
    { key: 'terms', header: 'Terms', align: 'right', accessor: (r) => `${r.party.paymentTermsDays} days` },
    { key: 'balance', header: 'We owe', sortable: true, sortValue: (r) => r.balance, className: 'text-right', headerClassName: 'text-right', accessor: (r) => <Kwd value={r.balance} muted /> },
    { key: 'status', header: 'Status', accessor: (r) => <DocStatus status={r.party.status} /> },
    ...(canManage ? [{ key: 'edit', header: '', accessor: (r: PartyWithBalance<Vendor>) => (
      <Button size="xs" variant="ghost" onClick={(e) => { e.stopPropagation(); onEdit(r.party); }}>Edit</Button>
    ) }] : []),
  ];
  return (
    <div className="space-y-3">
      <div className="w-64"><Input placeholder="Search code or name" value={search} maxLength={50} onChange={(e) => setSearch(e.target.value)} aria-label="Search vendors" /></div>
      <DataTable data={data} columns={columns} keyExtractor={(r) => r.party.id} loading={isLoading} error={error ? (error as Error).message : null} onRetry={refetch}
        onRowClick={(r) => navigate(`${ACC}/purchases/vendors/${r.party.id}`)} emptyState={{ title: 'No vendors yet' }} />
    </div>
  );
}
