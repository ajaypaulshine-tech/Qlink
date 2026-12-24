import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowLeft, Plus, Trash2 } from 'lucide-react';
import { PageHeader } from '@/components/common/PageHeader';
import { Card, CardBody } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { DataTable, type Column } from '@/components/tables/DataTable';
import { useToast } from '@/components/feedback/ToastContext';
import { formatDate, todayISO } from '@/utils/date';
import { formatKwd, sumFils, type Fils } from '@/lib/money';
import type { Voucher } from '@/types/accounts';
import { useChart, useJobs, useJournalVoucher, useVouchers } from '../hooks/useAccounts';
import { DecimalInput, DocStatus, Kwd } from '../components/Money';
import { ACC } from '../components/shared';
import { newLineKey } from '../components/lines';
import { ExpenseTagFields } from '../components/ExpenseTagFields';

/** Journal vouchers (shown as a tab on the Accounting page). */
export function JournalVoucherList() {
  const navigate = useNavigate();
  const { data = [], isLoading, error, refetch } = useVouchers({ kind: 'JOURNAL' });
  const columns: Column<Voucher>[] = [
    { key: 'number', header: 'Voucher', sortable: true, sortValue: (r) => r.number, accessor: (r) => <span className="font-medium text-surface-900">{r.number}</span> },
    { key: 'date', header: 'Date', sortable: true, sortValue: (r) => r.date, accessor: (r) => formatDate(r.date) },
    { key: 'narration', header: 'Narration', accessor: (r) => r.narration },
    { key: 'reference', header: 'Reference', accessor: (r) => r.reference || '-' },
    { key: 'total', header: 'Amount', sortable: true, sortValue: (r) => r.total, className: 'text-right', headerClassName: 'text-right', accessor: (r) => <Kwd value={r.total} /> },
    { key: 'status', header: 'Status', accessor: (r) => <DocStatus status={r.status} /> },
  ];
  return <DataTable data={data} columns={columns} keyExtractor={(r) => r.id} loading={isLoading} error={error ? (error as Error).message : null} onRetry={refetch}
    onRowClick={(r) => navigate(`${ACC}/accounting/vouchers/${r.id}`)}
    emptyState={{ title: 'No journal vouchers yet', description: 'Use a journal for accruals, depreciation, corrections and other entries that are not a document.' }} />;
}

interface JLine { key: string; accountId: string; debit: Fils; credit: Fils; memo: string; jobId: string; employeeId: string; vehicleId: string }
const blank = (): JLine => ({ key: newLineKey(), accountId: '', debit: 0, credit: 0, memo: '', jobId: '', employeeId: '', vehicleId: '' });

/** Enter a balanced journal voucher. Receivables, payables and inventory move only through their documents. */
export function JournalVoucherFormPage() {
  const navigate = useNavigate();
  const toast = useToast();
  const save = useJournalVoucher();
  const { data: chart = [] } = useChart();
  const { data: jobs = [] } = useJobs();
  const [date, setDate] = useState(todayISO());
  const [narration, setNarration] = useState('');
  const [reference, setReference] = useState('');
  const [lines, setLines] = useState<JLine[]>([blank(), blank()]);
  const [submitted, setSubmitted] = useState(false);

  const accounts = useMemo(
    () => chart.filter((a) => !a.isGroup && a.status === 'ACTIVE' && !['RECEIVABLES', 'PAYABLES', 'INVENTORY'].includes(a.systemKey ?? '')).sort((a, b) => a.code.localeCompare(b.code)),
    [chart]
  );
  // Employee and vehicle tags feed the expense report, so only expense lines take them.
  const isExpense = (accountId: string) => chart.find((a) => a.id === accountId)?.type === 'EXPENSE';
  const update = (key: string, patch: Partial<JLine>) => setLines((ls) => ls.map((l) => (l.key === key ? { ...l, ...patch } : l)));
  const dr = sumFils(lines.map((l) => l.debit));
  const cr = sumFils(lines.map((l) => l.credit));
  const used = lines.filter((l) => l.debit || l.credit);

  const problems = [
    narration.trim().length < 3 && 'Add a narration explaining the entry',
    used.length < 2 && 'Enter at least two lines with an amount',
    used.some((l) => !l.accountId) && 'Choose an account on every line with an amount',
    used.some((l) => l.debit && l.credit) && 'A line has a debit or a credit, not both',
    dr !== cr && `Debits ${formatKwd(dr)} and credits ${formatKwd(cr)} must be equal`,
  ].filter(Boolean) as string[];

  async function submit() {
    setSubmitted(true);
    if (problems.length) return;
    try {
      const v = await save.mutateAsync({
        date, narration: narration.trim(), reference: reference.trim() || undefined,
        lines: used.map((l) => ({ accountId: l.accountId, debit: l.debit, credit: l.credit, memo: l.memo, jobId: l.jobId || undefined,
          ...(isExpense(l.accountId) ? { employeeId: l.employeeId || undefined, vehicleId: l.vehicleId || undefined } : {}) })),
      });
      toast.success(`Journal ${v.number} posted`);
      navigate(`${ACC}/accounting/vouchers/${v.id}`, { replace: true });
    } catch (err) {
      toast.error('Could not post journal', err instanceof Error ? err.message : '');
    }
  }

  return (
    <div className="page-container">
      <div><Button variant="ghost" size="sm" leftIcon={<ArrowLeft className="h-4 w-4" />} onClick={() => navigate(-1)}>Back</Button></div>
      <PageHeader title="New journal voucher" subtitle="For accruals, depreciation, corrections and transfers between ledger accounts"
        breadcrumbs={[{ label: 'Accounts' }, { label: 'Accounting' }, { label: 'Journal' }]} />
      <Card>
        <CardBody className="grid grid-cols-1 gap-4 md:grid-cols-4">
          <Input label="Date" type="date" required value={date} max={todayISO()} onChange={(e) => e.target.value && setDate(e.target.value)} />
          <Input label="Narration" required value={narration} maxLength={160} onChange={(e) => setNarration(e.target.value)} className="md:col-span-2"
            placeholder="e.g. Depreciation of vehicles for December" error={submitted && narration.trim().length < 3 ? 'Required' : undefined} />
          <Input label="Reference" value={reference} maxLength={60} onChange={(e) => setReference(e.target.value)} />
        </CardBody>
      </Card>
      <Card>
        <div className="overflow-x-auto scrollbar-thin">
          <table className="w-full text-sm min-w-[1160px]">
            <thead>
              <tr>
                <th className="table-th px-3 min-w-[240px]">Account</th>
                <th className="table-th px-3 min-w-[180px]">Line memo</th>
                <th className="table-th px-3 w-44">Job</th>
                <th className="table-th px-3 w-72" title="For travel, fuel and maintenance reports">Employee / vehicle</th>
                <th className="table-th px-3 w-36 text-right">Debit</th>
                <th className="table-th px-3 w-36 text-right">Credit</th>
                <th className="table-th px-3 w-10" aria-label="Remove" />
              </tr>
            </thead>
            <tbody>
              {lines.map((l, idx) => (
                <tr key={l.key}>
                  <td className="table-td px-3">
                    <select className="form-input text-sm" value={l.accountId} onChange={(e) => update(l.key, { accountId: e.target.value })} aria-label={`Line ${idx + 1} account`}>
                      <option value="">Select account…</option>
                      {accounts.map((a) => <option key={a.id} value={a.id}>{a.code} · {a.name}</option>)}
                    </select>
                  </td>
                  <td className="table-td px-3"><input className="form-input text-sm" maxLength={80} value={l.memo} onChange={(e) => update(l.key, { memo: e.target.value })} aria-label={`Line ${idx + 1} memo`} /></td>
                  <td className="table-td px-3">
                    <select className="form-input text-sm" value={l.jobId} onChange={(e) => update(l.key, { jobId: e.target.value })} aria-label={`Line ${idx + 1} job`}>
                      <option value="">No job</option>
                      {jobs.filter((j) => j.status === 'OPEN').map((j) => <option key={j.id} value={j.id}>{j.code}</option>)}
                    </select>
                  </td>
                  <td className="table-td px-3">
                    {isExpense(l.accountId)
                      ? <ExpenseTagFields compact label={`Line ${idx + 1}`} value={{ employeeId: l.employeeId, vehicleId: l.vehicleId }} onChange={(t) => update(l.key, t)} />
                      : <span className="text-xs text-surface-400">Expense lines only</span>}
                  </td>
                  <td className="table-td px-3"><DecimalInput value={l.debit} onValueChange={(debit) => update(l.key, { debit, credit: debit ? 0 : l.credit })} aria-label={`Line ${idx + 1} debit`} className="text-sm" /></td>
                  <td className="table-td px-3"><DecimalInput value={l.credit} onValueChange={(credit) => update(l.key, { credit, debit: credit ? 0 : l.debit })} aria-label={`Line ${idx + 1} credit`} className="text-sm" /></td>
                  <td className="px-2 py-2">
                    <button type="button" onClick={() => setLines((ls) => ls.filter((x) => x.key !== l.key))} disabled={lines.length <= 2}
                      className="p-1.5 rounded-lg text-surface-400 hover:text-danger-600 hover:bg-danger-50 disabled:opacity-30" aria-label={`Remove line ${idx + 1}`}>
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
            <tfoot className="bg-surface-50 font-semibold">
              <tr>
                <td colSpan={4} className="table-td px-3 text-right text-surface-600">
                  {dr === cr ? <span className="text-success-700">Balanced</span> : <span className="text-danger-600">Out by {formatKwd(Math.abs(dr - cr))}</span>}
                </td>
                <td className="table-td px-3 text-right"><Kwd value={dr} /></td>
                <td className="table-td px-3 text-right"><Kwd value={cr} /></td>
                <td />
              </tr>
            </tfoot>
          </table>
        </div>
        <CardBody>
          <Button variant="outline" size="sm" leftIcon={<Plus className="h-4 w-4" />} onClick={() => setLines((ls) => [...ls, blank()])}>Add line</Button>
          <p className="mt-2 text-xs text-surface-400">Receivables, payables and inventory are not listed: they change only through invoices, bills, receipts, payments and stock documents.</p>
        </CardBody>
      </Card>
      {submitted && problems.length > 0 && <ul className="rounded-lg bg-danger-50 px-4 py-3 text-sm text-danger-700">{problems.map((p) => <li key={p}>{p}</li>)}</ul>}
      <div className="flex justify-end gap-2">
        <Button variant="outline" onClick={() => navigate(-1)} disabled={save.isPending}>Cancel</Button>
        <Button onClick={submit} loading={save.isPending}>Post journal</Button>
      </div>
    </div>
  );
}
