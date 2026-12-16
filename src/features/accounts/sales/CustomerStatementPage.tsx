import { useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Plus } from 'lucide-react';
import { Card, CardBody, CardHeader } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { TableRowsSkeleton } from '@/components/ui/Skeleton';
import { Pagination } from '@/components/ui/Pagination';
import { usePagedRows } from '@/hooks/usePagedRows';
import { PageLoader } from '@/components/feedback/PageLoader';
import { ErrorState } from '@/components/feedback/ErrorState';
import { formatDate, todayISO } from '@/utils/date';
import { useAccountLedger, useCustomer, useOpenInvoices } from '../hooks/useAccounts';
import { useAccountsAccess } from '../hooks/useAccountsAccess';
import { Kwd } from '../components/Money';
import { ACC, Field } from '../components/shared';
import { sourcePath } from '../components/paths';
import { CreditsCard } from '../components/CreditsCard';

/** Customer master + statement of account (running balance) + open invoices. */
export function CustomerStatementPage() {
  const { id = '' } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { canManage } = useAccountsAccess();
  const [from, setFrom] = useState(`${todayISO().slice(0, 4)}-01-01`);
  const [to, setTo] = useState(todayISO());
  const { data, isLoading, error, refetch } = useCustomer(id);
  const ledger = useAccountLedger({ customerId: id, from, to }, !!id);
  const { data: open = [] } = useOpenInvoices(id);
  const openPaged = usePagedRows(open);
  const statement = usePagedRows(ledger.data?.rows ?? []);
  // Past page 1 the first row carries the balance from the page before, so the running balance still reads.
  const broughtForward = statement.start ? ledger.data?.rows[statement.start - 1]?.balance ?? 0 : ledger.data?.opening ?? 0;

  if (isLoading) return <PageLoader />;
  if (error || !data) return <div className="page-container"><ErrorState title="Customer not found" message={(error as Error | null)?.message} onRetry={refetch} /></div>;
  const c = data.party;

  return (
    <div className="page-container">
      <div className="flex items-center gap-2">
        <Button variant="ghost" size="sm" leftIcon={<ArrowLeft className="h-4 w-4" />} onClick={() => navigate(`${ACC}/sales/customers`)}>Back</Button>
        {canManage && (
          <div className="ml-auto flex gap-2">
            <Button size="sm" variant="outline" leftIcon={<Plus className="h-4 w-4" />} onClick={() => navigate(`${ACC}/sales/invoices/new?customer=${c.id}`)}>Invoice</Button>
            <Button size="sm" leftIcon={<Plus className="h-4 w-4" />} onClick={() => navigate(`${ACC}/sales/receipts/new?customer=${c.id}`)}>Receipt</Button>
          </div>
        )}
      </div>
      <Card>
        <CardBody className="space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-surface-400">Customer {c.code}</p>
              <h1 className="text-2xl font-bold text-surface-900">{c.name}</h1>
            </div>
            <div className="text-right">
              <p className="text-xs text-surface-400">Balance owed</p>
              <p className="text-2xl font-bold"><Kwd value={data.balance} code /></p>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            <Field label="Contact">{c.contactPerson}</Field>
            <Field label="Phone">{c.phone}</Field>
            <Field label="Civil ID / CR">{c.registrationNo}</Field>
            <Field label="Payment terms">{c.paymentTermsDays} days</Field>
          </div>
        </CardBody>
      </Card>

      <Card>
        <CardHeader title="Open invoices" subtitle={`${open.length} unpaid`} />
        <CardBody className="divide-y divide-surface-100 py-0">
          {open.length === 0 && <p className="py-4 text-sm text-surface-400">Nothing outstanding.</p>}
          {openPaged.pageRows.map((o) => (
            <button key={o.id} onClick={() => navigate(`${ACC}/sales/invoices/${o.id}`)} className="flex w-full items-center justify-between py-2.5 text-left text-sm hover:text-brand-600">
              <span><span className="font-medium">{o.number}</span> <span className="text-xs text-surface-400">due {formatDate(o.dueDate)}{o.daysOverdue ? `, ${o.daysOverdue} days overdue` : ''}</span></span>
              <Kwd value={o.balance} />
            </button>
          ))}
        </CardBody>
        <Pagination {...openPaged.pagination} />
      </Card>

      <CreditsCard side="customer" partyId={id} />

      <Card>
        <CardHeader title="Statement of account" action={
          <div className="flex gap-2">
            <Input type="date" value={from} max={to} onChange={(e) => e.target.value && setFrom(e.target.value)} aria-label="From" className="w-40" />
            <Input type="date" value={to} min={from} onChange={(e) => e.target.value && setTo(e.target.value)} aria-label="To" className="w-40" />
          </div>
        } />
        <div className="overflow-x-auto">
          <table className="w-full text-sm min-w-[720px]">
            <thead className="bg-surface-50 text-left text-xs font-semibold uppercase tracking-wider text-surface-500">
              <tr><th className="px-4 py-2.5">Date</th><th className="px-4 py-2.5">Number</th><th className="px-4 py-2.5">Details</th><th className="px-4 py-2.5 text-right">Debit</th><th className="px-4 py-2.5 text-right">Credit</th><th className="px-4 py-2.5 text-right">Balance</th></tr>
            </thead>
            <tbody className="divide-y divide-surface-100">
              <tr className="bg-surface-50/50"><td className="px-4 py-2" colSpan={5}>{statement.start ? 'Brought forward' : `Opening balance on ${formatDate(from)}`}</td><td className="px-4 py-2 text-right font-medium"><Kwd value={broughtForward} /></td></tr>
              {ledger.isLoading && <TableRowsSkeleton columns={6} />}
              {statement.pageRows.map((r, i) => {
                const to2 = sourcePath(r.docType, r.sourceId);
                return (
                  <tr key={`${r.sourceId}-${i}`} className={to2 ? 'cursor-pointer hover:bg-surface-50' : ''} onClick={() => to2 && navigate(to2)}>
                    <td className="px-4 py-2">{formatDate(r.date)}</td>
                    <td className="px-4 py-2 font-medium">{r.number}</td>
                    <td className="px-4 py-2 text-surface-600">{r.narration}</td>
                    <td className="px-4 py-2 text-right"><Kwd value={r.debit} muted /></td>
                    <td className="px-4 py-2 text-right"><Kwd value={r.credit} muted /></td>
                    <td className="px-4 py-2 text-right font-medium"><Kwd value={r.balance} /></td>
                  </tr>
                );
              })}
            </tbody>
            <tfoot><tr className="bg-surface-50 font-semibold"><td className="px-4 py-2.5" colSpan={5}>Closing balance on {formatDate(to)}</td><td className="px-4 py-2.5 text-right"><Kwd value={ledger.data?.closing ?? 0} code /></td></tr></tfoot>
          </table>
        </div>
        {!ledger.isLoading && <Pagination {...statement.pagination} />}
      </Card>
    </div>
  );
}
