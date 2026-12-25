import { useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';
import { Card, CardBody, CardHeader } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { PageLoader } from '@/components/feedback/PageLoader';
import { ErrorState } from '@/components/feedback/ErrorState';
import { useToast } from '@/components/feedback/ToastContext';
import { formatDate, formatDateTime } from '@/utils/date';
import { sumFils } from '@/lib/money';
import type { VoucherKind } from '@/types/accounts';
import { useCancelVoucher, useChart, useVoucher } from '../hooks/useAccounts';
import { useAccountsAccess, useExpenseTagLookups, useLookups } from '../hooks/useAccountsAccess';
import { DocStatus, Kwd } from '../components/Money';
import { ACC, CancelDialog, Field } from '../components/shared';
import { AttachmentsCard } from '../components/Attachments';

const KIND_LABEL: Record<VoucherKind, string> = {
  JOURNAL: 'Journal voucher',
  CONTRA: 'Transfer',
  MONEY_IN: 'Money in',
  MONEY_OUT: 'Money out',
};

/** A posted voucher (journal, transfer, money in or out) with its journal lines. */
export function VoucherViewPage() {
  const { id = '' } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const toast = useToast();
  const { canManage } = useAccountsAccess();
  const { jobCode } = useLookups();
  const { employeeName, vehicleName } = useExpenseTagLookups();
  const { data: v, isLoading, error, refetch } = useVoucher(id);
  const { data: chart = [] } = useChart();
  const cancel = useCancelVoucher();
  const [cancelOpen, setCancelOpen] = useState(false);

  if (isLoading) return <PageLoader />;
  if (error || !v) return <div className="page-container"><ErrorState title="Voucher not found" message={(error as Error | null)?.message} onRetry={refetch} /></div>;

  const account = (accountId?: string) => {
    const a = chart.find((x) => x.id === accountId);
    return a ? `${a.code} · ${a.name}` : '';
  };
  const back = v.kind === 'JOURNAL' ? `${ACC}/accounting/vouchers` : `${ACC}/banking/${v.kind === 'CONTRA' ? 'transfers' : 'transactions'}`;
  const tagged = v.lines.some((l) => l.employeeId || l.vehicleId);
  const debit = sumFils(v.lines.map((l) => l.debit));
  const credit = sumFils(v.lines.map((l) => l.credit));

  return (
    <div className="page-container">
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="ghost" size="sm" leftIcon={<ArrowLeft className="h-4 w-4" />} onClick={() => navigate(back)}>Back</Button>
        {canManage && v.status === 'POSTED' && <div className="ml-auto"><Button variant="danger" size="sm" onClick={() => setCancelOpen(true)}>Cancel</Button></div>}
      </div>
      <Card>
        <CardBody className="space-y-5">
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-surface-400">{KIND_LABEL[v.kind]}</p>
              <h1 className="text-2xl font-bold text-surface-900">{v.number}</h1>
            </div>
            <DocStatus status={v.status} />
          </div>
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            <Field label="Date">{formatDate(v.date)}</Field>
            <Field label="Reference">{v.reference}</Field>
            <Field label="Amount"><Kwd value={v.total} code /></Field>
            {v.kind === 'CONTRA' && <Field label="From">{account(v.accountId)}</Field>}
            {v.kind === 'CONTRA' && <Field label="To">{account(v.counterAccountId)}</Field>}
            {(v.kind === 'MONEY_IN' || v.kind === 'MONEY_OUT') && <Field label={v.kind === 'MONEY_IN' ? 'Into' : 'Out of'}>{account(v.accountId)}</Field>}
            {v.jobId && <Field label="Job">{jobCode(v.jobId)}</Field>}
          </div>
          <Field label="Narration">{v.narration}</Field>
          {v.status === 'CANCELLED' && (
            <div className="rounded-lg bg-danger-50 px-4 py-3 text-sm text-danger-700">
              Cancelled{v.cancelledAt ? ` on ${formatDateTime(v.cancelledAt)}` : ''}{v.cancelReason ? `: ${v.cancelReason}` : ''}
            </div>
          )}
        </CardBody>
      </Card>

      <Card>
        <CardHeader title="Journal lines" />
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-sm">
            <thead>
              <tr>
                <th className="table-th">Account</th><th className="table-th">Memo</th><th className="table-th">Job</th>
                {tagged && <><th className="table-th">Employee</th><th className="table-th">Vehicle</th></>}
                <th className="table-th text-right">Debit</th><th className="table-th text-right">Credit</th>
              </tr>
            </thead>
            <tbody>
              {v.lines.map((l, i) => (
                <tr key={`${l.accountId}-${i}`}>
                  <td className="table-td font-medium text-surface-900">{account(l.accountId)}</td>
                  <td className="table-td text-surface-600">{l.memo || '-'}</td>
                  <td className="table-td">{jobCode(l.jobId) || '-'}</td>
                  {tagged && <><td className="table-td">{employeeName(l.employeeId) || '-'}</td><td className="table-td">{vehicleName(l.vehicleId) || '-'}</td></>}
                  <td className="table-td text-right">{l.debit ? <Kwd value={l.debit} /> : ''}</td>
                  <td className="table-td text-right">{l.credit ? <Kwd value={l.credit} /> : ''}</td>
                </tr>
              ))}
            </tbody>
            <tfoot className="border-t border-surface-200 font-semibold">
              <tr>
                <td className="table-td" colSpan={tagged ? 5 : 3}>Total</td>
                <td className="table-td text-right"><Kwd value={debit} /></td>
                <td className="table-td text-right"><Kwd value={credit} /></td>
              </tr>
            </tfoot>
          </table>
        </div>
      </Card>
      <AttachmentsCard kind="vouchers" docId={v.id} canManage={canManage} />
      <p className="text-xs text-surface-400">Recorded by {v.createdBy} on {formatDateTime(v.createdAt)}</p>
      <CancelDialog open={cancelOpen} onClose={() => setCancelOpen(false)} title={`Cancel ${v.number}?`}
        description="The posting is reversed with a matching entry. Lines already ticked on a bank statement must be unticked first." loading={cancel.isPending}
        onConfirm={async (reason) => {
          try {
            await cancel.mutateAsync({ id: v.id, reason });
            toast.success(`${v.number} cancelled`);
            setCancelOpen(false);
          } catch (err) {
            toast.error('Could not cancel', err instanceof Error ? err.message : '');
          }
        }} />
    </div>
  );
}
