import { useEffect, useMemo, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { Plus } from 'lucide-react';
import { PageHeader } from '@/components/common/PageHeader';
import { Tabs } from '@/components/ui/Tabs';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { Switch } from '@/components/ui/Switch';
import { Dialog } from '@/components/ui/Dialog';
import { Card, CardBody, CardHeader } from '@/components/ui/Card';
import { Skeleton } from '@/components/ui/Skeleton';
import { ErrorState } from '@/components/feedback/ErrorState';
import { useToast } from '@/components/feedback/ToastContext';
import { DataTable, type Column } from '@/components/tables/DataTable';
import { formatDate } from '@/utils/date';
import type { PayProfile, PayProfileInput, PayrollRun, PayrollSettings } from '@/types/accounts';
import { useAccountsAccess } from '../hooks/useAccountsAccess';
import { DecimalInput, DocStatus, Kwd } from '../components/Money';
import { ACC } from '../components/shared';
import { MONTHS, periodLabel } from './period';
import {
  useCreatePayrollRun,
  usePayProfiles,
  usePayrollRuns,
  usePayrollSettings,
  useSavePayProfile,
  useSavePayrollSettings,
} from '../hooks/usePayroll';

const TABS = [
  { id: 'runs', label: 'Payroll runs' },
  { id: 'employees', label: 'Employee salaries' },
  { id: 'settings', label: 'Settings' },
];


/** Payroll: monthly runs worked out from attendance, employees' salaries, and the company's payroll rules. */
export function PayrollPage() {
  const { tab = 'runs' } = useParams<{ tab?: string }>();
  const navigate = useNavigate();
  const { canManage } = useAccountsAccess();
  const [newRun, setNewRun] = useState(false);
  const [editing, setEditing] = useState<PayProfile>();

  return (
    <div className="page-container">
      <PageHeader
        title="Payroll"
        subtitle="Salaries from attendance, with overtime, PIFSS and end-of-service indemnity, posted to the books"
        breadcrumbs={[{ label: 'Accounts' }, { label: 'Payroll' }]}
        action={tab === 'runs' && canManage ? <Button leftIcon={<Plus className="h-4 w-4" />} onClick={() => setNewRun(true)}>Run payroll</Button> : null}
      />
      <Tabs tabs={TABS} activeTab={tab} onChange={(t) => navigate(`${ACC}/payroll/${t}`, { replace: true })} />
      {tab === 'runs' && <RunList />}
      {tab === 'employees' && <ProfileList onEdit={canManage ? setEditing : undefined} />}
      {tab === 'settings' && <SettingsForm />}
      <NewRunDialog open={newRun} onClose={() => setNewRun(false)} />
      <ProfileDialog profile={editing} onClose={() => setEditing(undefined)} />
    </div>
  );
}

// ── Runs ─────────────────────────────────────────────────────────────────────

function RunList() {
  const navigate = useNavigate();
  const { data = [], isLoading, error, refetch } = usePayrollRuns();
  const columns: Column<PayrollRun>[] = [
    { key: 'period', header: 'Month', sortable: true, sortValue: (r) => r.periodStart, accessor: (r) => <span className="font-medium text-surface-900">{periodLabel(r.periodStart)}</span> },
    { key: 'number', header: 'Number', accessor: (r) => r.number ?? '-' },
    { key: 'scope', header: 'Paid for', accessor: (r) => r.subCompanyName ?? 'Whole company' },
    { key: 'count', header: 'Employees', align: 'right', accessor: (r) => r.employeeCount },
    { key: 'gross', header: 'Gross', align: 'right', accessor: (r) => <Kwd value={r.totalGross} /> },
    { key: 'net', header: 'Net pay', align: 'right', accessor: (r) => <Kwd value={r.totalNet} /> },
    { key: 'status', header: 'Status', accessor: (r) => <DocStatus status={r.status} /> },
  ];
  return (
    <DataTable data={data} columns={columns} keyExtractor={(r) => r.id} loading={isLoading} error={error ? (error as Error).message : null} onRetry={refetch}
      onRowClick={(r) => navigate(`${ACC}/payroll/runs/${r.id}`)}
      emptyState={{ title: 'No payroll yet', description: 'Set each employee\'s salary under Employee salaries, then run payroll for a month. Absences and overtime come from attendance.' }} />
  );
}

function NewRunDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const navigate = useNavigate();
  const toast = useToast();
  const create = useCreatePayrollRun();
  const { data: profiles = [] } = usePayProfiles();
  const now = new Date();
  const last = new Date(now.getFullYear(), now.getMonth() - (now.getDate() < 20 ? 1 : 0), 1);
  const [year, setYear] = useState(last.getFullYear());
  const [month, setMonth] = useState(last.getMonth() + 1);
  const [subCompanyId, setSubCompanyId] = useState('');

  useEffect(() => {
    if (open) {
      setYear(last.getFullYear());
      setMonth(last.getMonth() + 1);
      setSubCompanyId('');
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const subs = useMemo(() => {
    const seen = new Map<string, string>();
    profiles.forEach((p) => seen.set(p.subCompanyId, p.subCompanyName));
    return [...seen].map(([value, label]) => ({ value, label }));
  }, [profiles]);
  const years = [now.getFullYear() - 1, now.getFullYear()];

  async function submit() {
    try {
      const detail = await create.mutateAsync({ year, month, subCompanyId: subCompanyId || undefined });
      toast.success('Payroll drafted', `${periodLabel(detail.run.periodStart)}: review it, then post`);
      onClose();
      navigate(`${ACC}/payroll/runs/${detail.run.id}`);
    } catch (err) {
      toast.error('Could not run payroll', err instanceof Error ? err.message : '');
    }
  }

  return (
    <Dialog open={open} onClose={onClose} title="Run payroll" description="Works out every employee's pay for the month from their salary and attendance. Nothing is booked until you post it." dismissible={!create.isPending}
      footer={<><Button variant="outline" onClick={onClose} disabled={create.isPending}>Cancel</Button><Button onClick={submit} loading={create.isPending}>Work out payroll</Button></>}>
      <div className="grid grid-cols-2 gap-4">
        <Select label="Month" value={String(month)} onChange={(e) => setMonth(Number(e.target.value))} options={MONTHS.map((label, i) => ({ label, value: String(i + 1) }))} />
        <Select label="Year" value={String(year)} onChange={(e) => setYear(Number(e.target.value))} options={years.map((y) => ({ label: String(y), value: String(y) }))} />
        {subs.length > 1 && (
          <div className="col-span-2">
            <Select label="Pay" value={subCompanyId} onChange={(e) => setSubCompanyId(e.target.value)} hint="A month is paid once: either for the whole company or per sub company"
              options={[{ label: 'Whole company', value: '' }, ...subs]} />
          </div>
        )}
      </div>
    </Dialog>
  );
}

// ── Employee salaries ────────────────────────────────────────────────────────

function ProfileList({ onEdit }: { onEdit?: (p: PayProfile) => void }) {
  const { data = [], isLoading, error, refetch } = usePayProfiles();
  const allowances = (p: PayProfile) => p.housingAllowance + p.transportAllowance + p.otherAllowance;
  const columns: Column<PayProfile>[] = [
    { key: 'code', header: 'Code', sortable: true, sortValue: (r) => r.employeeCode, accessor: (r) => r.employeeCode },
    { key: 'name', header: 'Employee', sortable: true, sortValue: (r) => r.employeeName, accessor: (r) => <div><p className="font-medium text-surface-900">{r.employeeName}</p><p className="text-xs text-surface-500">{[r.designation, r.department].filter(Boolean).join(' · ')}</p></div> },
    { key: 'basic', header: 'Basic', align: 'right', accessor: (r) => (r.configured ? <Kwd value={r.basicSalary} /> : <span className="text-warning-600">Not set</span>) },
    { key: 'allow', header: 'Allowances', align: 'right', accessor: (r) => <Kwd value={allowances(r)} muted /> },
    { key: 'total', header: 'Monthly', align: 'right', accessor: (r) => <Kwd value={r.basicSalary + allowances(r)} /> },
    { key: 'pifss', header: 'PIFSS', accessor: (r) => (r.pifssCovered ? 'Yes' : '-') },
    { key: 'indemnity', header: 'Indemnity', accessor: (r) => (r.indemnityEligible ? 'Accrued' : '-') },
    { key: 'pay', header: 'Paid by', accessor: (r) => (r.paymentMethod === 'BANK' ? r.bankName || 'Bank' : 'Cash') },
  ];
  return (
    <DataTable data={data} columns={columns} keyExtractor={(r) => r.employeeId} loading={isLoading} error={error ? (error as Error).message : null} onRetry={refetch}
      onRowClick={onEdit}
      emptyState={{ title: 'No active employees', description: 'Employees are added under Time Management > Employees.' }} />
  );
}

const BLANK: PayProfileInput = {
  basicSalary: 0, housingAllowance: 0, transportAllowance: 0, otherAllowance: 0, pifssCovered: false, indemnityEligible: true, paymentMethod: 'BANK',
};

function ProfileDialog({ profile, onClose }: { profile?: PayProfile; onClose: () => void }) {
  const toast = useToast();
  const save = useSavePayProfile();
  const [form, setForm] = useState<PayProfileInput>(BLANK);
  useEffect(() => {
    if (profile) setForm({ ...BLANK, ...profile });
  }, [profile]);
  const set = <K extends keyof PayProfileInput>(key: K, value: PayProfileInput[K]) => setForm((f) => ({ ...f, [key]: value }));
  const money = (key: 'basicSalary' | 'housingAllowance' | 'transportAllowance' | 'otherAllowance', label: string) => (
    <div>
      <label className="form-label">{label}</label>
      <DecimalInput value={form[key]} onValueChange={(v) => set(key, v)} className="form-input text-right" />
    </div>
  );

  async function submit() {
    if (!profile) return;
    try {
      await save.mutateAsync({ employeeId: profile.employeeId, input: form });
      toast.success('Salary saved', profile.employeeName);
      onClose();
    } catch (err) {
      toast.error('Could not save salary', err instanceof Error ? err.message : '');
    }
  }

  return (
    <Dialog open={!!profile} onClose={onClose} size="lg" title={profile ? `Salary: ${profile.employeeName}` : ''} description={profile ? `${profile.employeeCode} · joined ${formatDate(profile.joiningDate)}` : ''} dismissible={!save.isPending}
      footer={<><Button variant="outline" onClick={onClose} disabled={save.isPending}>Cancel</Button><Button onClick={submit} loading={save.isPending}>Save</Button></>}>
      <div className="space-y-5">
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
          {money('basicSalary', 'Basic salary')}
          {money('housingAllowance', 'Housing')}
          {money('transportAllowance', 'Transport')}
          {money('otherAllowance', 'Other allowances')}
        </div>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="space-y-3 rounded-lg border border-surface-200 p-4">
            <Switch checked={form.pifssCovered} onChange={(v) => set('pifssCovered', v)} label="PIFSS applies (Kuwaiti / GCC national)" />
            {form.pifssCovered && (
              <div>
                <label className="form-label">Salary registered with PIFSS</label>
                <DecimalInput value={form.pifssSalary ?? 0} onValueChange={(v) => set('pifssSalary', v || undefined)} className="form-input text-right" />
                <p className="mt-1 text-xs text-surface-500">Leave 0.000 to use basic + allowances</p>
              </div>
            )}
          </div>
          <div className="space-y-3 rounded-lg border border-surface-200 p-4">
            <Switch checked={form.indemnityEligible} onChange={(v) => set('indemnityEligible', v)} label="Accrue end-of-service indemnity" />
            <Input label="Service start" type="date" value={form.serviceStartDate ?? ''} onChange={(e) => set('serviceStartDate', e.target.value || undefined)} hint="Leave empty to use the joining date" />
          </div>
        </div>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Input label="Civil ID" value={form.civilId ?? ''} maxLength={20} onChange={(e) => set('civilId', e.target.value)} />
          <Select label="Paid by" value={form.paymentMethod} onChange={(e) => set('paymentMethod', e.target.value as PayProfileInput['paymentMethod'])}
            options={[{ label: 'Bank transfer', value: 'BANK' }, { label: 'Cash', value: 'CASH' }]} />
          {form.paymentMethod === 'BANK' && (
            <>
              <Input label="Bank" value={form.bankName ?? ''} maxLength={100} onChange={(e) => set('bankName', e.target.value)} placeholder="e.g. NBK" />
              <Input label="IBAN" value={form.iban ?? ''} maxLength={34} onChange={(e) => set('iban', e.target.value.toUpperCase().replace(/\s/g, ''))} placeholder="KW.." />
            </>
          )}
        </div>
      </div>
    </Dialog>
  );
}

// ── Settings ─────────────────────────────────────────────────────────────────

function SettingsForm() {
  const toast = useToast();
  const { canSetup } = useAccountsAccess();
  const { data, isLoading, error, refetch } = usePayrollSettings();
  const save = useSavePayrollSettings();
  const [form, setForm] = useState<PayrollSettings>();
  useEffect(() => {
    if (data) setForm(data);
  }, [data]);

  if (isLoading || !form) return error ? <ErrorState message={(error as Error).message} onRetry={refetch} /> : <Skeleton className="h-64 w-full" />;
  const set = <K extends keyof PayrollSettings>(key: K, value: PayrollSettings[K]) => setForm((f) => (f ? { ...f, [key]: value } : f));
  const num = (key: keyof PayrollSettings, label: string, hint: string, step = '0.01') => (
    <Input label={label} hint={hint} type="number" step={step} min="0" value={String(form[key])} disabled={!canSetup}
      onChange={(e) => set(key, Number(e.target.value) as never)} />
  );

  async function submit() {
    if (!form) return;
    try {
      await save.mutateAsync(form);
      toast.success('Payroll settings saved', 'Drafts use them when recalculated; posted payrolls keep their figures');
    } catch (err) {
      toast.error('Could not save settings', err instanceof Error ? err.message : '');
    }
  }

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader title="Deductions and overtime" subtitle="Defaults follow Kuwait Labour Law 6/2010 (overtime art. 66, rest days and holidays art. 67-68)" />
        <CardBody className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          {num('absenceDivisor', 'Days in a month for absence', 'Monthly pay / this = one unpaid day', '1')}
          {num('otDayDivisor', 'Days in a month for overtime', 'Basic / this / hours = hourly rate', '1')}
          {num('hoursPerDay', 'Working hours a day', 'Normal hours in one day')}
          {num('otRate', 'Overtime rate', '1.25 = 125% of the hourly rate')}
          {num('restDayRate', 'Weekly-off work rate', 'Hours worked on a weekly off')}
          {num('holidayRate', 'Holiday work rate', 'Hours worked on a public holiday')}
          <div className="sm:col-span-3"><Switch checked={form.deductLate} disabled={!canSetup} onChange={(v) => set('deductLate', v)} label="Deduct late arrival and early leaving" /></div>
        </CardBody>
      </Card>
      <Card>
        <CardHeader title="PIFSS" subtitle="Applies to employees marked as PIFSS-covered. Confirm the current rates and ceiling with PIFSS or your accountant." />
        <CardBody className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          {num('pifssEmployeePct', 'Employee share %', 'Deducted from the salary')}
          {num('pifssEmployerPct', 'Employer share %', 'Company cost on top of the salary')}
          <div>
            <label className="form-label">Salary ceiling (KWD)</label>
            <DecimalInput value={form.pifssCeiling} disabled={!canSetup} onValueChange={(v) => set('pifssCeiling', v)} className="form-input text-right" />
            <p className="mt-1 text-xs text-surface-500">PIFSS is charged on salary up to this amount</p>
          </div>
        </CardBody>
      </Card>
      <Card>
        <CardHeader title="End-of-service indemnity" subtitle="Art. 51: 15 days' pay a year for the first 5 years, a month a year after, a day being a month / 26, at most 18 months. Booked monthly as a provision." />
        <CardBody>
          <Switch checked={form.indemnityOnAllowances} disabled={!canSetup} onChange={(v) => set('indemnityOnAllowances', v)} label="Work out indemnity on basic + allowances (off = basic only)" />
        </CardBody>
      </Card>
      {canSetup && <div className="flex justify-end"><Button onClick={submit} loading={save.isPending}>Save settings</Button></div>}
    </div>
  );
}
