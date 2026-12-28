import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Banknote, Pencil, Undo2 } from 'lucide-react';
import { Card, CardBody, CardHeader } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { PageLoader } from '@/components/feedback/PageLoader';
import { ConfirmDialog } from '@/components/ui/Dialog';
import { ErrorState } from '@/components/feedback/ErrorState';
import { useToast } from '@/components/feedback/ToastContext';
import { formatDate, formatDateTime } from '@/utils/date';
import {
  useBill,
  useCancelBill,
  useCancelPurchaseReturn,
  useDeleteDraftBill,
  usePostBill,
  usePurchaseReturn,
  usePurchaseReturns,
  useVendorPayments,
} from '../hooks/useAccounts';
import { useAccountsAccess, useLookups } from '../hooks/useAccountsAccess';
import { AttachmentsCard } from '../components/Attachments';
import { Amount, ArabicText, DocStatus, Kwd, QtyText } from '../components/Money';
import { isForeign } from '../components/fx';
import { ACC, CancelDialog, Field } from '../components/shared';
import type { PurchaseDocKind } from './PurchaseDocFormPage';
import { PrintLink } from '../print/PrintLink';

/** Read view of a purchase bill or return, with its actions and linked documents. */
export function PurchaseDocViewPage({ kind }: { kind: PurchaseDocKind }) {
  const { id = '' } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const toast = useToast();
  const { canManage } = useAccountsAccess();
  const { vendorName, jobCode } = useLookups();

  const billQuery = useBill(kind === 'bill' ? id : '');
  const returnQuery = usePurchaseReturn(kind === 'return' ? id : '');
  const query = kind === 'bill' ? billQuery : returnQuery;
  const doc = query.data;
  const bill = kind === 'bill' ? billQuery.data : undefined;
  const ret = kind === 'return' ? returnQuery.data : undefined;

  const { data: payments = [] } = useVendorPayments(bill ? { vendorId: bill.vendorId } : undefined);
  // All of the vendor's returns: the ones made against this bill, and others whose credit settled it.
  const { data: vendorReturns = [] } = usePurchaseReturns(bill ? { vendorId: bill.vendorId } : undefined);

  const postBill = usePostBill();
  const deleteDraft = useDeleteDraftBill();
  const cancelBill = useCancelBill();
  const cancelReturn = useCancelPurchaseReturn();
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
  // A foreign document shows its own currency; the KWD it was booked at is shown beside it.
  const foreign = isForeign(doc);
  const cur = doc.currencyCode ?? 'KWD';

  const status = bill?.paymentStatus ?? ret?.status ?? '';
  const expenseLines = bill?.expenseLines ?? [];
  const billPayments = bill ? payments.filter((p) => p.status === 'POSTED' && p.allocations.some((a) => a.documentId === bill.id)) : [];
  const returns = bill ? vendorReturns.filter((r) => r.billId === bill.id) : [];
  // Credit from another return that settled this bill (applied on posting or later): no money moved.
  const creditsApplied = bill
    ? vendorReturns.filter((r) => r.status === 'POSTED' && r.billId !== bill.id && r.applications?.some((a) => a.documentId === bill.id))
    : [];

  return (
    <div className="page-container">
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="ghost" size="sm" leftIcon={<ArrowLeft className="h-4 w-4" />} onClick={() => navigate(`${ACC}/purchases/${kind === 'bill' ? 'bills' : 'returns'}`)}>Back</Button>
        <div className="ml-auto flex flex-wrap gap-2">
          <PrintLink path={`/print/accounts/${kind === 'bill' ? 'bill' : 'purchase-return'}/${doc.id}`} />
          {canManage && bill?.status === 'DRAFT' && (
            <>
              <Button variant="outline" size="sm" onClick={() => setDeleteOpen(true)}>Delete draft</Button>
              <Button variant="outline" size="sm" leftIcon={<Pencil className="h-4 w-4" />} onClick={() => navigate(`${ACC}/purchases/bills/${bill.id}/edit`)}>Edit</Button>
              <Button size="sm" loading={postBill.isPending} onClick={() => run(() => postBill.mutateAsync(bill.id), 'Bill posted')}>Post bill</Button>
            </>
          )}
          {canManage && bill?.status === 'POSTED' && (
            <>
              {bill.lines.length > 0 && !bill.opening && (
                <Button variant="outline" size="sm" leftIcon={<Undo2 className="h-4 w-4" />} onClick={() => navigate(`${ACC}/purchases/returns/new?bill=${bill.id}`)}>Return to vendor</Button>
              )}
              {bill.balance > 0 && (
                <Button size="sm" leftIcon={<Banknote className="h-4 w-4" />} onClick={() => navigate(`${ACC}/purchases/payments/new?vendor=${bill.vendorId}&bill=${bill.id}`)}>Record payment</Button>
              )}
              <Button variant="danger" size="sm" onClick={() => setCancelOpen(true)}>Cancel</Button>
            </>
          )}
          {canManage && ret?.status === 'POSTED' && <Button variant="danger" size="sm" onClick={() => setCancelOpen(true)}>Cancel</Button>}
        </div>
      </div>

      <Card>
        <CardBody className="space-y-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-surface-400">{kind === 'bill' ? 'Purchase bill' : 'Purchase return'}</p>
              <h1 className="text-2xl font-bold text-surface-900">{doc.number || 'Draft'}</h1>
            </div>
            <DocStatus status={status} />
          </div>
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            <Field label="Vendor"><Link className="text-brand-600 hover:underline" to={`${ACC}/purchases/vendors/${doc.vendorId}`}>{vendorName(doc.vendorId)}</Link></Field>
            {bill && <Field label="Vendor invoice">{bill.vendorRef}</Field>}
            <Field label="Date">{formatDate(doc.date)}</Field>
            {bill && <Field label="Due date">{formatDate(bill.dueDate)}</Field>}
            {ret && <Field label="Against bill">{ret.billId ? <Link className="text-brand-600 hover:underline" to={`${ACC}/purchases/bills/${ret.billId}`}>Open bill</Link> : 'None'}</Field>}
            <Field label="Job / project">{jobCode(doc.jobId)}</Field>
            <Field label="Reference">{doc.reference}</Field>
            {foreign && <Field label="Currency">{`${cur} at ${doc.exchangeRate} KWD`}</Field>}
            {bill?.opening && <Field label="Source">Imported from the old system</Field>}
          </div>
          {doc.cancelReason && (
            <p className="rounded-lg bg-danger-50 px-3 py-2 text-sm text-danger-700">Cancelled {doc.cancelledAt ? formatDateTime(doc.cancelledAt) : ''}: {doc.cancelReason}</p>
          )}
        </CardBody>
      </Card>

      {doc.lines.length > 0 && (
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
                {doc.lines.map((l) => (
                  <tr key={l.id}>
                    <td className="table-td font-mono text-xs text-surface-500">{l.itemCode}</td>
                    <td className="table-td text-surface-900">{l.nameEn}</td>
                    <td className="table-td text-right"><ArabicText>{l.nameAr}</ArabicText></td>
                    <td className="table-td text-right"><QtyText value={l.qty} uom={l.uom} /></td>
                    <td className="table-td text-right"><Amount value={foreign ? l.fxRate ?? l.rate : l.rate} currency={cur} /></td>
                    <td className="table-td text-right font-medium"><Amount value={foreign ? l.fxAmount ?? l.amount : l.amount} currency={cur} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {expenseLines.length > 0 && (
        <Card>
          <CardHeader title="Expenses" />
          <div className="overflow-x-auto scrollbar-thin">
            <table className="w-full text-sm min-w-[560px]">
              <thead>
                <tr><th className="table-th">Account</th><th className="table-th">Description</th><th className="table-th text-right">Amount</th></tr>
              </thead>
              <tbody>
                {expenseLines.map((e) => (
                  <tr key={e.id}>
                    <td className="table-td"><span className="font-mono text-xs text-surface-500">{e.accountCode}</span> {e.accountName}</td>
                    <td className="table-td text-surface-700">{e.description}</td>
                    <td className="table-td text-right font-medium"><Amount value={foreign ? e.fxAmount ?? e.amount : e.amount} currency={cur} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <Card>
        <CardBody className="flex flex-col items-end gap-1 text-sm">
          <div className="flex w-full max-w-xs justify-between font-semibold text-surface-900"><span>Total</span><Amount value={foreign ? doc.fxTotal ?? 0 : doc.total} currency={cur} code /></div>
          {foreign && <div className="flex w-full max-w-xs justify-between text-xs text-surface-500"><span>Booked in KWD at {doc.exchangeRate}</span><Kwd value={doc.total} code /></div>}
          {bill?.status === 'POSTED' && (
            <>
              <div className="flex w-full max-w-xs justify-between text-surface-500"><span>Paid / returned</span><Amount value={foreign ? bill.fxPaid ?? 0 : bill.paid} currency={cur} /></div>
              <div className="flex w-full max-w-xs justify-between font-semibold text-surface-900"><span>Balance to pay</span><Amount value={foreign ? (bill.fxTotal ?? 0) - (bill.fxPaid ?? 0) : bill.balance} currency={cur} code /></div>
              {foreign && <div className="flex w-full max-w-xs justify-between text-xs text-surface-500"><span>Balance in KWD (books)</span><Kwd value={bill.balance} code /></div>}
            </>
          )}
          {ret?.status === 'POSTED' && (
            <>
              <div className="flex w-full max-w-xs justify-between text-surface-500"><span>Taken off the bill</span><Kwd value={ret.allocated} /></div>
              <div className="flex w-full max-w-xs justify-between text-surface-500"><span>Credit with vendor</span><Kwd value={ret.total - ret.allocated} /></div>
            </>
          )}
        </CardBody>
      </Card>

      {doc.notes && <Card><CardBody><p className="text-xs font-semibold uppercase tracking-wider text-surface-400">Notes</p><p className="mt-1 whitespace-pre-line text-sm text-surface-700">{doc.notes}</p></CardBody></Card>}

      {bill?.status === 'POSTED' && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <Linked title="Payments and credits" empty="No payments yet"
            rows={[
              ...billPayments.map((p) => ({ id: p.id, to: `${ACC}/purchases/payments/${p.id}`, label: p.number, sub: formatDate(p.date), amount: p.allocations.find((a) => a.documentId === bill.id)?.amount ?? 0 })),
              ...creditsApplied.map((r) => ({ id: r.id, to: `${ACC}/purchases/returns/${r.id}`, label: r.number, sub: 'Credit applied · no money paid', amount: r.applications?.find((a) => a.documentId === bill.id)?.amount ?? 0 })),
            ]} />
          <Linked title="Purchase returns" empty="No returns"
            rows={returns.map((r) => ({ id: r.id, to: `${ACC}/purchases/returns/${r.id}`, label: r.number, sub: r.status === 'CANCELLED' ? 'Cancelled' : formatDate(r.date), amount: r.total }))} />
        </div>
      )}

      {kind === 'bill' && <AttachmentsCard kind="bills" docId={doc.id} canManage={canManage} />}

      <p className="text-xs text-surface-400">Entered by {doc.createdBy} on {formatDateTime(doc.createdAt)}</p>

      <CancelDialog
        open={cancelOpen}
        onClose={() => setCancelOpen(false)}
        title={`Cancel ${doc.number}?`}
        description={kind === 'bill'
          ? 'The postings are reversed and the received goods are taken back out of stock. The number is kept, marked cancelled.'
          : 'The postings are reversed and the returned goods come back into stock.'}
        loading={cancelBill.isPending || cancelReturn.isPending}
        onConfirm={(reason) =>
          run(
            (): Promise<unknown> => (kind === 'bill' ? cancelBill.mutateAsync({ id: doc.id, reason }) : cancelReturn.mutateAsync({ id: doc.id, reason })),
            `${doc.number} cancelled`,
            () => setCancelOpen(false)
          )
        }
      />
      <ConfirmDialog
        open={deleteOpen}
        onClose={() => setDeleteOpen(false)}
        title="Delete this draft?"
        description="The draft has no number and no postings, so nothing else changes."
        confirmLabel="Delete draft"
        loading={deleteDraft.isPending}
        onConfirm={() => run(() => deleteDraft.mutateAsync(doc.id), 'Draft deleted', () => navigate(`${ACC}/purchases/bills`))}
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
