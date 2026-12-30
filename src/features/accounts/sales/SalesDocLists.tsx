import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Select } from '@/components/ui/Select';
import { Input } from '@/components/ui/Input';
import { DataTable, type Column } from '@/components/tables/DataTable';
import { formatDate } from '@/utils/date';
import type { Quotation } from '@/types/accounts';
import type { InvoiceView } from '@/services/accounts';
import { useInvoices, useQuotations } from '../hooks/useAccounts';
import { useLookups } from '../hooks/useAccountsAccess';
import { DocStatus, Kwd } from '../components/Money';
import { ACC } from '../components/shared';

interface ListProps {
  /** Only this customer's documents; the customer column is then left out. */
  customerId?: string;
}

/** Whether any of the fields contains the typed text. An empty search matches everything. */
function matches(search: string, fields: (string | undefined)[]): boolean {
  const q = search.trim().toLowerCase();
  return !q || fields.some((f) => f?.toLowerCase().includes(q));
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

/** Invoices, searchable by customer as well as number: people remember the client, not the number. */
export function InvoiceList({ customerId }: ListProps) {
  const navigate = useNavigate();
  const { customers, customerName, jobCode } = useLookups();
  const [status, setStatus] = useState('');
  const [search, setSearch] = useState('');
  const { data = [], isLoading, error, refetch } = useInvoices({ customerId, status: status || undefined });
  const customerCode = (id: string) => customers.find((c) => c.party.id === id)?.party.code;
  const rows = data.filter((r) => matches(search, [r.number, r.proformaNumber, r.reference, customerName(r.customerId), customerCode(r.customerId)]));
  const columns: Column<InvoiceView>[] = [
    { key: 'number', header: 'Invoice', sortable: true, sortValue: (r) => r.number || r.proformaNumber || 'zz', accessor: (r) => <span className="font-medium text-surface-900">{r.number || r.proformaNumber || 'Draft'}</span> },
    { key: 'date', header: 'Date', sortable: true, sortValue: (r) => r.date, accessor: (r) => formatDate(r.date) },
    ...(customerId ? [] : [{ key: 'customer', header: 'Customer', sortable: true, sortValue: (r: InvoiceView) => customerName(r.customerId), accessor: (r: InvoiceView) => customerName(r.customerId) }]),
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
        <div className="w-72"><Input placeholder={customerId ? 'Search number or reference' : 'Search customer, number or reference'} value={search} maxLength={50} onChange={(e) => setSearch(e.target.value)} aria-label="Search invoices" /></div>
      </div>
      <DataTable data={rows} columns={columns} keyExtractor={(r) => r.id} loading={isLoading} error={error ? (error as Error).message : null} onRetry={refetch}
        onRowClick={(r) => navigate(`${ACC}/sales/invoices/${r.id}`)} emptyState={data.length ? { title: 'No matching invoices' } : { title: 'No invoices yet', description: 'Create an invoice, or convert an accepted quotation.' }} />
    </div>
  );
}

export function QuotationList({ customerId }: ListProps) {
  const navigate = useNavigate();
  const { customers, customerName, jobCode } = useLookups();
  const { data = [], isLoading, error, refetch } = useQuotations({ customerId });
  const [search, setSearch] = useState('');
  const customerCode = (id: string) => customers.find((c) => c.party.id === id)?.party.code;
  const rows = data.filter((r) => matches(search, [r.number, r.reference, customerName(r.customerId), customerCode(r.customerId)]));
  const columns: Column<Quotation>[] = [
    { key: 'number', header: 'Quotation', sortable: true, sortValue: (r) => r.number, accessor: (r) => <span className="font-medium text-surface-900">{r.number}</span> },
    { key: 'date', header: 'Date', sortable: true, sortValue: (r) => r.date, accessor: (r) => formatDate(r.date) },
    ...(customerId ? [] : [{ key: 'customer', header: 'Customer', sortable: true, sortValue: (r: Quotation) => customerName(r.customerId), accessor: (r: Quotation) => customerName(r.customerId) }]),
    { key: 'job', header: 'Job', accessor: (r) => jobCode(r.jobId) || '-' },
    { key: 'valid', header: 'Valid until', sortable: true, sortValue: (r) => r.validUntil, accessor: (r) => formatDate(r.validUntil) },
    { key: 'total', header: 'Total', sortable: true, sortValue: (r) => r.total, className: 'text-right', headerClassName: 'text-right', accessor: (r) => <Kwd value={r.total} /> },
    { key: 'status', header: 'Status', accessor: (r) => <DocStatus status={r.status} /> },
  ];
  return (
    <div className="space-y-3">
      <div className="w-72"><Input placeholder={customerId ? 'Search number or reference' : 'Search customer, number or reference'} value={search} maxLength={50} onChange={(e) => setSearch(e.target.value)} aria-label="Search quotations" /></div>
      <DataTable data={rows} columns={columns} keyExtractor={(r) => r.id} loading={isLoading} error={error ? (error as Error).message : null} onRetry={refetch}
        onRowClick={(r) => navigate(`${ACC}/sales/quotations/${r.id}`)} emptyState={{ title: data.length ? 'No matching quotations' : 'No quotations yet' }} />
    </div>
  );
}
