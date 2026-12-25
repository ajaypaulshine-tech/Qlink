import { useEffect, useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { ArrowLeft, Info } from 'lucide-react';
import { PageHeader } from '@/components/common/PageHeader';
import { Card, CardBody } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { Tabs } from '@/components/ui/Tabs';
import { useToast } from '@/components/feedback/ToastContext';
import { formatKwd, type Fils } from '@/lib/money';
import { todayISO } from '@/utils/date';
import type { AccountType } from '@/types/accounts';
import { useAccountBalances, useAttachPicked, useChart, useJobs, useMoneyInOut } from '../hooks/useAccounts';
import { AttachmentPicker } from '../components/Attachments';
import { DecimalInput } from '../components/Money';
import { ExpenseTagFields, type ExpenseTags } from '../components/ExpenseTagFields';
import { ACC } from '../components/shared';

type Kind = 'in' | 'out';

const KIND_TABS = [
  { id: 'in', label: 'Money in' },
  { id: 'out', label: 'Money out' },
];

const TYPE_LABEL: Record<AccountType, string> = {
  ASSET: 'Asset',
  LIABILITY: 'Liability',
  EQUITY: 'Equity',
  INCOME: 'Income',
  EXPENSE: 'Expense',
};

/** Control accounts that move only through their own documents. */
const DOCUMENT_ONLY = ['RECEIVABLES', 'PAYABLES', 'INVENTORY'];

/**
 * Money in or out of a cash or bank account that is not a customer receipt or vendor payment:
 * bank charges, owner funds, rent, refunds and similar.
 */
export function MoneyVoucherFormPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const toast = useToast();
  const save = useMoneyInOut();
  const attach = useAttachPicked();
  const [files, setFiles] = useState<File[]>([]);
  const { data: chart = [] } = useChart();
  const { data: jobs = [] } = useJobs();
  const { data: balances = {} } = useAccountBalances();

  const [kind, setKind] = useState<Kind>(params.get('kind') === 'out' ? 'out' : 'in');
  const [date, setDate] = useState(todayISO());
  const [accountId, setAccountId] = useState('');
  const [counterId, setCounterId] = useState('');
  const [amount, setAmount] = useState<Fils>(0);
  const [narration, setNarration] = useState('');
  const [reference, setReference] = useState('');
  const [jobId, setJobId] = useState('');
  const [tags, setTags] = useState<ExpenseTags>({ employeeId: '', vehicleId: '' });
  const [submitted, setSubmitted] = useState(false);

  const moneyAccounts = useMemo(() => chart.filter((a) => (a.isBank || a.isCash) && !a.isGroup && a.status === 'ACTIVE'), [chart]);
  const counterAccounts = useMemo(
    () =>
      chart
        .filter((a) => a.status === 'ACTIVE' && !a.isGroup && !a.isBank && !a.isCash && !(a.systemKey && DOCUMENT_ONLY.includes(a.systemKey)))
        .sort((a, b) => a.code.localeCompare(b.code)),
    [chart]
  );
  // Employee and vehicle tags feed the expense report, so they are offered on expense accounts only.
  const taggable = chart.find((a) => a.id === counterId)?.type === 'EXPENSE';
  const openJobs = useMemo(() => jobs.filter((j) => j.status === 'OPEN'), [jobs]);

  useEffect(() => {
    if (!moneyAccounts.some((a) => a.id === accountId)) setAccountId(moneyAccounts[0]?.id ?? '');
  }, [moneyAccounts, accountId]);

  const available = balances[accountId] ?? 0;
  const problems = [
    !accountId && 'Choose a cash or bank account',
    !counterId && 'Choose the other account',
    !(amount > 0) && 'Enter the amount',
    narration.trim().length < 3 && 'Describe what the money is for (at least 3 characters)',
  ].filter(Boolean) as string[];

  async function submit() {
    setSubmitted(true);
    if (problems.length) return;
    try {
      const v = await save.mutateAsync({
        kind: kind === 'in' ? 'MONEY_IN' : 'MONEY_OUT',
        date, accountId, counterAccountId: counterId, amount,
        narration: narration.trim(),
        reference: reference.trim() || undefined,
        jobId: jobId || undefined,
        employeeId: (taggable && tags.employeeId) || undefined,
        vehicleId: (taggable && tags.vehicleId) || undefined,
      });
      warnFailed(toast, await attach('vouchers', v.id, files));
      toast.success(`Voucher ${v.number} posted`);
      navigate(`${ACC}/banking/vouchers/${v.id}`, { replace: true });
    } catch (err) {
      toast.error('Could not post voucher', err instanceof Error ? err.message : '');
    }
  }

  return (
    <div className="page-container">
      <div><Button variant="ghost" size="sm" leftIcon={<ArrowLeft className="h-4 w-4" />} onClick={() => navigate(-1)}>Back</Button></div>
      <PageHeader title={kind === 'in' ? 'Record money in' : 'Record money out'} breadcrumbs={[{ label: 'Accounts' }, { label: 'Banking' }, { label: 'Money In / Out' }]} />
      <Tabs variant="pill" tabs={KIND_TABS} activeTab={kind} onChange={(t) => setKind(t as Kind)} />
      <div className="flex items-start gap-2 rounded-lg bg-info-50 px-4 py-3 text-sm text-info-700">
        <Info className="mt-0.5 h-4 w-4 flex-shrink-0" />
        <p>For customer receipts and vendor payments use Sales and Purchases, so invoices and bills are matched.</p>
      </div>
      <Card>
        <CardBody className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Input label="Date" type="date" required value={date} max={todayISO()} onChange={(e) => e.target.value && setDate(e.target.value)} />
          <Select id="mv-account" label={kind === 'in' ? 'Into (cash or bank)' : 'Out of (cash or bank)'} required value={accountId} onChange={(e) => setAccountId(e.target.value)}
            hint={accountId ? `Balance ${formatKwd(available)}` : undefined}
            error={submitted && !accountId ? 'Choose a cash or bank account' : undefined}
            options={moneyAccounts.map((a) => ({ label: `${a.code} · ${a.name}${a.isCash ? ' (Cash)' : ''}`, value: a.id }))} />
          <Select id="mv-counter" label={kind === 'in' ? 'Received for (other account)' : 'Paid for (other account)'} required value={counterId} onChange={(e) => setCounterId(e.target.value)}
            error={submitted && !counterId ? 'Choose the other account' : undefined}
            hint={kind === 'in' ? 'Usually income, a loan received or owner funds' : 'Usually an expense, a loan repaid or owner drawings'}
            options={[{ label: 'Select account…', value: '' }, ...counterAccounts.map((a) => ({ label: `${a.code} · ${a.name} (${TYPE_LABEL[a.type]})`, value: a.id }))]} />
          <div>
            <label htmlFor="mv-amount" className="form-label">Amount (KWD) <span className="text-danger-500">*</span></label>
            <DecimalInput id="mv-amount" value={amount} onValueChange={setAmount} invalid={submitted && !(amount > 0)} />
            {kind === 'out' && accountId && amount > available && <p className="mt-1 text-xs text-warning-700">More than the account balance of {formatKwd(available)}</p>}
          </div>
          <div className="md:col-span-2">
            <Input label="Narration" required value={narration} maxLength={200} onChange={(e) => setNarration(e.target.value)}
              error={submitted && narration.trim().length < 3 ? 'Describe what the money is for' : undefined}
              placeholder={kind === 'in' ? 'e.g. Owner funds introduced' : 'e.g. Bank charges for November'} />
          </div>
          <Input label="Reference" value={reference} maxLength={60} onChange={(e) => setReference(e.target.value)} placeholder="Cheque, transfer or receipt number" />
          <Select id="mv-job" label="Job" value={jobId} onChange={(e) => setJobId(e.target.value)}
            options={[{ label: 'No job', value: '' }, ...openJobs.map((j) => ({ label: `${j.code} · ${j.name}`, value: j.id }))]} />
          {taggable && <ExpenseTagFields value={tags} onChange={setTags} />}
          <div className="md:col-span-2"><AttachmentPicker files={files} onChange={setFiles} /></div>
        </CardBody>
      </Card>
      {submitted && problems.length > 0 && (
        <ul className="rounded-lg bg-danger-50 px-4 py-3 text-sm text-danger-700">{problems.map((p) => <li key={p}>{p}</li>)}</ul>
      )}
      <div className="flex justify-end gap-2">
        <Button variant="outline" onClick={() => navigate(-1)} disabled={save.isPending}>Cancel</Button>
        <Button onClick={submit} loading={save.isPending}>{kind === 'in' ? 'Post money in' : 'Post money out'}</Button>
      </div>
    </div>
  );
}

function warnFailed(toast: ReturnType<typeof useToast>, failed: string[]) {
  if (failed.length) toast.warning('Saved, but some files were not attached', `${failed.join('; ')}. Add them from the detail page.`);
}
