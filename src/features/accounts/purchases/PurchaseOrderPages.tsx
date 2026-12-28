import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { ArrowLeft, FileText, Pencil, Send } from 'lucide-react';
import { PageHeader } from '@/components/common/PageHeader';
import { Card, CardBody, CardHeader } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { PageLoader } from '@/components/feedback/PageLoader';
import { ErrorState } from '@/components/feedback/ErrorState';
import { useToast } from '@/components/feedback/ToastContext';
import { addDaysToDate, formatDate, formatDateTime, todayISO } from '@/utils/date';
import {
  useCancelPurchaseOrder,
  useConvertPurchaseOrder,
  useItems,
  useJobs,
  usePurchaseOrder,
  useSavePurchaseOrder,
  useSetPurchaseOrderStatus,
  useVendors,
} from '../hooks/useAccounts';
import { useAccountsAccess, useLookups } from '../hooks/useAccountsAccess';
import { LineItemsEditor } from '../components/LineItemsEditor';
import { blankLine, fromDocLines, lineErrors, type EditableLine } from '../components/lines';
import { Amount, ArabicText, DocStatus, Kwd, QtyText } from '../components/Money';
import { CurrencyFields, type CurrencyValue } from '../components/CurrencyFields';
import { isForeign } from '../components/fx';
import { ACC, CancelDialog, Field } from '../components/shared';
import { PrintLink } from '../print/PrintLink';

/** Days ahead the expected date starts at, until the user picks one. */
const DEFAULT_LEAD_DAYS = 7;

/** Create or edit a purchase order (an order sent to a vendor; nothing is posted). */
export function PurchaseOrderFormPage() {
  const { id = '' } = useParams<{ id?: string }>();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const toast = useToast();

  const { data: vendors = [] } = useVendors({ status: 'ACTIVE' });
  const { data: items = [] } = useItems();
  const { data: jobs = [] } = useJobs();
  const source = usePurchaseOrder(id);
  const save = useSavePurchaseOrder();

  const [vendorId, setVendorId] = useState(params.get('vendor') ?? '');
  const [date, setDate] = useState(todayISO());
  const [expectedDate, setExpectedDate] = useState(addDaysToDate(todayISO(), DEFAULT_LEAD_DAYS));
  const [jobId, setJobId] = useState('');
  const [reference, setReference] = useState('');
  const [deliveryAddress, setDeliveryAddress] = useState('');
  const [notes, setNotes] = useState('');
  const [lines, setLines] = useState<EditableLine[]>([blankLine()]);
  const [fx, setFx] = useState<CurrencyValue>({ currencyCode: 'KWD', exchangeRate: 1 });
  const [submitted, setSubmitted] = useState(false);
  const [loaded, setLoaded] = useState(!id);

  // Load the order being edited, once.
  useEffect(() => {
    if (loaded || !source.data) return;
    const o = source.data;
    setVendorId(o.vendorId);
    setDate(o.date);
    setExpectedDate(o.expectedDate);
    setJobId(o.jobId ?? '');
    setReference(o.reference ?? '');
    setDeliveryAddress(o.deliveryAddress ?? '');
    setNotes(o.notes ?? '');
    setLines(fromDocLines(o.lines, isForeign(o)));
    setFx({ currencyCode: o.currencyCode ?? 'KWD', exchangeRate: o.exchangeRate ?? 1 });
    setLoaded(true);
  }, [loaded, source.data]);

  const jobOptions = jobs.filter((j) => j.status === 'OPEN');
  const lineProblems = submitted ? lineErrors(lines) : {};
  const vendorError = submitted && !vendorId ? 'Choose a vendor' : '';

  async function submit() {
    setSubmitted(true);
    if (!vendorId || lines.length === 0 || Object.keys(lineErrors(lines)).length) return;
    try {
      const order = await save.mutateAsync({
        id: id || undefined,
        input: {
          vendorId, date, expectedDate, currencyCode: fx.currencyCode, exchangeRate: fx.exchangeRate,
          jobId: jobId || undefined,
          reference: reference.trim() || undefined,
          deliveryAddress: deliveryAddress.trim() || undefined,
          notes: notes.trim() || undefined,
          lines: lines.map((l) => ({ itemId: l.itemId, qty: l.qty, rate: l.rate })),
        },
      });
      toast.success(id ? `${order.number} saved` : `Purchase order ${order.number} created`);
      navigate(`${ACC}/purchases/orders/${order.id}`, { replace: true });
    } catch (err) {
      toast.error('Could not save', err instanceof Error ? err.message : '');
    }
  }

  if (source.error && id) return <div className="page-container"><ErrorState title="Purchase order not found" message={(source.error as Error).message} /></div>;
  if (!loaded) return <PageLoader />;
  if (id && source.data && (source.data.status === 'CONVERTED' || source.data.status === 'CANCELLED')) {
    return <div className="page-container"><ErrorState title="This order is closed" message="Converted and cancelled purchase orders cannot be edited." /></div>;
  }

  return (
    <div className="page-container">
      <div><Button variant="ghost" size="sm" leftIcon={<ArrowLeft className="h-4 w-4" />} onClick={() => navigate(-1)}>Back</Button></div>
      <PageHeader title={id ? `Edit ${source.data?.number ?? 'purchase order'}` : 'New purchase order'}
        subtitle="An order you send to the vendor. Nothing is posted until you convert it into a bill."
        breadcrumbs={[{ label: 'Accounts' }, { label: 'Purchases' }, { label: 'Purchase order' }]} />

      <Card>
        <CardBody className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <Select label="Vendor" required value={vendorId} error={vendorError} onChange={(e) => setVendorId(e.target.value)}
            options={[{ label: 'Select vendor…', value: '' }, ...vendors.map((v) => ({ label: `${v.party.code} · ${v.party.name}`, value: v.party.id }))]} />
          <Input label="Order date" type="date" required value={date} onChange={(e) => e.target.value && setDate(e.target.value)} />
          <CurrencyFields value={fx} onChange={setFx} date={date} partyCurrency={vendors.find((v) => v.party.id === vendorId)?.party.currencyCode} />
          <Input label="Expected delivery" type="date" required value={expectedDate} min={date} onChange={(e) => e.target.value && setExpectedDate(e.target.value)} />
          <Select label="Job / project" value={jobId} onChange={(e) => setJobId(e.target.value)}
            options={[{ label: 'No job', value: '' }, ...jobOptions.map((j) => ({ label: `${j.code} · ${j.name}`, value: j.id }))]} />
          <Input label="Reference" value={reference} maxLength={60} onChange={(e) => setReference(e.target.value)} placeholder="Vendor quotation number, etc." />
          <Input label="Deliver to" value={deliveryAddress} maxLength={200} onChange={(e) => setDeliveryAddress(e.target.value)} placeholder="Warehouse or site address" />
        </CardBody>
      </Card>

      <Card>
        <CardHeader title="Items" subtitle="What you are ordering and the agreed price. Prices default to each item's purchase price." />
        <CardBody>
          <LineItemsEditor lines={lines} onChange={setLines} items={items} priceField="purchasePrice" errors={lineProblems} totalLabel="Order total"
            currency={fx.currencyCode} exchangeRate={fx.exchangeRate} />
        </CardBody>
      </Card>

      <div>
        <label htmlFor="po-notes" className="form-label">Terms and instructions</label>
        <textarea id="po-notes" rows={3} maxLength={500} className="form-input" value={notes} onChange={(e) => setNotes(e.target.value)}
          placeholder="Printed on the order, e.g. delivery hours, payment terms, quote our PO number on your invoice" />
      </div>

      <div className="flex flex-wrap justify-end gap-2">
        <Button variant="outline" onClick={() => navigate(-1)} disabled={save.isPending}>Cancel</Button>
        <Button onClick={submit} loading={save.isPending}>{id ? 'Save order' : 'Create order'}</Button>
      </div>
    </div>
  );
}

/** Read view of a purchase order, with print, send, edit, convert-to-bill and cancel. */
export function PurchaseOrderViewPage() {
  const { id = '' } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const toast = useToast();
  const { canManage } = useAccountsAccess();
  const { vendorName, jobCode } = useLookups();
  const { data: order, isLoading, error, refetch } = usePurchaseOrder(id);
  const setStatus = useSetPurchaseOrderStatus();
  const convert = useConvertPurchaseOrder();
  const cancel = useCancelPurchaseOrder();
  const [cancelOpen, setCancelOpen] = useState(false);

  async function run<T>(fn: () => Promise<T>, success: string, after?: (r: T) => void) {
    try {
      const r = await fn();
      toast.success(success);
      after?.(r);
    } catch (err) {
      toast.error('Action failed', err instanceof Error ? err.message : '');
    }
  }

  if (isLoading) return <PageLoader />;
  if (error || !order) return <div className="page-container"><ErrorState title="Purchase order not found" message={(error as Error | null)?.message} onRetry={refetch} /></div>;
  const foreign = isForeign(order);
  const open = order.status === 'DRAFT' || order.status === 'SENT';

  return (
    <div className="page-container">
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="ghost" size="sm" leftIcon={<ArrowLeft className="h-4 w-4" />} onClick={() => navigate(`${ACC}/purchases/orders`)}>Back</Button>
        <div className="ml-auto flex flex-wrap gap-2">
          <PrintLink path={`/print/accounts/purchase-order/${order.id}`} />
          {canManage && open && (
            <>
              <Button variant="outline" size="sm" leftIcon={<Pencil className="h-4 w-4" />} onClick={() => navigate(`${ACC}/purchases/orders/${order.id}/edit`)}>Edit</Button>
              {order.status === 'DRAFT' && (
                <Button variant="outline" size="sm" leftIcon={<Send className="h-4 w-4" />} loading={setStatus.isPending}
                  onClick={() => run(() => setStatus.mutateAsync({ id: order.id, status: 'SENT' }), 'Marked as sent')}>Mark sent</Button>
              )}
              <Button size="sm" leftIcon={<FileText className="h-4 w-4" />} loading={convert.isPending}
                onClick={() => run(() => convert.mutateAsync(order.id), 'Draft bill created', (bill) => navigate(`${ACC}/purchases/bills/${bill.id}/edit`))}>
                Convert to bill
              </Button>
              <Button variant="danger" size="sm" onClick={() => setCancelOpen(true)}>Cancel</Button>
            </>
          )}
        </div>
      </div>

      <Card>
        <CardBody className="space-y-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-surface-400">Purchase order</p>
              <h1 className="text-2xl font-bold text-surface-900">{order.number}</h1>
            </div>
            <DocStatus status={order.status} />
          </div>
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            <Field label="Vendor"><Link className="text-brand-600 hover:underline" to={`${ACC}/purchases/vendors/${order.vendorId}`}>{vendorName(order.vendorId)}</Link></Field>
            <Field label="Order date">{formatDate(order.date)}</Field>
            <Field label="Expected delivery">{formatDate(order.expectedDate)}</Field>
            <Field label="Job / project">{jobCode(order.jobId)}</Field>
            <Field label="Reference">{order.reference}</Field>
            <Field label="Deliver to">{order.deliveryAddress}</Field>
            {foreign && <Field label="Currency">{`${order.currencyCode} at ${order.exchangeRate} KWD`}</Field>}
            {order.billId && <Field label="Bill"><Link className="text-brand-600 hover:underline" to={`${ACC}/purchases/bills/${order.billId}`}>Open bill</Link></Field>}
          </div>
        </CardBody>
      </Card>

      <Card>
        <CardHeader title="Items" />
        <div className="overflow-x-auto scrollbar-thin">
          <table className="w-full text-sm min-w-[720px]">
            <thead>
              <tr>
                <th className="table-th">Code</th>
                <th className="table-th">Item (English)</th>
                <th className="table-th text-right">Item (Arabic)</th>
                <th className="table-th text-right">Qty</th>
                <th className="table-th text-right">Rate</th>
                <th className="table-th text-right">Amount</th>
              </tr>
            </thead>
            <tbody>
              {order.lines.map((l) => (
                <tr key={l.id}>
                  <td className="table-td font-mono text-xs text-surface-500">{l.itemCode}</td>
                  <td className="table-td text-surface-900">{l.nameEn}</td>
                  <td className="table-td text-right"><ArabicText>{l.nameAr}</ArabicText></td>
                  <td className="table-td text-right"><QtyText value={l.qty} uom={l.uom} /></td>
                  <td className="table-td text-right"><Amount value={foreign ? l.fxRate ?? l.rate : l.rate} currency={order.currencyCode} /></td>
                  <td className="table-td text-right font-medium"><Amount value={foreign ? l.fxAmount ?? l.amount : l.amount} currency={order.currencyCode} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <CardBody className="flex justify-end border-t border-surface-100">
          <div className="flex w-full max-w-xs justify-between font-semibold text-surface-900"><span>Order total</span>{foreign ? <Amount value={order.fxTotal ?? 0} currency={order.currencyCode} code /> : <Kwd value={order.total} code />}</div>
          {foreign && <div className="flex w-full max-w-xs justify-between text-xs text-surface-500"><span>In KWD at {order.exchangeRate}</span><Kwd value={order.total} code /></div>}
        </CardBody>
      </Card>

      {order.notes && <Card><CardBody><p className="text-xs font-semibold uppercase tracking-wider text-surface-400">Terms and instructions</p><p className="mt-1 whitespace-pre-line text-sm text-surface-700">{order.notes}</p></CardBody></Card>}

      <p className="text-xs text-surface-400">Created by {order.createdBy} on {formatDateTime(order.createdAt)}</p>

      <CancelDialog
        open={cancelOpen}
        onClose={() => setCancelOpen(false)}
        title={`Cancel ${order.number}?`}
        description="Nothing was posted, so nothing is reversed. The order is kept and marked cancelled."
        loading={cancel.isPending}
        onConfirm={(reason) => run(() => cancel.mutateAsync({ id: order.id, reason }), `${order.number} cancelled`, () => setCancelOpen(false))}
      />
    </div>
  );
}
