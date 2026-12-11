import { Fragment, useEffect, useMemo, useState } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { CheckCircle2, ChevronDown, ChevronRight, Plus, TriangleAlert } from 'lucide-react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { PageHeader } from '@/components/common/PageHeader';
import { Tabs } from '@/components/ui/Tabs';
import { Card, CardBody, CardHeader } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { Switch } from '@/components/ui/Switch';
import { Dialog, ConfirmDialog } from '@/components/ui/Dialog';
import { Skeleton } from '@/components/ui/Skeleton';
import { useToast } from '@/components/feedback/ToastContext';
import { codeField, requiredText } from '@/lib/validation';
import { formatDate, formatDateTime, todayISO } from '@/utils/date';
import { sumFils } from '@/lib/money';
import { resetAccountsState } from '@/services/mock/accounts';
import { queryClient } from '@/lib/queryClient';
import type { Account, AccountType, NumberSeries } from '@/types/accounts';
import {
  useAccountBalances,
  useAccountLedger,
  useAccountsSettings,
  useChart,
  useDeleteAccount,
  useJournalEntries,
  useSaveAccount,
  useSeries,
  useTrialBalance,
  useUpdateAccountsSettings,
  useUpdateSeries,
} from '../hooks/useAccounts';
import { useAccountsAccess } from '../hooks/useAccountsAccess';
import { Kwd } from '../components/Money';
import { ACC } from '../components/shared';
import { JournalVoucherList } from './JournalVoucherPages';
import { DataImportPanel } from '../migration/DataImportPanel';
import { sourcePath } from '../components/paths';

const TABS = [
  { id: 'chart', label: 'Chart of Accounts' },
  { id: 'vouchers', label: 'Journal Vouchers' },
  { id: 'journals', label: 'Journal Register' },
  { id: 'trial-balance', label: 'Trial Balance' },
  { id: 'ledger', label: 'Account Ledger' },
  { id: 'series', label: 'Number Series' },
  { id: 'settings', label: 'Settings' },
  { id: 'import', label: 'Data Import' },
];

const TYPE_LABEL: Record<AccountType, string> = { ASSET: 'Asset', LIABILITY: 'Liability', EQUITY: 'Equity', INCOME: 'Income', EXPENSE: 'Expense' };

export function AccountingPage() {
  const { tab = 'chart' } = useParams<{ tab?: string }>();
  const navigate = useNavigate();
  const { canManage } = useAccountsAccess();
  return (
    <div className="page-container">
      <PageHeader title="Accounting" subtitle="General ledger, chart of accounts and controls" breadcrumbs={[{ label: 'Accounts' }, { label: 'Accounting' }]}
        action={tab === 'vouchers' && canManage && <Button leftIcon={<Plus className="h-4 w-4" />} onClick={() => navigate(`${ACC}/accounting/vouchers/new`)}>New journal</Button>} />
      <Tabs tabs={TABS} activeTab={tab} onChange={(t) => navigate(`${ACC}/accounting/${t}`, { replace: true })} />
      {tab === 'chart' && <ChartTab />}
      {tab === 'vouchers' && <JournalVoucherList />}
      {tab === 'journals' && <JournalsTab />}
      {tab === 'trial-balance' && <TrialBalanceTab />}
      {tab === 'ledger' && <LedgerTab />}
      {tab === 'series' && <SeriesTab />}
      {tab === 'settings' && <SettingsTab />}
      {tab === 'import' && <DataImportPanel />}
    </div>
  );
}

// ── Chart of accounts ────────────────────────────────────────────────────────

function ChartTab() {
  const { canSetup } = useAccountsAccess();
  const toast = useToast();
  const { data: accounts = [], isLoading } = useChart();
  const { data: balances = {} } = useAccountBalances();
  const remove = useDeleteAccount();
  const [dialog, setDialog] = useState<{ open: boolean; account?: Account }>({ open: false });
  const [deleting, setDeleting] = useState<Account | null>(null);
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());

  // Groups show the total of everything beneath them.
  const rolled = useMemo(() => {
    const total = new Map<string, number>();
    const add = (id: string | undefined, v: number) => {
      for (let a = accounts.find((x) => x.id === id); a; a = accounts.find((x) => x.id === a!.parentId)) total.set(a.id, (total.get(a.id) ?? 0) + v);
    };
    for (const a of accounts) if (!a.isGroup) add(a.id, balances[a.id] ?? 0);
    return total;
  }, [accounts, balances]);

  const rows: Array<{ account: Account; depth: number }> = [];
  const walk = (parentId: string | undefined, depth: number) => {
    for (const a of accounts.filter((x) => x.parentId === parentId).sort((x, y) => x.code.localeCompare(y.code))) {
      rows.push({ account: a, depth });
      if (a.isGroup && !collapsed.has(a.id)) walk(a.id, depth + 1);
    }
  };
  walk(undefined, 0);

  // Natural sign: debit-normal for assets/expenses, credit-normal for the rest.
  const shown = (a: Account) => {
    const v = rolled.get(a.id) ?? 0;
    return a.type === 'ASSET' || a.type === 'EXPENSE' ? v : -v;
  };

  if (isLoading) return <Skeleton className="h-96" />;
  return (
    <Card>
      <CardHeader title="Chart of accounts" subtitle="Groups roll up the balances of their sub-accounts. Accounts marked System are used by automatic postings."
        action={canSetup && <Button size="sm" leftIcon={<Plus className="h-4 w-4" />} onClick={() => setDialog({ open: true })}>New account</Button>} />
      <div className="overflow-x-auto">
        <table className="w-full text-sm min-w-[640px]">
          <thead className="bg-surface-50 text-left text-xs font-semibold uppercase tracking-wider text-surface-500">
            <tr><th className="px-4 py-2.5 w-24">Code</th><th className="px-4 py-2.5">Account</th><th className="px-4 py-2.5">Type</th><th className="px-4 py-2.5 text-right">Balance</th><th className="px-4 py-2.5 w-32" /></tr>
          </thead>
          <tbody className="divide-y divide-surface-100">
            {rows.map(({ account: a, depth }) => (
              <tr key={a.id} className={a.isGroup ? 'bg-surface-50/60 font-semibold' : ''}>
                <td className="px-4 py-2 font-mono text-xs">{a.code}</td>
                <td className="px-4 py-2">
                  <div className="flex items-center gap-1.5" style={{ paddingLeft: depth * 18 }}>
                    {a.isGroup ? (
                      <button type="button" aria-label={collapsed.has(a.id) ? `Expand ${a.name}` : `Collapse ${a.name}`} className="text-surface-400"
                        onClick={() => setCollapsed((c) => { const n = new Set(c); if (n.has(a.id)) n.delete(a.id); else n.add(a.id); return n; })}>
                        {collapsed.has(a.id) ? <ChevronRight className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
                      </button>
                    ) : <span className="w-4" />}
                    <span className={a.status === 'INACTIVE' ? 'text-surface-400 line-through' : ''}>{a.name}</span>
                    {a.systemKey && <span className="rounded bg-surface-100 px-1.5 text-2xs font-medium text-surface-500">System</span>}
                    {a.isBank && <span className="rounded bg-info-50 px-1.5 text-2xs font-medium text-info-700">Bank</span>}
                  </div>
                </td>
                <td className="px-4 py-2 text-surface-500">{TYPE_LABEL[a.type]}{a.isGroup ? ' group' : ''}</td>
                <td className="px-4 py-2 text-right"><Kwd value={shown(a)} muted /></td>
                <td className="px-4 py-2 text-right whitespace-nowrap">
                  {canSetup && (
                    <>
                      <Button size="xs" variant="ghost" onClick={() => setDialog({ open: true, account: a })}>Edit</Button>
                      {!a.systemKey && <Button size="xs" variant="ghost" onClick={() => setDeleting(a)}>Delete</Button>}
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <AccountFormDialog open={dialog.open} account={dialog.account} accounts={accounts} onClose={() => setDialog({ open: false })} />
      <ConfirmDialog open={!!deleting} onClose={() => setDeleting(null)} title={`Delete ${deleting?.code} ${deleting?.name}?`}
        description="Only accounts with no postings and no sub-accounts can be deleted." confirmLabel="Delete" loading={remove.isPending}
        onConfirm={async () => {
          try { await remove.mutateAsync(deleting!.id); toast.success('Account deleted'); setDeleting(null); }
          catch (err) { toast.error('Could not delete', err instanceof Error ? err.message : ''); setDeleting(null); }
        }} />
    </Card>
  );
}

const accountSchema = z.object({
  code: codeField('Code', 2, 12),
  name: requiredText('Name', { min: 2, max: 80 }),
  type: z.enum(['ASSET', 'LIABILITY', 'EQUITY', 'INCOME', 'EXPENSE']),
  parentId: z.string().optional(),
  isGroup: z.boolean(),
  isBank: z.boolean(),
  bankName: z.string().trim().max(60).optional(),
  accountNumber: z.string().trim().max(34).optional(),
  iban: z.string().trim().max(34).regex(/^([A-Z]{2}\d{2}[A-Z0-9]{10,30})?$/, 'Enter a valid IBAN (e.g. KW81NBOK...)').optional(),
  status: z.enum(['ACTIVE', 'INACTIVE']),
}).superRefine((v, ctx) => {
  if (v.isBank && !v.bankName) ctx.addIssue({ code: 'custom', path: ['bankName'], message: 'Bank name is required' });
  if (v.isBank && !v.accountNumber) ctx.addIssue({ code: 'custom', path: ['accountNumber'], message: 'Account number is required' });
});
type AccountForm = z.infer<typeof accountSchema>;

function AccountFormDialog({ open, onClose, account, accounts }: { open: boolean; onClose: () => void; account?: Account; accounts: Account[] }) {
  const toast = useToast();
  const save = useSaveAccount();
  const { register, handleSubmit, reset, watch, formState: { errors, isSubmitting } } = useForm<AccountForm>({ resolver: zodResolver(accountSchema), mode: 'onTouched' });
  const type = watch('type');
  const isGroup = watch('isGroup');
  const isBank = watch('isBank');

  useEffect(() => {
    if (!open) return;
    reset(account
      ? { code: account.code, name: account.name, type: account.type, parentId: account.parentId ?? '', isGroup: account.isGroup, isBank: !!account.isBank, bankName: account.bankDetails?.bankName ?? '', accountNumber: account.bankDetails?.accountNumber ?? '', iban: account.bankDetails?.iban ?? '', status: account.status }
      : { code: '', name: '', type: 'EXPENSE', parentId: '', isGroup: false, isBank: false, bankName: '', accountNumber: '', iban: '', status: 'ACTIVE' });
  }, [open, account, reset]);

  const groups = accounts.filter((a) => a.isGroup && a.type === type && a.id !== account?.id);

  async function onSubmit(d: AccountForm) {
    try {
      await save.mutateAsync({
        id: account?.id,
        input: { code: d.code, name: d.name, type: d.type, parentId: d.parentId || undefined, isGroup: d.isGroup, isBank: d.isBank && d.type === 'ASSET' && !d.isGroup,
          bankDetails: d.isBank ? { bankName: d.bankName ?? '', accountNumber: d.accountNumber ?? '', iban: d.iban || undefined } : undefined, status: d.status },
      });
      toast.success(account ? 'Account updated' : 'Account created', `${d.code} ${d.name}`);
      onClose();
    } catch (err) {
      toast.error('Could not save account', err instanceof Error ? err.message : '');
    }
  }

  return (
    <Dialog open={open} onClose={onClose} title={account ? 'Edit account' : 'New account'} size="lg" dismissible={!isSubmitting}
      footer={<><Button variant="outline" onClick={onClose} disabled={isSubmitting}>Cancel</Button><Button form="acc-form" type="submit" loading={isSubmitting}>Save</Button></>}>
      <form id="acc-form" noValidate onSubmit={handleSubmit(onSubmit)} className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Input label="Code" required error={errors.code?.message} {...register('code')} />
        <Input label="Name" required error={errors.name?.message} {...register('name')} />
        <Select label="Type" disabled={!!account?.systemKey} options={Object.entries(TYPE_LABEL).map(([value, label]) => ({ value, label }))} {...register('type')} />
        <Select label="Parent group" options={[{ label: 'Top level', value: '' }, ...groups.map((g) => ({ label: `${g.code} · ${g.name}`, value: g.id }))]} {...register('parentId')} />
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="h-4 w-4" {...register('isGroup')} /> This is a group (holds sub-accounts, no postings)</label>
        {type === 'ASSET' && !isGroup && <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="h-4 w-4" {...register('isBank')} /> Bank account</label>}
        {isBank && type === 'ASSET' && !isGroup && (
          <>
            <Input label="Bank name" required error={errors.bankName?.message} {...register('bankName')} />
            <Input label="Account number" required error={errors.accountNumber?.message} {...register('accountNumber')} />
            <Input label="IBAN" error={errors.iban?.message} {...register('iban')} className="sm:col-span-2" />
          </>
        )}
        {account && <Select label="Status" disabled={!!account.systemKey} options={[{ label: 'Active', value: 'ACTIVE' }, { label: 'Inactive', value: 'INACTIVE' }]} {...register('status')} />}
      </form>
    </Dialog>
  );
}

// ── Journal register ─────────────────────────────────────────────────────────

function JournalsTab() {
  const navigate = useNavigate();
  const [from, setFrom] = useState(`${todayISO().slice(0, 7)}-01`);
  const [to, setTo] = useState(todayISO());
  const [search, setSearch] = useState('');
  const [open, setOpen] = useState<string | null>(null);
  const { data: entries = [], isLoading } = useJournalEntries({ from, to, search: search || undefined });
  const { data: accounts = [] } = useChart();
  const name = (id: string) => { const a = accounts.find((x) => x.id === id); return a ? `${a.code} ${a.name}` : id; };

  return (
    <Card>
      <CardHeader title="Journal register" subtitle="Every posting the system made, newest first. Click an entry to see its lines."
        action={<div className="flex flex-wrap gap-2">
          <Input type="date" value={from} max={to} onChange={(e) => e.target.value && setFrom(e.target.value)} aria-label="From" className="w-40" />
          <Input type="date" value={to} min={from} onChange={(e) => e.target.value && setTo(e.target.value)} aria-label="To" className="w-40" />
          <Input placeholder="Number or narration" value={search} onChange={(e) => setSearch(e.target.value)} aria-label="Search entries" className="w-48" />
        </div>} />
      <div className="overflow-x-auto">
        <table className="w-full text-sm min-w-[720px]">
          <thead className="bg-surface-50 text-left text-xs font-semibold uppercase tracking-wider text-surface-500">
            <tr><th className="px-4 py-2.5">Date</th><th className="px-4 py-2.5">Number</th><th className="px-4 py-2.5">Narration</th><th className="px-4 py-2.5 text-right">Amount</th></tr>
          </thead>
          <tbody className="divide-y divide-surface-100">
            {isLoading && <tr><td colSpan={4} className="p-4"><Skeleton className="h-8" /></td></tr>}
            {!isLoading && entries.length === 0 && <tr><td colSpan={4} className="px-4 py-8 text-center text-surface-400">No postings in this period</td></tr>}
            {entries.map((e) => (
              <Fragment key={e.id}>
                <tr className="cursor-pointer hover:bg-surface-50" onClick={() => setOpen(open === e.id ? null : e.id)}>
                  <td className="px-4 py-2">{formatDate(e.date)}</td>
                  <td className="px-4 py-2 font-medium">{e.number}{e.reversalOf && <span className="ml-2 text-2xs text-danger-600">reversal</span>}</td>
                  <td className="px-4 py-2 text-surface-600">{e.narration}</td>
                  <td className="px-4 py-2 text-right"><Kwd value={sumFils(e.lines.map((l) => l.debit))} /></td>
                </tr>
                {open === e.id && (
                  <tr className="bg-surface-50/60">
                    <td colSpan={4} className="px-4 pb-3 pt-1">
                      <table className="w-full text-xs">
                        <thead className="text-surface-400"><tr><th className="py-1 text-left">Account</th><th className="py-1 text-left">Memo</th><th className="py-1 text-right">Debit</th><th className="py-1 text-right">Credit</th></tr></thead>
                        <tbody>{e.lines.map((l, i) => (
                          <tr key={i}><td className="py-1">{name(l.accountId)}</td><td className="py-1 text-surface-500">{l.memo}</td><td className="py-1 text-right"><Kwd value={l.debit} muted /></td><td className="py-1 text-right"><Kwd value={l.credit} muted /></td></tr>
                        ))}</tbody>
                      </table>
                      <p className="mt-2 text-surface-400">Posted by {e.createdBy}, {formatDateTime(e.createdAt)}
                        {sourcePath(e.docType, e.sourceId) && <> · <button className="text-brand-600 hover:underline" onClick={() => navigate(sourcePath(e.docType, e.sourceId)!)}>Open document</button></>}</p>
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

// ── Trial balance ────────────────────────────────────────────────────────────

function TrialBalanceTab() {
  const [from, setFrom] = useState(`${todayISO().slice(0, 4)}-01-01`);
  const [to, setTo] = useState(todayISO());
  const { data, isLoading } = useTrialBalance({ from, to });
  const balanced = data && data.totalDebit === data.totalCredit;
  return (
    <Card>
      <CardHeader title="Trial balance" subtitle="Income and expenses for the period; balance sheet accounts as at the end date."
        action={<div className="flex gap-2">
          <Input type="date" value={from} max={to} onChange={(e) => e.target.value && setFrom(e.target.value)} aria-label="From" className="w-40" />
          <Input type="date" value={to} min={from} onChange={(e) => e.target.value && setTo(e.target.value)} aria-label="To" className="w-40" />
        </div>} />
      {isLoading || !data ? <CardBody><Skeleton className="h-64" /></CardBody> : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm min-w-[560px]">
            <thead className="bg-surface-50 text-left text-xs font-semibold uppercase tracking-wider text-surface-500">
              <tr><th className="px-4 py-2.5 w-24">Code</th><th className="px-4 py-2.5">Account</th><th className="px-4 py-2.5 text-right">Debit</th><th className="px-4 py-2.5 text-right">Credit</th></tr>
            </thead>
            <tbody className="divide-y divide-surface-100">
              {data.rows.map((r) => (
                <tr key={r.account.id}><td className="px-4 py-2 font-mono text-xs">{r.account.code}</td><td className="px-4 py-2">{r.account.name}</td>
                  <td className="px-4 py-2 text-right"><Kwd value={r.debit} muted /></td><td className="px-4 py-2 text-right"><Kwd value={r.credit} muted /></td></tr>
              ))}
            </tbody>
            <tfoot className="bg-surface-50 font-semibold">
              <tr><td className="px-4 py-2.5" colSpan={2}>
                <span className={`inline-flex items-center gap-1.5 ${balanced ? 'text-success-700' : 'text-danger-600'}`}>
                  {balanced ? <CheckCircle2 className="h-4 w-4" /> : <TriangleAlert className="h-4 w-4" />}{balanced ? 'Balanced' : 'Out of balance'}
                </span>
              </td><td className="px-4 py-2.5 text-right"><Kwd value={data.totalDebit} code /></td><td className="px-4 py-2.5 text-right"><Kwd value={data.totalCredit} code /></td></tr>
            </tfoot>
          </table>
        </div>
      )}
    </Card>
  );
}

// ── Account ledger ───────────────────────────────────────────────────────────

function LedgerTab() {
  const navigate = useNavigate();
  const { data: accounts = [] } = useChart();
  // Other screens link here with ?account=<id> (e.g. a bank account card).
  const [params] = useSearchParams();
  const [accountId, setAccountId] = useState(params.get('account') ?? '');
  const [from, setFrom] = useState(`${todayISO().slice(0, 4)}-01-01`);
  const [to, setTo] = useState(todayISO());
  const { data, isLoading } = useAccountLedger({ accountId, from, to }, !!accountId);
  return (
    <Card>
      <CardHeader title="Account ledger" action={<div className="flex flex-wrap gap-2">
        <div className="w-64"><Select value={accountId} onChange={(e) => setAccountId(e.target.value)} aria-label="Account"
          options={[{ label: 'Choose account…', value: '' }, ...accounts.filter((a) => !a.isGroup).sort((a, b) => a.code.localeCompare(b.code)).map((a) => ({ label: `${a.code} · ${a.name}`, value: a.id }))]} /></div>
        <Input type="date" value={from} max={to} onChange={(e) => e.target.value && setFrom(e.target.value)} aria-label="From" className="w-40" />
        <Input type="date" value={to} min={from} onChange={(e) => e.target.value && setTo(e.target.value)} aria-label="To" className="w-40" />
      </div>} />
      {!accountId ? <CardBody><p className="text-sm text-surface-400">Choose an account to see its postings with a running balance.</p></CardBody> : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm min-w-[720px]">
            <thead className="bg-surface-50 text-left text-xs font-semibold uppercase tracking-wider text-surface-500">
              <tr><th className="px-4 py-2.5">Date</th><th className="px-4 py-2.5">Number</th><th className="px-4 py-2.5">Details</th><th className="px-4 py-2.5 text-right">Debit</th><th className="px-4 py-2.5 text-right">Credit</th><th className="px-4 py-2.5 text-right">Balance</th></tr>
            </thead>
            <tbody className="divide-y divide-surface-100">
              <tr className="bg-surface-50/50"><td className="px-4 py-2" colSpan={5}>Opening balance</td><td className="px-4 py-2 text-right"><Kwd value={data?.opening ?? 0} /></td></tr>
              {isLoading && <tr><td colSpan={6} className="p-4"><Skeleton className="h-8" /></td></tr>}
              {data?.rows.map((r, i) => {
                const p = sourcePath(r.docType, r.sourceId);
                return (
                  <tr key={i} className={p ? 'cursor-pointer hover:bg-surface-50' : ''} onClick={() => p && navigate(p)}>
                    <td className="px-4 py-2">{formatDate(r.date)}</td><td className="px-4 py-2 font-medium">{r.number}</td><td className="px-4 py-2 text-surface-600">{r.narration}</td>
                    <td className="px-4 py-2 text-right"><Kwd value={r.debit} muted /></td><td className="px-4 py-2 text-right"><Kwd value={r.credit} muted /></td><td className="px-4 py-2 text-right font-medium"><Kwd value={r.balance} /></td>
                  </tr>
                );
              })}
            </tbody>
            <tfoot><tr className="bg-surface-50 font-semibold"><td className="px-4 py-2.5" colSpan={5}>Closing balance (debit positive)</td><td className="px-4 py-2.5 text-right"><Kwd value={data?.closing ?? 0} code /></td></tr></tfoot>
          </table>
        </div>
      )}
    </Card>
  );
}

// ── Number series ────────────────────────────────────────────────────────────

function SeriesTab() {
  const { data: series = [], isLoading } = useSeries();
  const { canSetup } = useAccountsAccess();
  if (isLoading) return <Skeleton className="h-64" />;
  return (
    <Card>
      <CardHeader title="Number series" subtitle="Each document type has its own sequence (BR-ACC-04). Numbers are assigned when a document posts, so there are no gaps." />
      <div className="overflow-x-auto">
        <table className="w-full text-sm min-w-[720px]">
          <thead className="bg-surface-50 text-left text-xs font-semibold uppercase tracking-wider text-surface-500">
            <tr><th className="px-4 py-2.5">Series</th><th className="px-4 py-2.5 w-32">Prefix</th><th className="px-4 py-2.5 w-32">Next number</th><th className="px-4 py-2.5 w-24">Digits</th><th className="px-4 py-2.5">Next will be</th><th className="px-4 py-2.5 w-24" /></tr>
          </thead>
          <tbody className="divide-y divide-surface-100">
            {series.map((s) => <SeriesRow key={s.docType} series={s} editable={canSetup} />)}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

function SeriesRow({ series, editable }: { series: NumberSeries; editable: boolean }) {
  const toast = useToast();
  const update = useUpdateSeries();
  const [prefix, setPrefix] = useState(series.prefix);
  const [next, setNext] = useState(series.nextNumber);
  const [padding, setPadding] = useState(series.padding);
  useEffect(() => { setPrefix(series.prefix); setNext(series.nextNumber); setPadding(series.padding); }, [series]);
  const dirty = prefix !== series.prefix || next !== series.nextNumber || padding !== series.padding;
  return (
    <tr>
      <td className="px-4 py-2">{series.label}</td>
      <td className="px-4 py-2"><input className="form-input text-sm" value={prefix} maxLength={10} disabled={!editable} onChange={(e) => setPrefix(e.target.value.toUpperCase())} aria-label={`${series.label} prefix`} /></td>
      <td className="px-4 py-2"><input className="form-input text-sm" type="number" min={1} value={next} disabled={!editable} onChange={(e) => setNext(Number(e.target.value))} aria-label={`${series.label} next number`} /></td>
      <td className="px-4 py-2"><input className="form-input text-sm" type="number" min={1} max={10} value={padding} disabled={!editable} onChange={(e) => setPadding(Number(e.target.value))} aria-label={`${series.label} digits`} /></td>
      <td className="px-4 py-2 font-mono text-xs">{prefix}{String(next || 0).padStart(padding || 1, '0')}</td>
      <td className="px-4 py-2 text-right">
        {editable && dirty && (
          <Button size="xs" loading={update.isPending} onClick={async () => {
            try { await update.mutateAsync({ docType: series.docType, input: { prefix, nextNumber: next, padding } }); toast.success(`${series.label} updated`); }
            catch (err) { toast.error('Could not update series', err instanceof Error ? err.message : ''); }
          }}>Save</Button>
        )}
      </td>
    </tr>
  );
}

// ── Settings ─────────────────────────────────────────────────────────────────

function SettingsTab() {
  const toast = useToast();
  const { canSetup } = useAccountsAccess();
  const { data: settings } = useAccountsSettings();
  const update = useUpdateAccountsSettings();
  const [buckets, setBuckets] = useState('');
  const [lockDate, setLockDate] = useState('');
  const [resetOpen, setResetOpen] = useState(false);
  useEffect(() => {
    if (!settings) return;
    setBuckets(settings.ageingBuckets.join(', '));
    setLockDate(settings.lockDate ?? '');
  }, [settings]);
  if (!settings) return <Skeleton className="h-48" />;

  async function save(patch: Parameters<typeof update.mutateAsync>[0], msg: string) {
    try { await update.mutateAsync(patch); toast.success(msg); }
    catch (err) { toast.error('Could not save', err instanceof Error ? err.message : ''); }
  }

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      <Card>
        <CardHeader title="Stock control" />
        <CardBody className="flex items-center justify-between gap-4">
          <div>
            <p className="text-sm font-medium text-surface-900">Allow negative stock</p>
            <p className="text-xs text-surface-500">Off: an invoice that would take stock below zero is refused.</p>
          </div>
          <Switch checked={settings.allowNegativeStock} disabled={!canSetup} label="Allow negative stock" hideLabel
            onChange={(on) => save({ allowNegativeStock: on }, on ? 'Negative stock allowed' : 'Negative stock blocked')} />
        </CardBody>
      </Card>
      <Card>
        <CardHeader title="Period lock" subtitle="No posting can be dated on or before this date (closed months)." />
        <CardBody className="flex items-end gap-2">
          <Input type="date" label="Locked up to" value={lockDate} max={todayISO()} disabled={!canSetup} onChange={(e) => setLockDate(e.target.value)} />
          {canSetup && <Button onClick={() => save({ lockDate: lockDate || undefined }, lockDate ? `Books locked up to ${formatDate(lockDate)}` : 'Period lock removed')}>Save</Button>}
        </CardBody>
      </Card>
      <Card>
        <CardHeader title="Ageing buckets" subtitle="Days used by the receivable and payable ageing reports." />
        <CardBody className="flex items-end gap-2">
          <Input label="Bucket limits (days)" value={buckets} disabled={!canSetup} onChange={(e) => setBuckets(e.target.value)} hint="e.g. 30, 60, 90 gives 0-30, 31-60, 61-90, 90+" />
          {canSetup && <Button onClick={() => save({ ageingBuckets: buckets.split(',').map((b) => Number(b.trim())).filter((n) => !Number.isNaN(n)) }, 'Ageing buckets saved')}>Save</Button>}
        </CardBody>
      </Card>
      {canSetup && (
        <Card>
          <CardHeader title="Demo data" subtitle="Mock phase only: wipes every document and restores the sample books." />
          <CardBody><Button variant="danger" onClick={() => setResetOpen(true)}>Reset demo books</Button></CardBody>
        </Card>
      )}
      <ConfirmDialog open={resetOpen} onClose={() => setResetOpen(false)} title="Reset the demo books?"
        description="All invoices, receipts, credit notes and other documents are deleted and the sample chart, items and opening balances are restored."
        confirmLabel="Reset"
        onConfirm={() => { resetAccountsState(); void queryClient.invalidateQueries(); setResetOpen(false); toast.success('Demo books restored'); }} />
    </div>
  );
}
