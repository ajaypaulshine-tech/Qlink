import { useEffect, useMemo, useState } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';
import { PageHeader } from '@/components/common/PageHeader';
import { Card, CardBody } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { Skeleton } from '@/components/ui/Skeleton';
import { ErrorState } from '@/components/feedback/ErrorState';
import { useToast } from '@/components/feedback/ToastContext';
import { todayISO, addDaysToDate } from '@/utils/date';
import { formatKwd } from '@/lib/money';
import type { Item, SalesDocInput } from '@/types/accounts';
import {
  useCreateCreditNote,
  useCustomers,
  useInvoice,
  useInvoices,
  useItems,
  useJobs,
  useQuotation,
  useSaveInvoice,
  useSaveQuotation,
} from '../hooks/useAccounts';
import { useAccountsAccess } from '../hooks/useAccountsAccess';
import { LineItemsEditor } from '../components/LineItemsEditor';
import { blankLine, fromDocLines, lineErrors, type EditableLine } from '../components/lines';
import { ACC } from '../components/shared';

export type SalesDocKind = 'quotation' | 'invoice' | 'credit-note';

const META: Record<SalesDocKind, { title: string; list: string; dueLabel?: string }> = {
  quotation: { title: 'Quotation', list: 'quotations', dueLabel: 'Valid until' },
  invoice: { title: 'Sales invoice', list: 'invoices', dueLabel: 'Due date' },
  'credit-note': { title: 'Credit note', list: 'credit-notes' },
};

/** Create or edit a quotation, a draft invoice, or a credit note. */
export function SalesDocFormPage({ kind }: { kind: SalesDocKind }) {
  const { id = '' } = useParams<{ id?: string }>();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const toast = useToast();
  const { canSeeMargin } = useAccountsAccess();
  const meta = META[kind];

  const { data: customers = [] } = useCustomers({ status: 'ACTIVE' });
  const { data: items = [] } = useItems();
  const { data: jobs = [] } = useJobs();
  const quotation = useQuotation(kind === 'quotation' ? id : '');
  const invoice = useInvoice(kind === 'invoice' ? id : params.get('invoice') ?? '');
  const saveQuotation = useSaveQuotation();
  const saveInvoice = useSaveInvoice();
  const createCredit = useCreateCreditNote();

  const [customerId, setCustomerId] = useState(params.get('customer') ?? '');
  const [date, setDate] = useState(todayISO());
  const [dueDate, setDueDate] = useState(addDaysToDate(todayISO(), 30));
  const [dueTouched, setDueTouched] = useState(false);
  const [jobId, setJobId] = useState('');
  const [reference, setReference] = useState('');
  const [notes, setNotes] = useState('');
  const [invoiceId, setInvoiceId] = useState(params.get('invoice') ?? '');
  const [restock, setRestock] = useState(true);
  const [lines, setLines] = useState<EditableLine[]>([blankLine()]);
  const [submitted, setSubmitted] = useState(false);
  const [busy, setBusy] = useState(false);
  const [loaded, setLoaded] = useState(!id && !params.get('invoice'));

  // Load the record being edited (or the invoice a credit note is raised against) once.
  useEffect(() => {
    if (loaded) return;
    const src = kind === 'quotation' ? quotation.data : invoice.data;
    if (!src) return;
    setCustomerId(src.customerId);
    setJobId(src.jobId ?? '');
    setReference(kind === 'credit-note' ? '' : src.reference ?? '');
    setNotes(kind === 'credit-note' ? '' : src.notes ?? '');
    if (kind === 'credit-note') {
      setLines(fromDocLines(src.lines));
    } else {
      setDate(src.date);
      setDueDate('validUntil' in src ? src.validUntil : src.dueDate);
      setDueTouched(true);
      setLines(fromDocLines(src.lines));
    }
    setLoaded(true);
  }, [loaded, kind, quotation.data, invoice.data]);

  const customer = customers.find((c) => c.party.id === customerId)?.party;

  // Due date follows the customer's payment terms until the user picks one.
  useEffect(() => {
    if (dueTouched) return;
    const days = kind === 'quotation' ? 30 : customer?.paymentTermsDays ?? 30;
    setDueDate(addDaysToDate(date, days));
  }, [customer, date, dueTouched, kind]);

  const { data: customerInvoices = [] } = useInvoices(kind === 'credit-note' && customerId ? { customerId } : undefined);
  const postedInvoices = customerInvoices.filter((i) => i.status === 'POSTED');
  const linkedInvoice = postedInvoices.find((i) => i.id === invoiceId);
  const jobOptions = jobs.filter((j) => j.status === 'OPEN' && (!customerId || !j.customerId || j.customerId === customerId));

  // Margin on a credit note uses the cost the goods left at; elsewhere the current cost.
  const costOf = useMemo(() => {
    if (kind !== 'credit-note' || !linkedInvoice) return undefined;
    return (l: EditableLine, item: Item | undefined) =>
      linkedInvoice.lines.find((x) => x.itemId === l.itemId)?.unitCost ?? (item?.avgCost || item?.purchasePrice || 0);
  }, [kind, linkedInvoice]);

  const errors = submitted ? lineErrors(lines) : {};
  const headerError = submitted && !customerId ? 'Choose a customer' : '';

  function pickInvoice(next: string) {
    setInvoiceId(next);
    const inv = postedInvoices.find((i) => i.id === next);
    if (inv) {
      setLines(fromDocLines(inv.lines));
      setJobId(inv.jobId ?? '');
    }
  }

  async function submit(post: boolean) {
    setSubmitted(true);
    if (!customerId || Object.keys(lineErrors(lines)).length) return;
    const input: SalesDocInput = {
      customerId,
      date,
      dueDate,
      jobId: jobId || undefined,
      reference: reference.trim() || undefined,
      notes: notes.trim() || undefined,
      lines: lines.map((l) => ({ itemId: l.itemId, qty: l.qty, rate: l.rate })),
    };
    setBusy(true);
    try {
      if (kind === 'quotation') {
        const q = await saveQuotation.mutateAsync({ id: id || undefined, input });
        toast.success(id ? 'Quotation updated' : `Quotation ${q.number} saved`);
        navigate(`${ACC}/sales/quotations/${q.id}`, { replace: true });
      } else if (kind === 'invoice') {
        const inv = await saveInvoice.mutateAsync({ id: id || undefined, input, post });
        toast.success(post ? `Invoice ${inv.number} posted` : 'Draft saved');
        navigate(`${ACC}/sales/invoices/${inv.id}`, { replace: true });
      } else {
        const cn = await createCredit.mutateAsync({ ...input, invoiceId: invoiceId || undefined, restock });
        toast.success(`Credit note ${cn.number} posted`);
        navigate(`${ACC}/sales/credit-notes/${cn.id}`, { replace: true });
      }
    } catch (err) {
      toast.error('Could not save', err instanceof Error ? err.message : '');
    } finally {
      setBusy(false);
    }
  }

  const loadError = (kind === 'quotation' ? quotation.error : invoice.error) as Error | null;
  if (loadError && id) return <div className="page-container"><ErrorState title={`${meta.title} not found`} message={loadError.message} /></div>;
  if (!loaded) return <div className="page-container space-y-4"><Skeleton className="h-10 w-64" /><Skeleton className="h-80" /></div>;
  if (kind === 'invoice' && id && invoice.data && invoice.data.status !== 'DRAFT') {
    return <div className="page-container"><ErrorState title="This invoice is posted" message="Posted invoices cannot be edited. Cancel it and create a new one." /></div>;
  }

  const title = id ? `Edit ${meta.title.toLowerCase()}` : `New ${meta.title.toLowerCase()}`;
  return (
    <div className="page-container">
      <div className="mb-2">
        <Button variant="ghost" size="sm" leftIcon={<ArrowLeft className="h-4 w-4" />} onClick={() => navigate(-1)}>Back</Button>
      </div>
      <PageHeader title={title} breadcrumbs={[{ label: 'Accounts' }, { label: 'Sales' }, { label: meta.title }]} />

      <Card>
        <CardBody className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <Select label="Customer" required value={customerId} error={headerError}
            onChange={(e) => { setCustomerId(e.target.value); setInvoiceId(''); }}
            options={[{ label: 'Select customer…', value: '' }, ...customers.map((c) => ({ label: `${c.party.code} · ${c.party.name}`, value: c.party.id }))]} />
          <Input label="Date" type="date" required value={date} max={kind === 'quotation' ? undefined : todayISO()} onChange={(e) => e.target.value && setDate(e.target.value)} />
          {meta.dueLabel && (
            <Input label={meta.dueLabel} type="date" required value={dueDate} min={date} onChange={(e) => { if (e.target.value) { setDueDate(e.target.value); setDueTouched(true); } }} />
          )}
          {kind === 'credit-note' && (
            <Select label="Against invoice" value={invoiceId} onChange={(e) => pickInvoice(e.target.value)} disabled={!customerId}
              hint="Optional. Linking reduces that invoice's balance and limits returns to what was sold."
              options={[{ label: 'No invoice (billing adjustment)', value: '' }, ...postedInvoices.map((i) => ({ label: `${i.number} · balance ${formatKwd(i.balance)}`, value: i.id }))]} />
          )}
          <Select label="Job / project" value={jobId} onChange={(e) => setJobId(e.target.value)}
            options={[{ label: 'No job', value: '' }, ...jobOptions.map((j) => ({ label: `${j.code} · ${j.name}`, value: j.id }))]} />
          <Input label="Reference" value={reference} maxLength={60} onChange={(e) => setReference(e.target.value)} placeholder="PO number, site, etc." />
          {kind === 'credit-note' && (
            <label className="flex items-center gap-2 self-end pb-2 text-sm text-surface-700">
              <input type="checkbox" className="h-4 w-4 rounded border-surface-300" checked={restock} onChange={(e) => setRestock(e.target.checked)} />
              Goods returned to stock
            </label>
          )}
        </CardBody>
      </Card>

      <LineItemsEditor
        lines={lines}
        onChange={setLines}
        items={items}
        priceField="sellingPrice"
        showMargin={canSeeMargin}
        costOf={costOf}
        errors={errors}
        allowedItemIds={linkedInvoice ? linkedInvoice.lines.map((l) => l.itemId) : undefined}
      />

      <div>
        <label htmlFor="doc-notes" className="form-label">Notes / terms</label>
        <textarea id="doc-notes" rows={3} maxLength={500} className="form-input" value={notes} onChange={(e) => setNotes(e.target.value)}
          placeholder={kind === 'credit-note' ? 'Reason for the return or adjustment' : 'Printed on the document'} />
      </div>

      <div className="flex flex-wrap justify-end gap-2">
        <Button variant="outline" onClick={() => navigate(-1)} disabled={busy}>Cancel</Button>
        {kind === 'invoice' && <Button variant="secondary" onClick={() => submit(false)} loading={busy}>Save draft</Button>}
        <Button onClick={() => submit(true)} loading={busy}>
          {kind === 'quotation' ? 'Save quotation' : kind === 'invoice' ? 'Save & post' : 'Post credit note'}
        </Button>
      </div>
    </div>
  );
}
