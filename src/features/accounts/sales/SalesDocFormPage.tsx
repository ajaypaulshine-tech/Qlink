import { useEffect, useMemo, useState } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';
import { PageHeader } from '@/components/common/PageHeader';
import { Card, CardBody } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { PageLoader } from '@/components/feedback/PageLoader';
import { ErrorState } from '@/components/feedback/ErrorState';
import { useToast } from '@/components/feedback/ToastContext';
import { todayISO, addDaysToDate } from '@/utils/date';
import { formatKwd, formatMoney, lineAmount, parseKwd, sumFils, toKwdString } from '@/lib/money';
import { useAuthStore } from '@/store/authStore';
import { fxService } from '@/services/api/accounts';
import type { Item, QuotationInput, QuotationTerms } from '@/types/accounts';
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
  useAttachPicked,
} from '../hooks/useAccounts';
import { useAccountsAccess } from '../hooks/useAccountsAccess';
import { AttachmentPicker } from '../components/Attachments';
import { CurrencyFields, type CurrencyValue } from '../components/CurrencyFields';
import { LineItemsEditor } from '../components/LineItemsEditor';
import { blankLine, fromDocLines, lineErrors, type EditableLine } from '../components/lines';
import { ACC } from '../components/shared';
import { DEFAULT_GENERAL_NOTE } from './quotationText';

export type SalesDocKind = 'quotation' | 'invoice' | 'credit-note';

const META: Record<SalesDocKind, { title: string; list: string; dueLabel?: string }> = {
  quotation: { title: 'Quotation', list: 'quotations', dueLabel: 'Valid until' },
  invoice: { title: 'Sales invoice', list: 'invoices', dueLabel: 'Due date' },
  'credit-note': { title: 'Credit note', list: 'credit-notes' },
};

const INVOICE_TYPES = [
  { proforma: false, label: 'Invoice', hint: 'Posts to the accounts: the customer owes the amount and stock goes out.' },
  { proforma: true, label: 'Proforma invoice', hint: 'A PI- numbered bill for advance payment or approval. Nothing is posted until you convert it.' },
];

/** Create or edit a quotation, a draft invoice, a proforma invoice, or a credit note. */
export function SalesDocFormPage({ kind }: { kind: SalesDocKind }) {
  const { id = '' } = useParams<{ id?: string }>();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const toast = useToast();
  const attach = useAttachPicked();
  const [files, setFiles] = useState<File[]>([]);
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
  const [discount, setDiscount] = useState('');
  // Document currency; a credit note takes its invoice's.
  const [fx, setFx] = useState<CurrencyValue>({ currencyCode: 'KWD', exchangeRate: 1 });
  const foreign = fx.currencyCode !== 'KWD';
  // Invoices only: a proforma takes a PI- number and posts nothing until it is converted.
  const [proforma, setProforma] = useState(params.get('proforma') === '1');
  const { user } = useAuthStore();
  const [terms, setTerms] = useState<QuotationTerms>({
    quoteBy: user ? `${user.firstName} ${user.lastName}`.trim() : '',
    generalNote: DEFAULT_GENERAL_NOTE,
  });
  // Invoices only: the customer's RFQ number (a quotation keeps it in `reference`).
  const [rfqReference, setRfqReference] = useState('');
  const setTerm = (key: keyof QuotationTerms) => (e: { target: { value: string } }) => setTerms((t) => ({ ...t, [key]: e.target.value }));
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
    const srcForeign = !!src.currencyCode && src.currencyCode !== 'KWD';
    setFx({ currencyCode: src.currencyCode ?? 'KWD', exchangeRate: src.exchangeRate ?? 1 });
    if (kind === 'credit-note') {
      setLines(fromDocLines(src.lines, srcForeign));
    } else {
      setDate(src.date);
      setDueDate('validUntil' in src ? src.validUntil : src.dueDate);
      setDueTouched(true);
      setLines(fromDocLines(src.lines, srcForeign));
      const shownDiscount = srcForeign ? src.fxDiscount ?? 0 : src.discount;
      setDiscount(shownDiscount ? toKwdString(shownDiscount) : '');
      if ('proforma' in src) setProforma(!!src.proforma);
      if ('validUntil' in src) {
        const { attention, contact, docTitle, rfqDate, quoteBy, deliveryLeadTime, paymentTerms, generalNote } = src;
        setTerms({ attention, contact, docTitle, rfqDate, quoteBy, deliveryLeadTime, paymentTerms, generalNote });
      } else {
        const { attention, contact, docTitle, rfqDate, quoteBy } = src;
        setTerms({ attention, contact, docTitle, rfqDate, quoteBy });
        setRfqReference(src.rfqReference ?? '');
      }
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

  // A credit note with no invoice is in the customer's currency, at the rate on its date (shown for the KWD total).
  useEffect(() => {
    if (kind !== 'credit-note' || invoiceId || !loaded) return;
    const code = customer?.currencyCode ?? 'KWD';
    if (code === 'KWD') { setFx({ currencyCode: 'KWD', exchangeRate: 1 }); return; }
    let alive = true;
    fxService.rateOn(code, date).then((rate) => alive && setFx({ currencyCode: code, exchangeRate: rate })).catch(() => alive && setFx({ currencyCode: code, exchangeRate: 1 }));
    return () => { alive = false; };
  }, [kind, invoiceId, loaded, customer?.currencyCode, date]);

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

  const hasDiscount = kind !== 'credit-note';
  const linesTotal = sumFils(lines.map((l) => lineAmount(l.qty, l.rate)));
  const discountFils = hasDiscount ? parseKwd(discount) : 0;
  const discountError = discountFils < 0 ? 'Cannot be negative' : discountFils > linesTotal ? 'More than the lines total' : '';

  const errors = submitted ? lineErrors(lines) : {};
  const headerError = submitted && !customerId ? 'Choose a customer' : '';

  function pickInvoice(next: string) {
    setInvoiceId(next);
    const inv = postedInvoices.find((i) => i.id === next);
    if (inv) {
      const invForeign = !!inv.currencyCode && inv.currencyCode !== 'KWD';
      setFx({ currencyCode: inv.currencyCode ?? 'KWD', exchangeRate: inv.exchangeRate ?? 1 });
      setLines(fromDocLines(inv.lines, invForeign));
      setJobId(inv.jobId ?? '');
    } else {
      setFx({ currencyCode: customer?.currencyCode ?? 'KWD', exchangeRate: 1 });
    }
  }

  async function submit(post: boolean) {
    setSubmitted(true);
    if (!customerId || discountError || Object.keys(lineErrors(lines)).length) return;
    const clean = (v?: string) => v?.trim() || undefined;
    const input: QuotationInput = {
      customerId,
      date,
      dueDate,
      jobId: jobId || undefined,
      reference: reference.trim() || undefined,
      notes: notes.trim() || undefined,
      lines: lines.map((l) => ({ itemId: l.itemId, qty: l.qty, rate: l.rate })),
      ...(hasDiscount ? { discount: discountFils } : {}),
      ...(kind !== 'credit-note' ? { currencyCode: fx.currencyCode, exchangeRate: fx.exchangeRate } : {}),
      ...(kind === 'invoice' && !id ? { proforma } : {}),
      ...(kind === 'quotation'
        ? {
            attention: clean(terms.attention), contact: clean(terms.contact), docTitle: clean(terms.docTitle),
            rfqDate: terms.rfqDate || undefined, quoteBy: clean(terms.quoteBy),
            deliveryLeadTime: clean(terms.deliveryLeadTime), paymentTerms: clean(terms.paymentTerms),
            generalNote: clean(terms.generalNote),
          }
        : kind === 'invoice'
          ? {
              attention: clean(terms.attention), contact: clean(terms.contact), docTitle: clean(terms.docTitle),
              rfqReference: clean(rfqReference), rfqDate: terms.rfqDate || undefined, quoteBy: clean(terms.quoteBy),
            }
          : {}),
    };
    setBusy(true);
    try {
      if (kind === 'quotation') {
        const q = await saveQuotation.mutateAsync({ id: id || undefined, input });
        toast.success(id ? 'Quotation updated' : `Quotation ${q.number} saved`);
        navigate(`${ACC}/sales/quotations/${q.id}`, { replace: true });
      } else if (kind === 'invoice') {
        const inv = await saveInvoice.mutateAsync({ id: id || undefined, input, post });
        warnFailed(toast, await attach('invoices', inv.id, files));
        toast.success(
          post
            ? inv.proformaNumber ? `${inv.proformaNumber} converted to invoice ${inv.number}` : `Invoice ${inv.number} posted`
            : inv.proforma ? `Proforma invoice ${inv.proformaNumber} saved` : 'Draft saved'
        );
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
  if (!loaded) return <PageLoader />;
  if (kind === 'invoice' && id && invoice.data && invoice.data.status !== 'DRAFT') {
    return <div className="page-container"><ErrorState title="This invoice is posted" message="Posted invoices cannot be edited. Cancel it and create a new one." /></div>;
  }

  const docTitle = kind === 'invoice' && proforma ? 'Proforma invoice' : meta.title;
  const title = id ? `Edit ${docTitle.toLowerCase()}` : `New ${docTitle.toLowerCase()}`;
  return (
    <div className="page-container">
      <div className="mb-2">
        <Button variant="ghost" size="sm" leftIcon={<ArrowLeft className="h-4 w-4" />} onClick={() => navigate(-1)}>Back</Button>
      </div>
      <PageHeader title={title} breadcrumbs={[{ label: 'Accounts' }, { label: 'Sales' }, { label: meta.title }]} />

      {kind === 'invoice' && (
        <fieldset className="grid grid-cols-1 gap-3 md:grid-cols-2" disabled={!!id}>
          <legend className="form-label">Invoice type{id ? ' (fixed once saved)' : ''}</legend>
          {INVOICE_TYPES.map((t) => (
            <label key={t.label}
              className={`flex cursor-pointer gap-3 rounded-xl border p-4 transition-colors ${proforma === t.proforma ? 'border-brand-500 bg-brand-50' : 'border-surface-200 hover:border-surface-300'} ${id ? 'cursor-not-allowed opacity-70' : ''}`}>
              <input type="radio" name="invoice-type" className="mt-0.5 h-4 w-4" checked={proforma === t.proforma} onChange={() => setProforma(t.proforma)} />
              <span>
                <span className="block text-sm font-semibold text-surface-900">{t.label}</span>
                <span className="block text-xs text-surface-500">{t.hint}</span>
              </span>
            </label>
          ))}
        </fieldset>
      )}

      <Card>
        <CardBody className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <Select label="Customer" required value={customerId} error={headerError}
            onChange={(e) => { setCustomerId(e.target.value); setInvoiceId(''); }}
            options={[{ label: 'Select customer…', value: '' }, ...customers.map((c) => ({ label: `${c.party.code} · ${c.party.name}`, value: c.party.id }))]} />
          <Input label="Date" type="date" required value={date} max={kind === 'quotation' ? undefined : todayISO()} onChange={(e) => e.target.value && setDate(e.target.value)} />
          <CurrencyFields value={fx} onChange={setFx} date={date} partyCurrency={kind === 'credit-note' ? undefined : customer?.currencyCode}
            locked={kind === 'credit-note'} />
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
          <Input label={kind === 'quotation' ? 'RFQ ref' : 'Reference'} value={reference} maxLength={60} onChange={(e) => setReference(e.target.value)}
            placeholder={kind === 'quotation' ? "Customer's RFQ number" : 'PO number, site, etc.'} />
          {kind === 'quotation' && (
            <Input label="RFQ date" type="date" value={terms.rfqDate ?? ''} max={date} onChange={setTerm('rfqDate')} />
          )}
          {kind === 'credit-note' && (
            <label className="flex items-center gap-2 self-end pb-2 text-sm text-surface-700">
              <input type="checkbox" className="h-4 w-4 rounded border-surface-300" checked={restock} onChange={(e) => setRestock(e.target.checked)} />
              Goods returned to stock
            </label>
          )}
        </CardBody>
      </Card>

      {kind === 'invoice' && (
        <Card>
          <CardBody className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <p className="text-sm font-semibold text-surface-800 md:col-span-3">Commercial details (printed on the invoice; all optional)</p>
            <Input label="Attn" value={terms.attention ?? ''} maxLength={200} onChange={setTerm('attention')} placeholder="Contact person at the customer" />
            <Input label="Tel / Email" value={terms.contact ?? ''} maxLength={200} onChange={setTerm('contact')} />
            <Input label="Quote by" value={terms.quoteBy ?? ''} maxLength={200} onChange={setTerm('quoteBy')} />
            <div className="md:col-span-3">
              <Input label="Document title" value={terms.docTitle ?? ''} maxLength={300} onChange={setTerm('docTitle')} placeholder="What this invoice is for" />
            </div>
            <Input label="RFQ reference" value={rfqReference} maxLength={200} onChange={(e) => setRfqReference(e.target.value)} placeholder="Customer's RFQ number" />
            <Input label="RFQ date" type="date" value={terms.rfqDate ?? ''} max={date} onChange={setTerm('rfqDate')} />
          </CardBody>
        </Card>
      )}

      {kind === 'quotation' && (
        <Card>
          <CardBody className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <p className="text-sm font-semibold text-surface-800 md:col-span-3">Commercial details (printed on the quotation)</p>
            <Input label="Attn" value={terms.attention ?? ''} maxLength={200} onChange={setTerm('attention')} placeholder="Contact person at the customer" />
            <Input label="Tel / Email" value={terms.contact ?? ''} maxLength={200} onChange={setTerm('contact')} />
            <Input label="Quote by" value={terms.quoteBy ?? ''} maxLength={200} onChange={setTerm('quoteBy')} />
            <div className="md:col-span-3">
              <Input label="Document title" value={terms.docTitle ?? ''} maxLength={300} onChange={setTerm('docTitle')} placeholder="What this offer is for" />
            </div>
            <Input label="Delivery lead time" value={terms.deliveryLeadTime ?? ''} maxLength={200} onChange={setTerm('deliveryLeadTime')} placeholder="e.g. 2 to 3 weeks from PO" />
            <div className="md:col-span-2">
              <Input label="Payment terms" value={terms.paymentTerms ?? ''} maxLength={300} onChange={setTerm('paymentTerms')} placeholder="e.g. 50% advance, balance on delivery" />
            </div>
            <div className="md:col-span-3">
              <label htmlFor="doc-general-note" className="form-label">General note</label>
              <textarea id="doc-general-note" rows={3} maxLength={2000} className="form-input" value={terms.generalNote ?? ''} onChange={setTerm('generalNote')} />
            </div>
          </CardBody>
        </Card>
      )}

      <LineItemsEditor
        lines={lines}
        onChange={setLines}
        items={items}
        priceField="sellingPrice"
        showMargin={canSeeMargin}
        costOf={costOf}
        errors={errors}
        allowedItemIds={linkedInvoice ? linkedInvoice.lines.map((l) => l.itemId) : undefined}
        totalLabel={hasDiscount ? 'Total amount' : undefined}
        currency={fx.currencyCode}
        exchangeRate={fx.exchangeRate}
      />

      {hasDiscount && (
        <div className="ml-auto grid w-full max-w-sm grid-cols-[1fr_auto] items-end gap-x-4 gap-y-2 text-sm">
          <Input label={`Discount / round-off (${fx.currencyCode})`} inputMode="decimal" value={discount} placeholder="0.000" error={discountError}
            onChange={(e) => setDiscount(e.target.value)} />
          <span className="pb-2 tabular-nums text-surface-600">{discountFils > 0 ? `-${formatMoney(discountFils, fx.currencyCode)}` : ''}</span>
          <span className="font-semibold text-surface-800">Net amount</span>
          <span className="font-semibold tabular-nums text-surface-900">{formatMoney(linesTotal - Math.max(discountFils, 0), fx.currencyCode)}</span>
          {foreign && (
            <>
              <span className="text-xs text-surface-500">In KWD at {fx.exchangeRate}</span>
              <span className="text-xs tabular-nums text-surface-500">≈ {formatKwd(Math.round((linesTotal - Math.max(discountFils, 0)) * fx.exchangeRate))}</span>
            </>
          )}
        </div>
      )}

      <div>
        <label htmlFor="doc-notes" className="form-label">{kind === 'quotation' ? 'General notes / validity terms' : 'Notes / terms'}</label>
        <textarea id="doc-notes" rows={3} maxLength={500} className="form-input" value={notes} onChange={(e) => setNotes(e.target.value)}
          placeholder={kind === 'credit-note' ? 'Reason for the return or adjustment' : 'Printed on the document'} />
      </div>
      {kind === 'invoice' && <AttachmentPicker files={files} onChange={setFiles} />}

      <div className="flex flex-wrap justify-end gap-2">
        <Button variant="outline" onClick={() => navigate(-1)} disabled={busy}>Cancel</Button>
        {kind === 'invoice' && proforma ? (
          <>
            {id && <Button variant="secondary" onClick={() => submit(true)} loading={busy}>Save & convert to invoice</Button>}
            <Button onClick={() => submit(false)} loading={busy}>Save proforma</Button>
          </>
        ) : (
          <>
            {kind === 'invoice' && <Button variant="secondary" onClick={() => submit(false)} loading={busy}>Save draft</Button>}
            <Button onClick={() => submit(true)} loading={busy}>
              {kind === 'quotation' ? 'Save quotation' : kind === 'invoice' ? 'Save & post' : 'Post credit note'}
            </Button>
          </>
        )}
      </div>
    </div>
  );
}

function warnFailed(toast: ReturnType<typeof useToast>, failed: string[]) {
  if (failed.length) toast.warning('Saved, but some files were not attached', `${failed.join('; ')}. Add them from the detail page.`);
}
