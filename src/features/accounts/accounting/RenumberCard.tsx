import { useState } from 'react';
import { History, ListOrdered } from 'lucide-react';
import { Card, CardBody, CardHeader } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { Switch } from '@/components/ui/Switch';
import { Badge } from '@/components/ui/Badge';
import { ConfirmDialog } from '@/components/ui/Dialog';
import { Pagination } from '@/components/ui/Pagination';
import { usePagedRows } from '@/hooks/usePagedRows';
import { useToast } from '@/components/feedback/ToastContext';
import { addDaysToDate, formatDate, formatDateTime, todayISO } from '@/utils/date';
import type { RenumberPlan, RenumberSeries } from '@/types/accounts';
import { useAccountsSettings, useRenumber, useRenumberHistory, useRenumberPreview } from '../hooks/useAccounts';
import { DocStatus, Kwd } from '../components/Money';

/** `hint`: what shares the series, so it is renumbered in the same run. */
const SERIES: Array<{ value: RenumberSeries; label: string; hint: string }> = [
  { value: 'JOURNAL', label: 'Journal vouchers (JV)', hint: 'Manual journal vouchers.' },
  { value: 'BANK_PAYMENT', label: 'Bank payments (BP)', hint: 'Vendor payments and Banking money out, paid by bank. They share one series, so they are renumbered together.' },
  { value: 'CASH_PAYMENT', label: 'Cash payments (CP)', hint: 'Vendor payments and Banking money out, paid in cash. They share one series, so they are renumbered together.' },
  { value: 'BANK_RECEIPT', label: 'Bank receipts (BR)', hint: 'Customer receipts and Banking money in, received by bank. They share one series, so they are renumbered together.' },
  { value: 'CASH_RECEIPT', label: 'Cash receipts (CR)', hint: 'Customer receipts and Banking money in, received in cash. They share one series, so they are renumbered together.' },
];
const SERIES_LABEL = Object.fromEntries(SERIES.map((s) => [s.value, s.label.split(' (')[0]]));

const SOURCE_LABEL: Record<string, string> = {
  RECEIPT: 'Customer receipt',
  VENDOR_PAYMENT: 'Vendor payment',
  MONEY_IN: 'Money in',
  MONEY_OUT: 'Money out',
  JOURNAL: 'Journal voucher',
};

/**
 * Admin only. Puts the journal vouchers, payments or receipts dated from a chosen day back in date order, continuing
 * from the numbers used before that day. The number changes on the document and its ledger entries together, and
 * every old number stays searchable in the history, so a number quoted from an old printout can still be found.
 */
export function RenumberCard() {
  const toast = useToast();
  const { data: settings } = useAccountsSettings();
  const preview = useRenumberPreview();
  const renumber = useRenumber();
  const [docType, setDocType] = useState<RenumberSeries>('BANK_PAYMENT');
  const [dateFrom, setDateFrom] = useState('');
  const [start, setStart] = useState('');
  const [plan, setPlan] = useState<RenumberPlan | null>(null);
  const [onlyChanges, setOnlyChanges] = useState(true);
  const [confirming, setConfirming] = useState(false);
  const [search, setSearch] = useState('');
  const { data: history = [] } = useRenumberHistory(search.trim() || undefined);

  // Nothing on or before the lock date may change, so the earliest start is the day after it.
  const earliest = settings?.lockDate ? addDaysToDate(settings.lockDate, 1) : undefined;
  const from = dateFrom || earliest || `${todayISO().slice(0, 4)}-01-01`;
  const input = { docType, dateFrom: from, startNumber: start ? Number(start) : undefined };
  const rows = plan ? plan.rows.filter((r) => !onlyChanges || r.oldNumber !== r.newNumber) : [];
  const { pageRows, pagination } = usePagedRows(rows);
  const historyPage = usePagedRows(history);

  function change(fn: () => void) {
    fn();
    setPlan(null);
  }

  async function runPreview() {
    try {
      setPlan(await preview.mutateAsync(input));
    } catch (err) {
      toast.error('Could not prepare the renumbering', err instanceof Error ? err.message : '');
    }
  }

  async function apply() {
    try {
      const done = await renumber.mutateAsync(input);
      toast.success(`${done.changed} document${done.changed === 1 ? '' : 's'} renumbered`, 'The old numbers are kept in the renumbering history.');
      setConfirming(false);
      setPlan(null);
    } catch (err) {
      toast.error('Could not renumber', err instanceof Error ? err.message : '');
    }
  }

  return (
    <>
      <Card>
        <CardHeader title="Renumber documents"
          subtitle="Admin only. Puts journal vouchers, payments or receipts back in date order, continuing from the numbers used before the start date. Cancelled documents keep their place." />
        <CardBody className="space-y-4">
          <div className="flex flex-wrap items-end gap-3">
            <div className="w-full sm:w-72">
              <Select label="Documents" value={docType} onChange={(e) => change(() => setDocType(e.target.value as RenumberSeries))}
                options={SERIES.map((s) => ({ value: s.value, label: s.label }))} />
            </div>
            <div className="w-44">
              <Input label="Dated from" type="date" value={from} min={earliest} max={todayISO()}
                onChange={(e) => e.target.value && change(() => setDateFrom(e.target.value))} />
            </div>
            <div className="w-40">
              <Input label="Start at number" type="number" min={1} value={start} placeholder="Automatic"
                onChange={(e) => change(() => setStart(e.target.value))} />
            </div>
            <Button variant="outline" leftIcon={<ListOrdered className="h-4 w-4" />} onClick={() => void runPreview()} loading={preview.isPending}>Preview</Button>
          </div>
          <p className="text-xs text-surface-500">
            {SERIES.find((s) => s.value === docType)?.hint}
            {settings?.lockDate && <> The books are locked up to {formatDate(settings.lockDate)}; documents on or before that date are never renumbered.</>}
          </p>

          {plan && (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-surface-50 px-4 py-3 text-sm dark:bg-surface-800">
                <p>
                  {plan.rows.length === 0
                    ? `No ${plan.label.toLowerCase()} dated from ${formatDate(plan.dateFrom)}.`
                    : plan.changed === 0
                      ? `All ${plan.rows.length} ${plan.label.toLowerCase()} from ${formatDate(plan.dateFrom)} are already in order. Nothing to change.`
                      : <><span className="font-semibold">{plan.changed} of {plan.rows.length}</span> {plan.label.toLowerCase()} get a new number,
                        from {plan.rows[0]!.newNumber} to {plan.rows[plan.rows.length - 1]!.newNumber}. New documents then continue from number {plan.nextNumber}.</>}
                </p>
                <div className="flex items-center gap-4">
                  <Switch size="sm" checked={onlyChanges} onChange={setOnlyChanges} label="Only changes" />
                  <Button size="sm" disabled={plan.changed === 0} onClick={() => setConfirming(true)}>Renumber {plan.changed} document{plan.changed === 1 ? '' : 's'}</Button>
                </div>
              </div>
              {rows.length > 0 && (
                <div className="overflow-x-auto rounded-lg border border-surface-200 dark:border-surface-700">
                  <table className="w-full min-w-[860px] text-sm">
                    <thead>
                      <tr>
                        <th className="table-th">Date</th><th className="table-th">Type</th><th className="table-th">Party / narration</th>
                        <th className="table-th">Status</th><th className="table-th text-right">Amount</th>
                        <th className="table-th">Current no.</th><th className="table-th">New no.</th>
                      </tr>
                    </thead>
                    <tbody>
                      {pageRows.map((r) => {
                        const moved = r.oldNumber !== r.newNumber;
                        return (
                          <tr key={r.id}>
                            <td className="whitespace-nowrap table-td">{formatDate(r.docDate)}</td>
                            <td className="whitespace-nowrap table-td text-surface-600">{SOURCE_LABEL[r.source] ?? r.source}</td>
                            <td className="max-w-[260px] truncate table-td" title={r.description}>{r.description}</td>
                            <td className="table-td"><DocStatus status={r.status} /></td>
                            <td className="table-td text-right"><Kwd value={r.amount} /></td>
                            <td className={`whitespace-nowrap table-td font-mono text-xs ${moved ? 'text-surface-400 line-through' : ''}`}>{r.oldNumber}</td>
                            <td className={`whitespace-nowrap table-td font-mono text-xs ${moved ? 'font-semibold text-brand-600' : 'text-surface-500'}`}>{r.newNumber}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                  <Pagination {...pagination} />
                </div>
              )}
            </div>
          )}
        </CardBody>
      </Card>

      <Card>
        <CardHeader title="Renumbering history" subtitle="Every number changed by a renumbering, with who did it and when. Search an old number from a printout to find the document."
          action={<div className="w-56"><Input placeholder="Search old or new number" value={search} maxLength={50} onChange={(e) => setSearch(e.target.value)} aria-label="Search renumbering history" /></div>} />
        {history.length === 0 ? (
          <CardBody><p className="flex items-center gap-2 text-sm text-surface-400"><History className="h-4 w-4" />{search ? 'No renumbering matches that number.' : 'No documents have been renumbered yet.'}</p></CardBody>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-sm">
              <thead>
                <tr>
                  <th className="table-th">Renumbered</th><th className="table-th">By</th><th className="table-th">Series</th>
                  <th className="table-th">Document date</th><th className="table-th">Old no.</th><th className="table-th">New no.</th>
                </tr>
              </thead>
              <tbody>
                {historyPage.pageRows.map((h) => (
                  <tr key={`${h.runId}-${h.sourceId}`}>
                    <td className="whitespace-nowrap table-td">{h.creationDate ? formatDateTime(h.creationDate) : ''}</td>
                    <td className="table-td text-surface-600">{h.createdBy}</td>
                    <td className="table-td"><Badge size="sm">{SERIES_LABEL[h.docType] ?? h.docType}</Badge></td>
                    <td className="whitespace-nowrap table-td">{formatDate(h.docDate)}</td>
                    <td className="whitespace-nowrap table-td font-mono text-xs text-surface-500">{h.oldNumber}</td>
                    <td className="whitespace-nowrap table-td font-mono text-xs font-semibold">{h.newNumber}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <Pagination {...historyPage.pagination} />
          </div>
        )}
      </Card>

      <ConfirmDialog open={confirming} onClose={() => setConfirming(false)} onConfirm={() => void apply()} loading={renumber.isPending}
        title={plan ? `Renumber ${plan.changed} ${plan.label.toLowerCase()}?` : 'Renumber?'}
        description="The new numbers replace the old ones on the documents and in the ledger. Copies already printed or sent keep the old numbers; those stay searchable in the renumbering history. This is recorded in the activity log."
        confirmLabel="Renumber" variant="danger" />
    </>
  );
}
