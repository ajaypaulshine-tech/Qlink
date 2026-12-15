import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { ArrowLeft, Printer } from 'lucide-react';
import { PageHeader } from '@/components/common/PageHeader';
import { Card, CardBody } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { TableRowsSkeleton } from '@/components/ui/Skeleton';
import { PageLoader } from '@/components/feedback/PageLoader';
import { ErrorState } from '@/components/feedback/ErrorState';
import { useToast } from '@/components/feedback/ToastContext';
import { formatDate, formatDateTime, todayISO } from '@/utils/date';
import type { Qty } from '@/lib/money';
import { useCreateDeliveryNote, useDeliveryNote, useInvoices, useRemainingToDeliver } from '../hooks/useAccounts';
import { useLookups } from '../hooks/useAccountsAccess';
import { ArabicText, DecimalInput, QtyText } from '../components/Money';
import { ACC, Field } from '../components/shared';

/** Delivery note from a posted invoice: item codes, bilingual names and quantities only (BR-SAL-06). */
export function DeliveryNoteFormPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const toast = useToast();
  const { customerName } = useLookups();
  const create = useCreateDeliveryNote();
  const { data: invoices = [] } = useInvoices({ status: 'POSTED' });
  const [invoiceId, setInvoiceId] = useState(params.get('invoice') ?? '');
  const [date, setDate] = useState(todayISO());
  const [address, setAddress] = useState('');
  const [notes, setNotes] = useState('');
  const [qty, setQty] = useState<Record<string, Qty>>({});
  const { data: remaining = [], isLoading } = useRemainingToDeliver(invoiceId);

  // Default each line to everything still left to deliver.
  useEffect(() => {
    setQty(Object.fromEntries(remaining.map((r) => [r.itemId, Math.max(0, r.invoiced - r.delivered)])));
  }, [remaining]);

  async function submit() {
    try {
      const dn = await create.mutateAsync({
        invoiceId, date,
        deliveryAddress: address.trim() || undefined,
        notes: notes.trim() || undefined,
        lines: Object.entries(qty).map(([itemId, q]) => ({ itemId, qty: q })),
      });
      toast.success(`Delivery note ${dn.number} created`);
      navigate(`${ACC}/sales/delivery-notes/${dn.id}`, { replace: true });
    } catch (err) {
      toast.error('Could not create delivery note', err instanceof Error ? err.message : '');
    }
  }

  const invoice = invoices.find((i) => i.id === invoiceId);
  const nothingLeft = remaining.length > 0 && remaining.every((r) => r.invoiced <= r.delivered);

  return (
    <div className="page-container">
      <div><Button variant="ghost" size="sm" leftIcon={<ArrowLeft className="h-4 w-4" />} onClick={() => navigate(-1)}>Back</Button></div>
      <PageHeader title="New delivery note" breadcrumbs={[{ label: 'Accounts' }, { label: 'Sales' }, { label: 'Delivery notes' }]} />
      <Card>
        <CardBody className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <Select label="Invoice" required value={invoiceId} onChange={(e) => setInvoiceId(e.target.value)}
            options={[{ label: 'Select posted invoice…', value: '' }, ...invoices.map((i) => ({ label: `${i.number} · ${customerName(i.customerId)}`, value: i.id }))]} />
          <Input label="Date" type="date" value={date} max={todayISO()} onChange={(e) => e.target.value && setDate(e.target.value)} />
          <Input label="Delivery address / site" value={address} maxLength={120} onChange={(e) => setAddress(e.target.value)} />
        </CardBody>
      </Card>
      {invoiceId && (
        <Card>
          <div className="overflow-x-auto">
            <table className="w-full text-sm min-w-[640px]">
              <thead className="bg-surface-50 text-left text-xs font-semibold uppercase tracking-wider text-surface-500">
                <tr><th className="px-4 py-2.5">Code</th><th className="px-4 py-2.5">Item (English)</th><th className="px-4 py-2.5 text-right">Item (Arabic)</th><th className="px-4 py-2.5 text-right">Invoiced</th><th className="px-4 py-2.5 text-right">Delivered</th><th className="px-4 py-2.5 w-36 text-right">Deliver now</th></tr>
              </thead>
              <tbody className="divide-y divide-surface-100">
                {isLoading && <TableRowsSkeleton columns={6} />}
                {!isLoading && remaining.length === 0 && <tr><td colSpan={6} className="px-4 py-6 text-center text-surface-400">This invoice has no stock items to deliver.</td></tr>}
                {remaining.map((r) => (
                  <tr key={r.itemId}>
                    <td className="px-4 py-2 font-mono text-xs">{r.itemCode}</td>
                    <td className="px-4 py-2">{r.nameEn}</td>
                    <td className="px-4 py-2 text-right"><ArabicText>{r.nameAr}</ArabicText></td>
                    <td className="px-4 py-2 text-right"><QtyText value={r.invoiced} uom={r.uom} /></td>
                    <td className="px-4 py-2 text-right"><QtyText value={r.delivered} /></td>
                    <td className="px-4 py-2 text-right"><DecimalInput kind="qty" value={qty[r.itemId] ?? 0} onValueChange={(v) => setQty((q) => ({ ...q, [r.itemId]: v }))} aria-label={`Deliver ${r.itemCode}`} className="text-sm" /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
      <div>
        <label htmlFor="dn-notes" className="form-label">Notes</label>
        <textarea id="dn-notes" rows={2} maxLength={300} className="form-input" value={notes} onChange={(e) => setNotes(e.target.value)} />
      </div>
      {nothingLeft && <p className="text-sm text-warning-700">Everything on {invoice?.number} has already been delivered.</p>}
      <div className="flex justify-end gap-2">
        <Button variant="outline" onClick={() => navigate(-1)}>Cancel</Button>
        <Button onClick={submit} loading={create.isPending} disabled={!invoiceId || nothingLeft}>Create delivery note</Button>
      </div>
    </div>
  );
}

export function DeliveryNoteViewPage() {
  const { id = '' } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { customerName } = useLookups();
  const { data: dn, isLoading, error, refetch } = useDeliveryNote(id);
  const { data: invoices = [] } = useInvoices();
  if (isLoading) return <PageLoader />;
  if (error || !dn) return <div className="page-container"><ErrorState title="Delivery note not found" message={(error as Error | null)?.message} onRetry={refetch} /></div>;
  const invoice = invoices.find((i) => i.id === dn.invoiceId);
  return (
    <div className="page-container">
      <div className="flex items-center gap-2">
        <Button variant="ghost" size="sm" leftIcon={<ArrowLeft className="h-4 w-4" />} onClick={() => navigate(`${ACC}/sales/delivery-notes`)}>Back</Button>
        <Button className="ml-auto" variant="outline" size="sm" leftIcon={<Printer className="h-4 w-4" />} onClick={() => window.open(`/print/accounts/delivery-note/${dn.id}`, '_blank')}>Print</Button>
      </div>
      <Card>
        <CardBody className="space-y-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-surface-400">Delivery note</p>
            <h1 className="text-2xl font-bold text-surface-900">{dn.number}</h1>
          </div>
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            <Field label="Customer">{customerName(dn.customerId)}</Field>
            <Field label="Date">{formatDate(dn.date)}</Field>
            <Field label="Invoice"><Link className="text-brand-600 hover:underline" to={`${ACC}/sales/invoices/${dn.invoiceId}`}>{invoice?.number ?? 'Open'}</Link></Field>
            <Field label="Deliver to">{dn.deliveryAddress}</Field>
          </div>
        </CardBody>
      </Card>
      <Card>
        <table className="w-full text-sm">
          <thead className="bg-surface-50 text-left text-xs font-semibold uppercase tracking-wider text-surface-500">
            <tr><th className="px-4 py-2.5">Code</th><th className="px-4 py-2.5">Item (English)</th><th className="px-4 py-2.5 text-right">Item (Arabic)</th><th className="px-4 py-2.5 text-right">Qty</th></tr>
          </thead>
          <tbody className="divide-y divide-surface-100">
            {dn.lines.map((l) => (
              <tr key={l.id}>
                <td className="px-4 py-2.5 font-mono text-xs">{l.itemCode}</td><td className="px-4 py-2.5">{l.nameEn}</td>
                <td className="px-4 py-2.5 text-right"><ArabicText>{l.nameAr}</ArabicText></td><td className="px-4 py-2.5 text-right"><QtyText value={l.qty} uom={l.uom} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      {dn.notes && <p className="text-sm text-surface-600">{dn.notes}</p>}
      <p className="text-xs text-surface-400">Created by {dn.createdBy} on {formatDateTime(dn.createdAt)}</p>
    </div>
  );
}
