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
import type { CreditNote, DeliveryNote, Job, PartyWithBalance, Customer, Quotation, Receipt } from '@/types/accounts';
import type { InvoiceView } from '@/services/accounts';
import {
  useCreditNotes,
  useCustomers,
  useDeliveryNotes,
  useInvoices,
  useQuotations,
  useReceipts,
} from '../hooks/useAccounts';
import { useAccountsAccess, useLookups } from '../hooks/useAccountsAccess';
import { DocStatus, Kwd } from '../components/Money';
import { ACC } from '../components/shared';
import { CustomerFormDialog } from './CustomerFormDialog';
import { JobFormDialog } from './JobFormDialog';

const TABS = [
  { id: 'invoices', label: 'Invoices' },
  { id: 'quotations', label: 'Quotations' },
  { id: 'delivery-notes', label: 'Delivery Notes' },
  { id: 'credit-notes', label: 'Credit Notes' },
  { id: 'receipts', label: 'Receipts' },
  { id: 'customers', label: 'Customers' },
  { id: 'jobs', label: 'Jobs' },
];

const NEW_LABEL: Record<string, string> = {
  invoices: 'New invoice',
  quotations: 'New quotation',
  'credit-notes': 'New credit note',
  receipts: 'Record receipt',
  customers: 'New customer',
  jobs: 'New job',
};

export function SalesPage() {
  const { tab = 'invoices' } = useParams<{ tab?: string }>();
  const navigate = useNavigate();
  const { canManage } = useAccountsAccess();
  const [customerDialog, setCustomerDialog] = useState<{ open: boolean; customer?: Customer }>({ open: false });
  const [jobDialog, setJobDialog] = useState<{ open: boolean; job?: Job }>({ open: false });

  function onNew() {
    if (tab === 'customers') return setCustomerDialog({ open: true });
    if (tab === 'jobs') return setJobDialog({ open: true });
    navigate(`${ACC}/sales/${tab}/new`);
  }

  return (
    <div className="page-container">
      <PageHeader
        title="Sales"
        subtitle="Quotations, invoices, deliveries, returns and customer receipts in KWD"
        breadcrumbs={[{ label: 'Accounts' }, { label: 'Sales' }]}
        action={canManage && NEW_LABEL[tab] && <Button leftIcon={<Plus className="h-4 w-4" />} onClick={onNew}>{NEW_LABEL[tab]}</Button>}
      />
      <Tabs tabs={TABS} activeTab={tab} onChange={(t) => navigate(`${ACC}/sales/${t}`, { replace: true })} />

      {tab === 'invoices' && <InvoiceList />}
      {tab === 'quotations' && <QuotationList />}
      {tab === 'delivery-notes' && <DeliveryNoteList />}
      {tab === 'credit-notes' && <CreditNoteList />}
      {tab === 'receipts' && <ReceiptList />}
      {tab === 'customers' && <CustomerList onEdit={(customer) => setCustomerDialog({ open: true, customer })} />}
      {tab === 'jobs' && <JobList onEdit={(job) => setJobDialog({ open: true, job })} />}

      <CustomerFormDialog open={customerDialog.open} customer={customerDialog.customer} onClose={() => setCustomerDialog({ open: false })} />
      <JobFormDialog open={jobDialog.open} job={jobDialog.job} onClose={() => setJobDialog({ open: false })} />
    </div>
  );
}

const STATUS_FILTER = [
  { label: 'All statuses', value: '' },
  { label: 'Draft', value: 'DRAFT' },
  { label: 'Proforma', value: 'PROFORMA' },
  { label: 'Unpaid', value: 'UNPAID' },
  { label: 'Partially paid', value: 'PARTIAL' },
  { label: 'Overdue', value: 'OVERDUE' },
  { label: 'Paid', value: 'PAID' },
  { label: 'Cancelled', value: 'CANCELLED' },
];

function InvoiceList() {
  const navigate = useNavigate();
  const { customerName, jobCode } = useLookups();
  const [status, setStatus] = useState('');
  const [search, setSearch] = useState('');
  const { data = [], isLoading, error, refetch } = useInvoices({ status: status || undefined, search: search || undefined });
  const columns: Column<InvoiceView>[] = [
    { key: 'number', header: 'Invoice', sortable: true, sortValue: (r) => r.number || r.proformaNumber || 'zz', accessor: (r) => <span className="font-medium text-surface-900">{r.number || r.proformaNumber || 'Draft'}</span> },
    { key: 'date', header: 'Date', sortable: true, sortValue: (r) => r.date, accessor: (r) => formatDate(r.date) },
    { key: 'customer', header: 'Customer', sortable: true, sortValue: (r) => customerName(r.customerId), accessor: (r) => customerName(r.customerId) },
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
        <div className="w-64"><Input placeholder="Search number or reference" value={search} maxLength={50} onChange={(e) => setSearch(e.target.value)} aria-label="Search invoices" /></div>
      </div>
      <DataTable data={data} columns={columns} keyExtractor={(r) => r.id} loading={isLoading} error={error ? (error as Error).message : null} onRetry={refetch}
        onRowClick={(r) => navigate(`${ACC}/sales/invoices/${r.id}`)} emptyState={{ title: 'No invoices yet', description: 'Create an invoice, or convert an accepted quotation.' }} />
    </div>
  );
}

function QuotationList() {
  const navigate = useNavigate();
  const { customerName, jobCode } = useLookups();
  const { data = [], isLoading, error, refetch } = useQuotations();
  const columns: Column<Quotation>[] = [
    { key: 'number', header: 'Quotation', sortable: true, sortValue: (r) => r.number, accessor: (r) => <span className="font-medium text-surface-900">{r.number}</span> },
    { key: 'date', header: 'Date', sortable: true, sortValue: (r) => r.date, accessor: (r) => formatDate(r.date) },
    { key: 'customer', header: 'Customer', sortable: true, sortValue: (r) => customerName(r.customerId), accessor: (r) => customerName(r.customerId) },
    { key: 'job', header: 'Job', accessor: (r) => jobCode(r.jobId) || '-' },
    { key: 'valid', header: 'Valid until', sortable: true, sortValue: (r) => r.validUntil, accessor: (r) => formatDate(r.validUntil) },
    { key: 'total', header: 'Total', sortable: true, sortValue: (r) => r.total, className: 'text-right', headerClassName: 'text-right', accessor: (r) => <Kwd value={r.total} /> },
    { key: 'status', header: 'Status', accessor: (r) => <DocStatus status={r.status} /> },
  ];
  return <DataTable data={data} columns={columns} keyExtractor={(r) => r.id} loading={isLoading} error={error ? (error as Error).message : null} onRetry={refetch}
    onRowClick={(r) => navigate(`${ACC}/sales/quotations/${r.id}`)} emptyState={{ title: 'No quotations yet' }} />;
}

function DeliveryNoteList() {
  const navigate = useNavigate();
  const { customerName } = useLookups();
  const { data = [], isLoading, error, refetch } = useDeliveryNotes();
  const { data: invoices = [] } = useInvoices();
  const invNo = (id: string) => invoices.find((i) => i.id === id)?.number ?? '';
  const columns: Column<DeliveryNote>[] = [
    { key: 'number', header: 'Delivery note', sortable: true, sortValue: (r) => r.number, accessor: (r) => <span className="font-medium text-surface-900">{r.number}</span> },
    { key: 'date', header: 'Date', sortable: true, sortValue: (r) => r.date, accessor: (r) => formatDate(r.date) },
    { key: 'customer', header: 'Customer', accessor: (r) => customerName(r.customerId) },
    { key: 'invoice', header: 'Invoice', accessor: (r) => invNo(r.invoiceId) },
    { key: 'items', header: 'Lines', className: 'text-right', headerClassName: 'text-right', accessor: (r) => r.lines.length },
  ];
  return <DataTable data={data} columns={columns} keyExtractor={(r) => r.id} loading={isLoading} error={error ? (error as Error).message : null} onRetry={refetch}
    onRowClick={(r) => navigate(`${ACC}/sales/delivery-notes/${r.id}`)}
    emptyState={{ title: 'No delivery notes yet', description: 'Open a posted invoice and choose "Create delivery note".' }} />;
}

function CreditNoteList() {
  const navigate = useNavigate();
  const { customerName } = useLookups();
  const { data = [], isLoading, error, refetch } = useCreditNotes();
  const { data: invoices = [] } = useInvoices();
  const invNo = (id?: string) => invoices.find((i) => i.id === id)?.number ?? '-';
  const columns: Column<CreditNote>[] = [
    { key: 'number', header: 'Credit note', sortable: true, sortValue: (r) => r.number, accessor: (r) => <span className="font-medium text-surface-900">{r.number}</span> },
    { key: 'date', header: 'Date', sortable: true, sortValue: (r) => r.date, accessor: (r) => formatDate(r.date) },
    { key: 'customer', header: 'Customer', accessor: (r) => customerName(r.customerId) },
    { key: 'invoice', header: 'Against invoice', accessor: (r) => invNo(r.invoiceId) },
    { key: 'total', header: 'Total', sortable: true, sortValue: (r) => r.total, className: 'text-right', headerClassName: 'text-right', accessor: (r) => <Kwd value={r.total} /> },
    { key: 'status', header: 'Status', accessor: (r) => <DocStatus status={r.status} /> },
  ];
  return <DataTable data={data} columns={columns} keyExtractor={(r) => r.id} loading={isLoading} error={error ? (error as Error).message : null} onRetry={refetch}
    onRowClick={(r) => navigate(`${ACC}/sales/credit-notes/${r.id}`)} emptyState={{ title: 'No credit notes yet' }} />;
}

function ReceiptList() {
  const navigate = useNavigate();
  const { customerName } = useLookups();
  const { data = [], isLoading, error, refetch } = useReceipts();
  const columns: Column<Receipt>[] = [
    { key: 'number', header: 'Receipt', sortable: true, sortValue: (r) => r.number, accessor: (r) => <span className="font-medium text-surface-900">{r.number}</span> },
    { key: 'date', header: 'Date', sortable: true, sortValue: (r) => r.date, accessor: (r) => formatDate(r.date) },
    { key: 'customer', header: 'Customer', accessor: (r) => customerName(r.customerId) },
    { key: 'method', header: 'Method', accessor: (r) => (r.method === 'CASH' ? 'Cash' : 'Bank') },
    { key: 'amount', header: 'Amount', sortable: true, sortValue: (r) => r.amount, className: 'text-right', headerClassName: 'text-right', accessor: (r) => <Kwd value={r.amount} /> },
    { key: 'unallocated', header: 'On account', className: 'text-right', headerClassName: 'text-right', accessor: (r) => <Kwd value={r.amount - r.allocations.reduce((s, a) => s + a.amount, 0)} muted /> },
    { key: 'status', header: 'Status', accessor: (r) => <DocStatus status={r.status} /> },
  ];
  return <DataTable data={data} columns={columns} keyExtractor={(r) => r.id} loading={isLoading} error={error ? (error as Error).message : null} onRetry={refetch}
    onRowClick={(r) => navigate(`${ACC}/sales/receipts/${r.id}`)} emptyState={{ title: 'No receipts yet' }} />;
}

function CustomerList({ onEdit }: { onEdit: (c: Customer) => void }) {
  const navigate = useNavigate();
  const { canManage } = useAccountsAccess();
  const [search, setSearch] = useState('');
  const { data = [], isLoading, error, refetch } = useCustomers({ search: search || undefined });
  const columns: Column<PartyWithBalance<Customer>>[] = [
    { key: 'code', header: 'Code', sortable: true, sortValue: (r) => r.party.code, accessor: (r) => <span className="font-medium text-surface-900">{r.party.code}</span> },
    { key: 'name', header: 'Customer', sortable: true, sortValue: (r) => r.party.name, accessor: (r) => r.party.name },
    { key: 'phone', header: 'Phone', accessor: (r) => r.party.phone || '-' },
    { key: 'terms', header: 'Terms', align: 'right', accessor: (r) => `${r.party.paymentTermsDays} days` },
    { key: 'balance', header: 'Balance', sortable: true, sortValue: (r) => r.balance, className: 'text-right', headerClassName: 'text-right', accessor: (r) => <Kwd value={r.balance} muted /> },
    { key: 'status', header: 'Status', accessor: (r) => <DocStatus status={r.party.status} /> },
    ...(canManage ? [{ key: 'edit', header: '', accessor: (r: PartyWithBalance<Customer>) => (
      <Button size="xs" variant="ghost" onClick={(e) => { e.stopPropagation(); onEdit(r.party); }}>Edit</Button>
    ) }] : []),
  ];
  return (
    <div className="space-y-3">
      <div className="w-64"><Input placeholder="Search code or name" value={search} maxLength={50} onChange={(e) => setSearch(e.target.value)} aria-label="Search customers" /></div>
      <DataTable data={data} columns={columns} keyExtractor={(r) => r.party.id} loading={isLoading} error={error ? (error as Error).message : null} onRetry={refetch}
        onRowClick={(r) => navigate(`${ACC}/sales/customers/${r.party.id}`)} emptyState={{ title: 'No customers yet' }} />
    </div>
  );
}

function JobList({ onEdit }: { onEdit: (j: Job) => void }) {
  const { customerName, jobs } = useLookups();
  const { canManage } = useAccountsAccess();
  const columns: Column<Job>[] = [
    { key: 'code', header: 'Job', sortable: true, sortValue: (r) => r.code, accessor: (r) => <span className="font-medium text-surface-900">{r.code}</span> },
    { key: 'name', header: 'Name', sortable: true, sortValue: (r) => r.name, accessor: (r) => r.name },
    { key: 'customer', header: 'Customer', accessor: (r) => customerName(r.customerId) || '-' },
    { key: 'status', header: 'Status', accessor: (r) => <DocStatus status={r.status} /> },
  ];
  return <DataTable data={jobs} columns={columns} keyExtractor={(r) => r.id} onRowClick={canManage ? onEdit : undefined}
    emptyState={{ title: 'No jobs yet', description: 'Jobs tag quotations, invoices and bills for job costing.' }} />;
}
