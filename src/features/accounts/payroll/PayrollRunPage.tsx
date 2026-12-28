import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { AlertTriangle, ArrowLeft, Download, FileText, RefreshCw, Send, Trash2, Wallet } from 'lucide-react';
import { PageHeader } from '@/components/common/PageHeader';
import { Button } from '@/components/ui/Button';
import { buttonClass } from '@/components/ui/buttonStyles';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { Dialog } from '@/components/ui/Dialog';
import { Card, CardBody } from '@/components/ui/Card';
import { TableSkeleton } from '@/components/ui/Skeleton';
import { ErrorState } from '@/components/feedback/ErrorState';
import { useToast } from '@/components/feedback/ToastContext';
import { DataTable, type Column } from '@/components/tables/DataTable';
import { toKwdString } from '@/lib/money';
import { formatDate, todayISO } from '@/utils/date';
import type { PayrollLine } from '@/types/accounts';
import { useChart } from '../hooks/useAccounts';
import { useAccountsAccess } from '../hooks/useAccountsAccess';
import { DecimalInput, DocStatus, Kwd } from '../components/Money';
import { ACC, CancelDialog, Field } from '../components/shared';
import {
  useCancelPayroll,
  useDeletePayroll,
  usePayPayroll,
  usePayrollRun,
  usePostPayroll,
  useRecalculatePayroll,
  useUpdatePayrollLine,
} from '../hooks/usePayroll';
import { periodLabel } from './period';

const hours = (minutes: number) => (minutes ? (minutes / 60).toFixed(1) : '-');

/** One month's payroll: review each employee, adjust, post, pay; download the bank list and print payslips. */
export function PayrollRunPage() {
  const { id = '' } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const toast = useToast();
  const { canManage } = useAccountsAccess();
  const { data, isLoading, error, refetch } = usePayrollRun(id);
  const recalc = useRecalculatePayroll();
  const remove = useDeletePayroll();
  const cancel = useCancelPayroll();
  const [editing, setEditing] = useState<PayrollLine>();
  const [posting, setPosting] = useState(false);
  const [paying, setPaying] = useState(false);
  const [cancelling, setCancelling] = useState(false);

  if (isLoading) return <div className="page-container"><TableSkeleton rows={6} /></div>;
  if (error || !data) return <div className="page-container"><ErrorState message={(error as Error)?.message ?? 'Not found'} onRetry={refetch} /></div>;
  const { run, lines, warnings } = data;
  const draft = run.status === 'DRAFT';
  const title = `Payroll ${periodLabel(run.periodStart)}`;

  async function act(work: () => Promise<unknown>, done: string) {
    try {
      await work();
      toast.success(done, title);
    } catch (err) {
      toast.error('Could not complete', err instanceof Error ? err.message : '');
    }
  }

  const columns: Column<PayrollLine>[] = [
    { key: 'emp', header: 'Employee', sortable: true, sortValue: (r) => r.employeeCode, accessor: (r) => <div><p className="font-medium text-surface-900">{r.employeeName}</p><p className="text-xs text-surface-500">{r.employeeCode}{r.note ? ` · ${r.note}` : ''}</p></div> },
    { key: 'fixed', header: 'Salary', align: 'right', accessor: (r) => <Kwd value={r.basicSalary + r.housingAllowance + r.transportAllowance + r.otherAllowance} /> },
    { key: 'unpaid', header: 'Unpaid days', align: 'right', accessor: (r) => r.unpaidDays || '-' },
    { key: 'ot', header: 'OT hours', align: 'right', accessor: (r) => hours(r.otMinutes + r.restDayMinutes + r.holidayMinutes) },
    { key: 'add', header: 'OT + bonus', align: 'right', accessor: (r) => <Kwd value={r.overtimePay + r.bonus} muted /> },
    { key: 'ded', header: 'Deductions', align: 'right', accessor: (r) => <Kwd value={r.absenceDeduction + r.lateDeduction + r.pifssEmployee + r.advanceRecovery + r.otherDeduction} muted /> },
    { key: 'net', header: 'Net pay', align: 'right', sortable: true, sortValue: (r) => r.netPay, accessor: (r) => <Kwd value={r.netPay} className="font-semibold" /> },
    { key: 'ind', header: 'Indemnity', align: 'right', accessor: (r) => <Kwd value={r.indemnityAccrual} muted /> },
  ];

  const action = (
    <div className="flex flex-wrap gap-2">
      <Link to={`${ACC}/payroll/runs`} className={buttonClass('outline', 'sm')}><ArrowLeft className="h-4 w-4" />Back</Link>
      <Button size="sm" variant="outline" leftIcon={<Download className="h-4 w-4" />} onClick={() => downloadBankList(title, lines)}>Bank list</Button>
      <Link to={`/print/payroll/${run.id}`} className={buttonClass('outline', 'sm')}><FileText className="h-4 w-4" />Payslips</Link>
      {canManage && draft && (
        <>
          <Button size="sm" variant="outline" leftIcon={<RefreshCw className="h-4 w-4" />} loading={recalc.isPending} onClick={() => act(() => recalc.mutateAsync(run.id), 'Recalculated from attendance')}>Recalculate</Button>
          <Button size="sm" variant="outline" leftIcon={<Trash2 className="h-4 w-4" />} loading={remove.isPending}
            onClick={() => act(async () => { await remove.mutateAsync(run.id); navigate(`${ACC}/payroll/runs`); }, 'Draft deleted')}>Delete</Button>
          <Button size="sm" leftIcon={<Send className="h-4 w-4" />} onClick={() => setPosting(true)}>Post</Button>
        </>
      )}
      {canManage && run.status === 'POSTED' && <Button size="sm" leftIcon={<Wallet className="h-4 w-4" />} onClick={() => setPaying(true)}>Pay salaries</Button>}
      {canManage && (run.status === 'POSTED' || run.status === 'PAID') && <Button size="sm" variant="danger" onClick={() => setCancelling(true)}>Cancel</Button>}
    </div>
  );

  return (
    <div className="page-container">
      <PageHeader title={title} subtitle={run.subCompanyName ?? 'Whole company'} breadcrumbs={[{ label: 'Accounts' }, { label: 'Payroll' }, { label: periodLabel(run.periodStart) }]} action={action} />

      <Card>
        <CardBody className="grid grid-cols-2 gap-4 sm:grid-cols-4 lg:grid-cols-7">
          <Field label="Status"><DocStatus status={run.status} /></Field>
          <Field label="Number">{run.number ?? 'Given when posted'}</Field>
          <Field label="Employees">{run.employeeCount}</Field>
          <Field label="Gross"><Kwd value={run.totalGross} /></Field>
          <Field label="Net pay"><Kwd value={run.totalNet} className="font-semibold" /></Field>
          <Field label="Employer PIFSS"><Kwd value={run.totalPifssEmployer} /></Field>
          <Field label="Indemnity accrued"><Kwd value={run.totalIndemnity} /></Field>
          <Field label="Posting date">{formatDate(run.postingDate)}</Field>
          {run.paidDate && <Field label="Paid on">{formatDate(run.paidDate)}</Field>}
        </CardBody>
      </Card>

      {warnings.length > 0 && (
        <div className="space-y-2 rounded-lg border border-warning-200 bg-warning-50 p-4 text-sm text-warning-800">
          {warnings.map((w) => <p key={w} className="flex gap-2"><AlertTriangle className="mt-0.5 h-4 w-4 flex-shrink-0" />{w}</p>)}
        </div>
      )}

      <DataTable data={lines} columns={columns} keyExtractor={(r) => r.id} onRowClick={canManage && draft ? setEditing : undefined}
        emptyState={{ title: 'No employees on this payroll', description: 'Set salaries under Payroll > Employee salaries, then recalculate.' }} />
      {draft && canManage && <p className="text-xs text-surface-500">Click an employee to add a bonus, recover an advance or enter other deductions.</p>}

      <LineDialog runId={run.id} line={editing} onClose={() => setEditing(undefined)} />
      <PostDialog open={posting} onClose={() => setPosting(false)} runId={run.id} postingDate={run.postingDate} net={run.totalNet} />
      <PayDialog open={paying} onClose={() => setPaying(false)} runId={run.id} postingDate={run.postingDate} net={run.totalNet} />
      <CancelDialog open={cancelling} onClose={() => setCancelling(false)} loading={cancel.isPending} title="Cancel payroll"
        description="The salary entry (and the payment, if booked) are reversed. The month can then be run again."
        onConfirm={(reason) => act(async () => { await cancel.mutateAsync({ id: run.id, reason }); setCancelling(false); }, 'Payroll cancelled')} />
    </div>
  );
}

function LineDialog({ runId, line, onClose }: { runId: string; line?: PayrollLine; onClose: () => void }) {
  const toast = useToast();
  const update = useUpdatePayrollLine();
  const [bonus, setBonus] = useState(0);
  const [advance, setAdvance] = useState(0);
  const [other, setOther] = useState(0);
  const [note, setNote] = useState('');
  useEffect(() => {
    if (!line) return;
    setBonus(line.bonus);
    setAdvance(line.advanceRecovery);
    setOther(line.otherDeduction);
    setNote(line.note ?? '');
  }, [line]);

  async function submit() {
    if (!line) return;
    try {
      await update.mutateAsync({ id: runId, lineId: line.id, input: { bonus, advanceRecovery: advance, otherDeduction: other, note } });
      toast.success('Updated', line.employeeName);
      onClose();
    } catch (err) {
      toast.error('Could not update', err instanceof Error ? err.message : '');
    }
  }

  const field = (label: string, value: number, onChange: (v: number) => void, hint: string) => (
    <div>
      <label className="form-label">{label}</label>
      <DecimalInput value={value} onValueChange={onChange} className="form-input text-right" />
      <p className="mt-1 text-xs text-surface-500">{hint}</p>
    </div>
  );

  return (
    <Dialog open={!!line} onClose={onClose} title={line?.employeeName ?? ''} description={line ? `${line.unpaidDays} unpaid day(s), ${hours(line.otMinutes)} h overtime, ${hours(line.restDayMinutes)} h weekly-off, ${hours(line.holidayMinutes)} h holiday work` : ''}
      dismissible={!update.isPending}
      footer={<><Button variant="outline" onClick={onClose} disabled={update.isPending}>Cancel</Button><Button onClick={submit} loading={update.isPending}>Save</Button></>}>
      <div className="space-y-4">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          {field('Bonus', bonus, setBonus, 'Added to gross pay')}
          {field('Advance recovered', advance, setAdvance, 'Credits Employee Advances')}
          {field('Other deductions', other, setOther, 'Penalties and the like')}
        </div>
        <Input label="Note on payslip" value={note} maxLength={300} onChange={(e) => setNote(e.target.value)} />
      </div>
    </Dialog>
  );
}

function PostDialog({ open, onClose, runId, postingDate, net }: { open: boolean; onClose: () => void; runId: string; postingDate: string; net: number }) {
  const toast = useToast();
  const postRun = usePostPayroll();
  const [date, setDate] = useState(postingDate);
  useEffect(() => { if (open) setDate(postingDate); }, [open, postingDate]);
  async function submit() {
    try {
      await postRun.mutateAsync({ id: runId, postingDate: date });
      toast.success('Payroll posted', 'Salaries, PIFSS and indemnity are booked');
      onClose();
    } catch (err) {
      toast.error('Could not post', err instanceof Error ? err.message : '');
    }
  }
  return (
    <Dialog open={open} onClose={onClose} size="sm" title="Post payroll" description={`Books the salary cost, PIFSS and indemnity, and ${toKwdString(net)} KWD net salaries payable. The figures are then fixed.`}
      dismissible={!postRun.isPending}
      footer={<><Button variant="outline" onClick={onClose} disabled={postRun.isPending}>Cancel</Button><Button onClick={submit} loading={postRun.isPending}>Post</Button></>}>
      <Input label="Posting date" type="date" value={date} onChange={(e) => setDate(e.target.value)} />
    </Dialog>
  );
}

function PayDialog({ open, onClose, runId, postingDate, net }: { open: boolean; onClose: () => void; runId: string; postingDate: string; net: number }) {
  const toast = useToast();
  const pay = usePayPayroll();
  const { data: chart = [] } = useChart();
  const accounts = useMemo(() => chart.filter((a) => (a.isBank || a.isCash) && !a.isGroup && a.status === 'ACTIVE'), [chart]);
  const [accountId, setAccountId] = useState('');
  const [date, setDate] = useState(todayISO());
  useEffect(() => {
    if (!open) return;
    setDate(todayISO() < postingDate ? postingDate : todayISO());
    setAccountId((current) => current || accounts.find((a) => a.isBank)?.id || accounts[0]?.id || '');
  }, [open, postingDate, accounts]);
  async function submit() {
    try {
      await pay.mutateAsync({ id: runId, accountId, date });
      toast.success('Salaries paid', `${toKwdString(net)} KWD`);
      onClose();
    } catch (err) {
      toast.error('Could not book the payment', err instanceof Error ? err.message : '');
    }
  }
  return (
    <Dialog open={open} onClose={onClose} size="sm" title="Pay salaries" description={`Books ${toKwdString(net)} KWD paid out of Salaries Payable. Download the bank list for the transfer itself.`}
      dismissible={!pay.isPending}
      footer={<><Button variant="outline" onClick={onClose} disabled={pay.isPending}>Cancel</Button><Button onClick={submit} loading={pay.isPending} disabled={!accountId}>Book payment</Button></>}>
      <div className="space-y-4">
        <Select label="Paid from" value={accountId} onChange={(e) => setAccountId(e.target.value)} options={accounts.map((a) => ({ label: `${a.code} · ${a.name}`, value: a.id }))} />
        <Input label="Payment date" type="date" value={date} min={postingDate} onChange={(e) => setDate(e.target.value)} />
      </div>
    </Dialog>
  );
}

/** Byte order mark, so Excel opens the CSV as UTF-8 (Arabic names). */
const BOM = String.fromCharCode(0xfeff);

/** A CSV of bank-paid employees (name, civil ID, bank, IBAN, net) for the salary transfer, plus cash-paid ones. */
function downloadBankList(title: string, lines: PayrollLine[]) {
  const quote = (v: string | number | undefined) => `"${String(v ?? '').replace(/"/g, '""')}"`;
  const rows = [
    ['Employee code', 'Employee', 'Civil ID', 'Paid by', 'Bank', 'IBAN', 'Net pay (KWD)'],
    ...[...lines].sort((a, b) => a.paymentMethod.localeCompare(b.paymentMethod) || a.employeeCode.localeCompare(b.employeeCode))
      .map((l) => [l.employeeCode, l.employeeName, l.civilId, l.paymentMethod === 'BANK' ? 'Bank' : 'Cash', l.bankName, l.iban, toKwdString(l.netPay)]),
  ];
  const blob = new Blob([`${BOM}${rows.map((r) => r.map(quote).join(',')).join('\r\n')}`], { type: 'text/csv;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `${title.replace(/\s+/g, '-')}-bank-list.csv`;
  a.click();
  URL.revokeObjectURL(url);
}
