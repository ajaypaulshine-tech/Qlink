import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, FileText, Pencil, Receipt as ReceiptIcon, Truck, Undo2 } from 'lucide-react';
import { Card, CardBody, CardHeader } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { PageLoader } from '@/components/feedback/PageLoader';
import { ConfirmDialog } from '@/components/ui/Dialog';
import { ErrorState } from '@/components/feedback/ErrorState';
import { useToast } from '@/components/feedback/ToastContext';
import { formatDate, formatDateTime } from '@/utils/date';
import { marginPercent, sumFils, valueOf } from '@/lib/money';
import type { DocLine } from '@/types/accounts';
import {
  useCancelCreditNote,
  useCancelInvoice,
  useConvertQuotation,
  useCreditNote,
  useCreditNotes,
  useDeleteDraftInvoice,
  useDeliveryNotes,
  useInvoice,
  usePostInvoice,
  useQuotation,
  useReceipts,
  useSetQuotationStatus,
} from '../hooks/useAccounts';
import { useAccountsAccess, useLookups } from '../hooks/useAccountsAccess';
import { AttachmentsCard } from '../components/Attachments';
import { Amount, ArabicText, DocStatus, Kwd, QtyText } from '../components/Money';
import { isForeign } from '../components/fx';
import { ACC, CancelDialog, Field } from '../components/shared';
import type { SalesDocKind } from './SalesDocFormPage';
import { PrintLink } from '../print/PrintLink';

/** Read view of a quotation, invoice or credit note, with its actions and linked documents. */
export function SalesDocViewPage({ kind }: { kind: SalesDocKind }) {
  const { id = '' } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const toast = useToast();
  const { canManage, canSeeMargin } = useAccountsAccess();
  const { customerName, jobCode } = useLookups();

  const quotation = useQuotation(kind === 'quotation' ? id : '');
  const invoice = useInvoice(kind === 'invoice' ? id : '');
  const credit = useCreditNote(kind === 'credit-note' ? id : '');
  const query = kind === 'quotation' ? quotation : kind === 'invoice' ? invoice : credit;
  const doc = query.data;

  const { data: receipts = [] } = useReceipts(kind === 'invoice' && doc ? { customerId: doc.customerId } : undefined);
  // All of the customer's credit notes: the ones raised on this invoice, and others whose credit settled it.
  const { data: customerCredits = [] } = useCreditNotes(kind === 'invoice' && doc ? { customerId: doc.customerId } : undefined);
  const { data: deliveryNotes = [] } = useDeliveryNotes(kind === 'invoice' ? { invoiceId: id } : undefined);

  const postInvoice = usePostInvoice();
  const deleteDraft = useDeleteDraftInvoice();
  const cancelInvoice = useCancelInvoice();
  const cancelCredit = useCancelCreditNote();
  const convert = useConvertQuotation();
  const setQStatus = useSetQuotationStatus();
  const [cancelOpen, setCancelOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);

  async function run<T>(fn: () => Promise<T>, success: string, after?: (r: T) => void) {
    try {
      const r = await fn();
      toast.success(success);
      after?.(r);
    } catch (err) {
      toast.error('Action failed', err instanceof Error ? err.message : '');
    }
  }

  if (query.isLoading) return <PageLoader />;
  if (query.error || !doc) return <div className="page-container"><ErrorState title="Document not found" message={(query.error as Error | null)?.message} onRetry={query.refetch} /></div>;

  const title = kind === 'quotation' ? 'Quotation' : kind === 'invoice' ? (invoice.data?.proforma ? 'Proforma invoice' : 'Sales invoice') : 'Credit note';
  const inv = kind === 'invoice' ? invoice.data : undefined;
  const q = kind === 'quotation' ? quotation.data : undefined;
  // The commercial header (attention to RFQ) a quotation or invoice carries.
  const header = q ?? inv;
  const cn = kind === 'credit-note' ? credit.data : undefined;
  const status = inv?.paymentStatus ?? q?.status ?? cn?.status ?? '';
  const lineCost = (l: DocLine) => valueOf(l.qty, l.unitCost ?? l.estUnitCost ?? 0);
  const cost = sumFils(doc.lines.map(lineCost));
  const margin = doc.total - cost;
  // Imported lines carry no cost (the goods left stock in the old system), so a margin there would be meaningless.
  const lineMargin = canSeeMargin && !inv?.opening;
  const invoiceReceipts = inv ? receipts.filter((r) => r.status === 'POSTED' && r.allocations.some((a) => a.documentId === inv.id)) : [];
  const creditNotes = inv ? customerCredits.filter((c) => c.invoiceId === inv.id) : [];
  // Credit from another credit note that settled this invoice (applied on posting or later): no money moved.
  const creditsApplied = inv
    ? customerCredits.filter((c) => c.status === 'POSTED' && c.invoiceId !== inv.id && c.applications?.some((a) => a.documentId === inv.id))
    : [];
  const printPath = `/print/accounts/${kind}/${doc.id}`;
  // A foreign document shows its own currency; the KWD it was booked at is shown beside it.
  const foreign = isForeign(doc);
  const cur = doc.currencyCode ?? 'KWD';
  const discountShown = foreign ? doc.fxDiscount ?? 0 : 'discount' in doc ? doc.discount : 0;
  const totalShown = foreign ? doc.fxTotal ?? 0 : doc.total;

  return (
    <div className="page-container">
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="ghost" size="sm" leftIcon={<ArrowLeft className="h-4 w-4" />} onClick={() => navigate(`${ACC}/sales/${kind === 'quotation' ? 'quotations' : kind === 'invoice' ? 'invoices' : 'credit-notes'}`)}>Back</Button>
        <div className="ml-auto flex flex-wrap gap-2">
          {(doc.number || inv?.proforma) && (
            <PrintLink path={printPath} />
          )}
          {canManage && q && q.status !== 'CONVERTED' && (
            <>
              <Button variant="outline" size="sm" leftIcon={<Pencil className="h-4 w-4" />} onClick={() => navigate(`${ACC}/sales/quotations/${q.id}/edit`)}>Edit</Button>
              {q.status === 'DRAFT' && <Button variant="outline" size="sm" onClick={() => run(() => setQStatus.mutateAsync({ id: q.id, status: 'SENT' }), 'Marked as sent')}>Mark sent</Button>}
              {q.status !== 'REJECTED' && <Button variant="outline" size="sm" onClick={() => run(() => setQStatus.mutateAsync({ id: q.id, status: 'REJECTED' }), 'Marked as rejected')}>Reject</Button>}
              {q.status !== 'REJECTED' && (
                <>
                  <Button variant="outline" size="sm" leftIcon={<FileText className="h-4 w-4" />} loading={convert.isPending && convert.variables?.proforma}
                    onClick={() => run(() => convert.mutateAsync({ id: q.id, proforma: true }), 'Proforma invoice created', (newInv) => navigate(`${ACC}/sales/invoices/${newInv.id}`))}>
                    Convert to proforma
                  </Button>
                  <Button size="sm" leftIcon={<FileText className="h-4 w-4" />} loading={convert.isPending && !convert.variables?.proforma}
                    onClick={() => run(() => convert.mutateAsync({ id: q.id }), 'Draft invoice created', (newInv) => navigate(`${ACC}/sales/invoices/${newInv.id}`))}>
                    Convert to invoice
                  </Button>
                </>
              )}
            </>
          )}
          {canManage && inv?.status === 'DRAFT' && (
            <>
              <Button variant="outline" size="sm" onClick={() => setDeleteOpen(true)}>{inv.proforma ? 'Delete' : 'Delete draft'}</Button>
              <Button variant="outline" size="sm" leftIcon={<Pencil className="h-4 w-4" />} onClick={() => navigate(`${ACC}/sales/invoices/${inv.id}/edit`)}>Edit</Button>
              {inv.proforma ? (
                <Button size="sm" leftIcon={<FileText className="h-4 w-4" />} loading={postInvoice.isPending}
                  onClick={() => run(() => postInvoice.mutateAsync(inv.id), 'Converted to invoice')}>
                  Convert to invoice
                </Button>
              ) : (
                <Button size="sm" loading={postInvoice.isPending} onClick={() => run(() => postInvoice.mutateAsync(inv.id), 'Invoice posted')}>Post invoice</Button>
              )}
            </>
          )}
          {canManage && inv?.status === 'POSTED' && (
            <>
              {!inv.opening && (
                <>
                  <Button variant="outline" size="sm" leftIcon={<Truck className="h-4 w-4" />} onClick={() => navigate(`${ACC}/sales/delivery-notes/new?invoice=${inv.id}`)}>Delivery note</Button>
                  <Button variant="outline" size="sm" leftIcon={<Undo2 className="h-4 w-4" />} onClick={() => navigate(`${ACC}/sales/credit-notes/new?invoice=${inv.id}`)}>Credit note</Button>
                </>
              )}
              {inv.balance > 0 && (
                <Button size="sm" leftIcon={<ReceiptIcon className="h-4 w-4" />} onClick={() => navigate(`${ACC}/sales/receipts/new?customer=${inv.customerId}&invoice=${inv.id}`)}>Record receipt</Button>
              )}
              <Button variant="danger" size="sm" onClick={() => setCancelOpen(true)}>Cancel</Button>
            </>
          )}
          {canManage && cn?.status === 'POSTED' && <Button variant="danger" size="sm" onClick={() => setCancelOpen(true)}>Cancel</Button>}
        </div>
      </div>

      <Card>
        <CardBody className="space-y-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-surface-400">{title}</p>
              <h1 className="text-2xl font-bold text-surface-900">{doc.number || inv?.proformaNumber || 'Draft'}</h1>
            </div>
            <DocStatus status={status} />
          </div>
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            <Field label="Customer"><Link className="text-brand-600 hover:underline" to={`${ACC}/sales/customers/${doc.customerId}`}>{customerName(doc.customerId)}</Link></Field>
            <Field label="Date">{formatDate(doc.date)}</Field>
            {q && <Field label="Valid until">{formatDate(q.validUntil)}</Field>}
            {inv && <Field label="Due date">{formatDate(inv.dueDate)}</Field>}
            {cn && <Field label="Against invoice">{cn.invoiceId ? <Link className="text-brand-600 hover:underline" to={`${ACC}/sales/invoices/${cn.invoiceId}`}>Open invoice</Link> : 'None'}</Field>}
            <Field label="Job / project">{jobCode(doc.jobId)}</Field>
            <Field label={q ? 'RFQ ref' : 'Reference'}>{doc.reference}</Field>
            {foreign && <Field label="Currency">{`${cur} at ${doc.exchangeRate} KWD`}</Field>}
            {inv?.rfqReference && <Field label="RFQ reference">{inv.rfqReference}</Field>}
            {header?.rfqDate && <Field label="RFQ date">{formatDate(header.rfqDate)}</Field>}
            {header?.attention && <Field label="Attn">{header.attention}</Field>}
            {header?.contact && <Field label="Tel / Email">{header.contact}</Field>}
            {header?.quoteBy && <Field label="Quote by">{header.quoteBy}</Field>}
            {header?.docTitle && <Field label="Document title">{header.docTitle}</Field>}
            {q?.deliveryLeadTime && <Field label="Delivery lead time">{q.deliveryLeadTime}</Field>}
            {q?.paymentTerms && <Field label="Payment terms">{q.paymentTerms}</Field>}
            {cn && <Field label="Stock">{cn.restock ? 'Returned to stock' : 'No stock movement'}</Field>}
            {q?.invoiceId && <Field label="Invoice"><Link className="text-brand-600 hover:underline" to={`${ACC}/sales/invoices/${q.invoiceId}`}>Open invoice</Link></Field>}
            {inv?.opening && <Field label="Source">Imported from the old system</Field>}
            {inv && !inv.proforma && inv.proformaNumber && <Field label="From proforma">{inv.proformaNumber}</Field>}
            {inv?.quotationId && <Field label="From quotation"><Link className="text-brand-600 hover:underline" to={`${ACC}/sales/quotations/${inv.quotationId}`}>Open quotation</Link></Field>}
          </div>
          {'cancelReason' in doc && doc.cancelReason && (
            <p className="rounded-lg bg-danger-50 px-3 py-2 text-sm text-danger-700">Cancelled {doc.cancelledAt ? formatDateTime(doc.cancelledAt) : ''}: {doc.cancelReason}</p>
          )}
        </CardBody>
      </Card>

      <Card>
        <div className="overflow-x-auto scrollbar-thin">
          <table className="w-full text-sm min-w-[760px]">
            <thead>
              <tr>
                <th className="table-th">Code</th>
                <th className="table-th">Item (English)</th>
                <th className="table-th text-right">Item (Arabic)</th>
                <th className="table-th text-right">Qty</th>
                <th className="table-th text-right">Rate</th>
                <th className="table-th text-right">Amount</th>
                {lineMargin && <th className="table-th text-right">Margin</th>}
              </tr>
            </thead>
            <tbody>
              {doc.lines.length === 0 && inv?.opening && (
                <tr>
                  <td colSpan={lineMargin ? 7 : 6} className="table-td text-center text-surface-500">
                    Imported from the old system without item lines.
                  </td>
                </tr>
              )}
              {doc.lines.map((l) => {
                const m = l.amount - lineCost(l);
                return (
                  <tr key={l.id}>
                    <td className="table-td font-mono text-xs text-surface-500">{l.itemCode}</td>
                    <td className="table-td text-surface-900">{l.nameEn}</td>
                    <td className="table-td text-right"><ArabicText>{l.nameAr}</ArabicText></td>
                    <td className="table-td text-right"><QtyText value={l.qty} uom={l.uom} /></td>
                    <td className="table-td text-right"><Amount value={foreign ? l.fxRate ?? l.rate : l.rate} currency={cur} /></td>
                    <td className="table-td text-right font-medium"><Amount value={foreign ? l.fxAmount ?? l.amount : l.amount} currency={cur} /></td>
                    {lineMargin && <td className="table-td text-right"><Kwd value={m} /> <span className="text-2xs text-surface-400">{marginPercent(m, l.amount)}</span></td>}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <CardBody className="flex flex-col items-end gap-1 border-t border-surface-100 text-sm">
          {discountShown > 0 && (
            <>
              <div className="flex w-full max-w-xs justify-between text-surface-500"><span>Total amount</span><Amount value={totalShown + discountShown} currency={cur} /></div>
              <div className="flex w-full max-w-xs justify-between text-surface-500"><span>Discount / round-off</span><span>-<Amount value={discountShown} currency={cur} /></span></div>
            </>
          )}
          <div className="flex w-full max-w-xs justify-between font-semibold text-surface-900"><span>{discountShown > 0 ? 'Net amount' : 'Total'}</span><Amount value={totalShown} currency={cur} code /></div>
          {foreign && <div className="flex w-full max-w-xs justify-between text-xs text-surface-500"><span>Booked in KWD at {doc.exchangeRate}</span><Kwd value={doc.total} code /></div>}
          {inv?.status === 'POSTED' && (
            <>
              <div className="flex w-full max-w-xs justify-between text-surface-500"><span>Paid / credited</span><Amount value={foreign ? inv.fxPaid ?? 0 : inv.paid} currency={cur} /></div>
              <div className="flex w-full max-w-xs justify-between font-semibold text-surface-900"><span>Balance due</span><Amount value={foreign ? (inv.fxTotal ?? 0) - (inv.fxPaid ?? 0) : inv.balance} currency={cur} code /></div>
              {foreign && <div className="flex w-full max-w-xs justify-between text-xs text-surface-500"><span>Balance in KWD (books)</span><Kwd value={inv.balance} code /></div>}
            </>
          )}
          {canSeeMargin && kind !== 'credit-note' && !inv?.opening && (
            <div className="mt-2 flex w-full max-w-xs justify-between rounded-lg bg-success-50 px-3 py-2 text-success-700">
              <span>{q || inv?.status === 'DRAFT' ? 'Estimated margin' : 'Margin'} (internal)</span>
              <span><Kwd value={margin} /> · {marginPercent(margin, doc.total)}</span>
            </div>
          )}
        </CardBody>
      </Card>

      {doc.notes && <Card><CardBody><p className="text-xs font-semibold uppercase tracking-wider text-surface-400">Notes</p><p className="mt-1 whitespace-pre-line text-sm text-surface-700">{doc.notes}</p></CardBody></Card>}

      {inv?.status === 'POSTED' && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <Linked title="Receipts and credits" empty="No receipts yet" rows={[
            ...invoiceReceipts.map((r) => ({ id: r.id, to: `${ACC}/sales/receipts/${r.id}`, label: r.number, sub: formatDate(r.date), amount: r.allocations.find((a) => a.documentId === inv.id)?.amount ?? 0 })),
            ...creditsApplied.map((c) => ({ id: c.id, to: `${ACC}/sales/credit-notes/${c.id}`, label: c.number, sub: 'Credit applied · no money received', amount: c.applications?.find((a) => a.documentId === inv.id)?.amount ?? 0 })),
          ]} />
          <Linked title="Credit notes" empty="No credit notes" rows={creditNotes.map((c) => ({ id: c.id, to: `${ACC}/sales/credit-notes/${c.id}`, label: c.number, sub: c.status === 'CANCELLED' ? 'Cancelled' : formatDate(c.date), amount: c.total }))} />
          <Linked title="Delivery notes" empty="Nothing delivered yet" rows={deliveryNotes.map((d) => ({ id: d.id, to: `${ACC}/sales/delivery-notes/${d.id}`, label: d.number, sub: `${formatDate(d.date)} · ${d.lines.length} line(s)` }))} />
        </div>
      )}

      {kind === 'invoice' && <AttachmentsCard kind="invoices" docId={doc.id} canManage={canManage} />}

      <p className="text-xs text-surface-400">Created by {doc.createdBy} on {formatDateTime(doc.createdAt)}</p>

      <CancelDialog
        open={cancelOpen}
        onClose={() => setCancelOpen(false)}
        title={`Cancel ${doc.number}?`}
        description={kind === 'invoice' ? 'The postings are reversed and any stock goes back into inventory. The number is kept, marked cancelled.' : 'The postings and any restocking are reversed.'}
        loading={cancelInvoice.isPending || cancelCredit.isPending}
        onConfirm={(reason) =>
          run(
            (): Promise<unknown> => (kind === 'invoice' ? cancelInvoice.mutateAsync({ id: doc.id, reason }) : cancelCredit.mutateAsync({ id: doc.id, reason })),
            `${doc.number} cancelled`,
            () => setCancelOpen(false)
          )
        }
      />
      <ConfirmDialog
        open={deleteOpen}
        onClose={() => setDeleteOpen(false)}
        title={inv?.proforma ? `Delete ${inv.proformaNumber}?` : 'Delete this draft?'}
        description={inv?.proforma ? 'Nothing was posted for this proforma, so nothing else changes. Its number is not reused.' : 'The draft has no number and no postings, so nothing else changes.'}
        confirmLabel="Delete draft"
        loading={deleteDraft.isPending}
        onConfirm={() => run(() => deleteDraft.mutateAsync(doc.id), 'Draft deleted', () => navigate(`${ACC}/sales/invoices`))}
      />
    </div>
  );
}

function Linked({ title, rows, empty }: { title: string; empty: string; rows: Array<{ id: string; to: string; label: string; sub: string; amount?: number }> }) {
  return (
    <Card>
      <CardHeader title={title} />
      <CardBody className="divide-y divide-surface-100 py-0">
        {rows.length === 0 && <p className="py-4 text-sm text-surface-400">{empty}</p>}
        {rows.map((r) => (
          <Link key={r.id} to={r.to} className="flex items-center justify-between py-2.5 text-sm hover:text-brand-600">
            <span><span className="font-medium">{r.label}</span> <span className="text-xs text-surface-400">{r.sub}</span></span>
            {r.amount !== undefined && <Kwd value={r.amount} />}
          </Link>
        ))}
      </CardBody>
    </Card>
  );
}
