import { useEffect, useMemo, useState } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { ArrowDownLeft, ArrowLeftRight, ArrowUpRight, CheckCircle2, Landmark, Plus, Wallet } from 'lucide-react';
import { PageHeader } from '@/components/common/PageHeader';
import { Tabs } from '@/components/ui/Tabs';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { Pagination } from '@/components/ui/Pagination';
import { usePagedRows } from '@/hooks/usePagedRows';
import { Card, CardBody, CardHeader } from '@/components/ui/Card';
import { Dialog } from '@/components/ui/Dialog';
import { Badge } from '@/components/ui/Badge';
import { Skeleton, TableSkeleton } from '@/components/ui/Skeleton';
import { ErrorState } from '@/components/feedback/ErrorState';
import { useToast } from '@/components/feedback/ToastContext';
import { DataTable, type Column } from '@/components/tables/DataTable';
import { codeField, optionalText, requiredText, LIMITS } from '@/lib/validation';
import { formatKwd, sumFils, type Fils } from '@/lib/money';
import { formatDate, todayISO } from '@/utils/date';
import type { Account, Vehicle, Voucher } from '@/types/accounts';
import type { BankLine, MoneyAccountView } from '@/services/accounts';
import {
  useBankAccounts,
  useChart,
  useContra,
  useCreateBankAccount,
  useReconciliation,
  useSetCleared,
  useVouchers,
} from '../hooks/useAccounts';
import { useAccountsAccess, useExpenseTagLookups } from '../hooks/useAccountsAccess';
import { VehicleFormDialog, VehicleList } from './VehiclesTab';
import { DecimalInput, DocStatus, Kwd } from '../components/Money';
import { ACC } from '../components/shared';

const TABS = [
  { id: 'accounts', label: 'Bank & Cash' },
  { id: 'transactions', label: 'Money In / Out' },
  { id: 'transfers', label: 'Transfers' },
  { id: 'reconciliation', label: 'Reconciliation' },
  { id: 'vehicles', label: 'Vehicles' },
];

/** Cash and bank accounts that can take a posting. */
function useMoneyAccounts() {
  const { data: chart = [] } = useChart();
  return useMemo(() => chart.filter((a) => (a.isBank || a.isCash) && !a.isGroup && a.status === 'ACTIVE'), [chart]);
}

const accountLabel = (a?: Account) => (a ? `${a.code} · ${a.name}` : '');

/** Banking: bank and cash balances, money in / out, transfers and bank reconciliation. */
export function BankingPage() {
  const { tab = 'accounts' } = useParams<{ tab?: string }>();
  const navigate = useNavigate();
  const { canManage, canSetup } = useAccountsAccess();
  const [bankDialog, setBankDialog] = useState(false);
  const [transferDialog, setTransferDialog] = useState(false);
  const [vehicleDialog, setVehicleDialog] = useState<{ open: boolean; vehicle?: Vehicle }>({ open: false });

  let action: React.ReactNode = null;
  if (tab === 'accounts' && canSetup) {
    action = <Button leftIcon={<Plus className="h-4 w-4" />} onClick={() => setBankDialog(true)}>Add bank account</Button>;
  } else if (tab === 'transactions' && canManage) {
    action = (
      <div className="flex flex-wrap gap-2">
        <Button variant="outline" leftIcon={<ArrowDownLeft className="h-4 w-4" />} onClick={() => navigate(`${ACC}/banking/transactions/new?kind=in`)}>Money in</Button>
        <Button leftIcon={<ArrowUpRight className="h-4 w-4" />} onClick={() => navigate(`${ACC}/banking/transactions/new?kind=out`)}>Money out</Button>
      </div>
    );
  } else if (tab === 'transfers' && canManage) {
    action = <Button leftIcon={<ArrowLeftRight className="h-4 w-4" />} onClick={() => setTransferDialog(true)}>New transfer</Button>;
  } else if (tab === 'vehicles' && canManage) {
    action = <Button leftIcon={<Plus className="h-4 w-4" />} onClick={() => setVehicleDialog({ open: true })}>Add vehicle</Button>;
  }

  return (
    <div className="page-container">
      <PageHeader
        title="Banking"
        subtitle="Bank and cash balances, money in and out, transfers, reconciliation and vehicles in KWD"
        breadcrumbs={[{ label: 'Accounts' }, { label: 'Banking' }]}
        action={action}
      />
      <Tabs tabs={TABS} activeTab={tab} onChange={(t) => navigate(`${ACC}/banking/${t}`, { replace: true })} />

      {tab === 'accounts' && <AccountCards />}
      {tab === 'transactions' && <MoneyInOutList />}
      {tab === 'transfers' && <TransferList />}
      {tab === 'reconciliation' && <Reconciliation />}
      {tab === 'vehicles' && <VehicleList onEdit={(vehicle) => setVehicleDialog({ open: true, vehicle })} />}

      <BankAccountDialog open={bankDialog} onClose={() => setBankDialog(false)} />
      <TransferDialog open={transferDialog} onClose={() => setTransferDialog(false)} />
      <VehicleFormDialog open={vehicleDialog.open} vehicle={vehicleDialog.vehicle} onClose={() => setVehicleDialog({ open: false })} />
    </div>
  );
}

// ── Bank & Cash ──────────────────────────────────────────────────────────────

function AccountCards() {
  const { data = [], isLoading, error, refetch } = useBankAccounts();
  const total = sumFils(data.map((v) => v.balance));

  if (isLoading) {
    return (
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        {[0, 1, 2].map((i) => (
          <div key={i} className="card p-5 space-y-5">
            <div className="flex items-center gap-3">
              <Skeleton className="h-10 w-10 rounded-xl" />
              <div className="flex-1 space-y-2">
                <Skeleton className="h-3.5 w-1/2" />
                <Skeleton className="h-2.5 w-1/3" />
              </div>
            </div>
            <Skeleton className="h-7 w-2/5" />
            <div className="flex gap-2">
              <Skeleton className="h-8 w-20 rounded-xl" />
              <Skeleton className="h-8 w-24 rounded-xl" />
            </div>
          </div>
        ))}
      </div>
    );
  }
  if (error) return <ErrorState title="Could not load accounts" message={(error as Error).message} onRetry={refetch} />;

  return (
    <div className="space-y-4">
      <Card>
        <CardBody className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-sm text-surface-500">Total in bank and cash ({data.length} {data.length === 1 ? 'account' : 'accounts'})</span>
          <Kwd value={total} code className="text-xl font-bold text-surface-900" />
        </CardBody>
      </Card>
      {data.length === 0 ? (
        <Card><CardBody><p className="text-center text-sm text-surface-400">No bank or cash accounts yet.</p></CardBody></Card>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {data.map((v) => <AccountCard key={v.account.id} view={v} />)}
        </div>
      )}
    </div>
  );
}

function AccountCard({ view }: { view: MoneyAccountView }) {
  const navigate = useNavigate();
  const { account, balance, uncleared, lastReconciledOn } = view;
  const bank = !!account.isBank;
  const details = account.bankDetails;
  const openLedger = () => navigate(`${ACC}/accounting/ledger?account=${account.id}`);

  return (
    <Card className="flex flex-col transition-shadow hover:shadow-soft-md">
      <div
        role="button"
        tabIndex={0}
        onClick={openLedger}
        onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openLedger(); } }}
        className="flex-1 cursor-pointer rounded-t-xl p-5 text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
        aria-label={`Open ledger for ${account.name}`}
      >
        <div className="flex items-start justify-between gap-3">
          <div className="flex min-w-0 items-start gap-3">
            <span className="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
              {bank ? <Landmark className="h-5 w-5" /> : <Wallet className="h-5 w-5" />}
            </span>
            <div className="min-w-0">
              <p className="text-xs font-medium text-surface-400">{account.code}</p>
              <p className="truncate font-semibold text-surface-900">{account.name}</p>
            </div>
          </div>
          <Badge variant={bank ? 'info' : 'surface'}>{bank ? 'Bank' : 'Cash'}</Badge>
        </div>
        {details && (
          <div className="mt-3 space-y-0.5 text-xs text-surface-500">
            <p>{details.bankName}</p>
            <p className="tabular-nums">A/c {details.accountNumber}</p>
            {details.iban && <p className="break-all tabular-nums">IBAN {details.iban}</p>}
          </div>
        )}
        <Kwd value={balance} code className="mt-4 block text-2xl font-bold text-surface-900" />
      </div>
      {bank && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-surface-100 px-5 py-3">
          <span className="text-xs text-surface-500">
            {uncleared} unreconciled · last reconciled {lastReconciledOn ? formatDate(lastReconciledOn) : 'Never'}
          </span>
          <Button size="sm" variant="outline" onClick={() => navigate(`${ACC}/banking/reconciliation?account=${account.id}`)}>Reconcile</Button>
        </div>
      )}
    </Card>
  );
}

const bankSchema = z.object({
  code: codeField('Code'),
  name: requiredText('Account name', { min: 2, max: LIMITS.title }),
  bankName: requiredText('Bank name', { min: 2, max: 80 }),
  accountNumber: requiredText('Account number', { min: 3, max: 40 }),
  iban: optionalText('IBAN', 34),
});
type BankForm = z.infer<typeof bankSchema>;
const BANK_EMPTY: BankForm = { code: '', name: '', bankName: '', accountNumber: '', iban: '' };

function BankAccountDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const toast = useToast();
  const create = useCreateBankAccount();
  const [opening, setOpening] = useState<Fils>(0);
  const { register, handleSubmit, reset, formState: { errors, isSubmitting } } = useForm<BankForm>({
    resolver: zodResolver(bankSchema),
    mode: 'onTouched',
    defaultValues: BANK_EMPTY,
  });

  useEffect(() => {
    if (!open) return;
    reset(BANK_EMPTY);
    setOpening(0);
  }, [open, reset]);

  async function onSubmit(data: BankForm) {
    try {
      const a = await create.mutateAsync({ ...data, iban: data.iban || undefined, openingBalance: opening });
      toast.success('Bank account added', `${a.code} · ${a.name}`);
      onClose();
    } catch (err) {
      toast.error('Could not add bank account', err instanceof Error ? err.message : '');
    }
  }

  return (
    <Dialog open={open} onClose={onClose} title="Add bank account" description="Creates a ledger account under the bank group." size="lg" dismissible={!isSubmitting}
      footer={<><Button variant="outline" onClick={onClose} disabled={isSubmitting}>Cancel</Button><Button form="bank-form" type="submit" loading={isSubmitting}>Save</Button></>}>
      <form id="bank-form" noValidate onSubmit={handleSubmit(onSubmit)} className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Input label="Code" required error={errors.code?.message} {...register('code')} placeholder="1130" />
        <Input label="Account name" required error={errors.name?.message} {...register('name')} placeholder="NBK Current Account" />
        <Input label="Bank name" required error={errors.bankName?.message} {...register('bankName')} />
        <Input label="Account number" required error={errors.accountNumber?.message} {...register('accountNumber')} />
        <Input label="IBAN" error={errors.iban?.message} {...register('iban')} placeholder="KW81CBKU0000000000001234560101" />
        <div>
          <label htmlFor="bank-opening" className="form-label">Opening balance (KWD)</label>
          <DecimalInput id="bank-opening" value={opening} onValueChange={setOpening} />
          <p className="mt-1 text-xs text-surface-400">Balance in the account at cut-over.</p>
        </div>
      </form>
    </Dialog>
  );
}

// ── Money In / Out ───────────────────────────────────────────────────────────

function MoneyInOutList() {
  const navigate = useNavigate();
  const { data: chart = [] } = useChart();
  const { data = [], isLoading, error, refetch } = useVouchers();
  const rows = useMemo(() => data.filter((v) => v.kind === 'MONEY_IN' || v.kind === 'MONEY_OUT'), [data]);
  const name = (id?: string) => chart.find((a) => a.id === id)?.name ?? '';
  const { tagText, employees, vehicles } = useExpenseTagLookups();
  // The employee and vehicle sit on the other account's line (the expense), not on the bank line.
  const expenseLine = (r: Voucher) => r.lines.find((l) => l.accountId === r.counterAccountId);
  const spentFor = (r: Voucher) => tagText(expenseLine(r));
  const spentForCell = (r: Voucher) => {
    const l = expenseLine(r);
    const vehicle = vehicles.find((v) => v.id === l?.vehicleId)?.code;
    const employee = employees.find((e) => e.id === l?.employeeId)?.name;
    if (!vehicle && !employee) return <span className="text-surface-400">-</span>;
    return (
      <div className="max-w-[12rem] leading-tight">
        {vehicle && <p className="truncate font-medium text-surface-800">{vehicle}</p>}
        {employee && <p className={vehicle ? 'truncate text-xs text-surface-500' : 'truncate'}>{employee}</p>}
      </div>
    );
  };

  const columns: Column<Voucher>[] = [
    { key: 'number', header: 'Number', sortable: true, sortValue: (r) => r.number, accessor: (r) => <span className="font-medium text-surface-900">{r.number}</span> },
    { key: 'date', header: 'Date', sortable: true, sortValue: (r) => r.date, accessor: (r) => formatDate(r.date) },
    { key: 'account', header: 'Account', sortable: true, sortValue: (r) => name(r.accountId), accessor: (r) => name(r.accountId) },
    { key: 'other', header: 'Other account', sortable: true, sortValue: (r) => name(r.counterAccountId), accessor: (r) => name(r.counterAccountId) },
    { key: 'narration', header: 'Narration', accessor: (r) => <span className="line-clamp-1 max-w-xs">{r.narration}</span> },
    { key: 'for', header: 'Spent for', sortable: true, sortValue: (r) => spentFor(r), accessor: spentForCell },
    { key: 'in', header: 'In', sortable: true, sortValue: (r) => (r.kind === 'MONEY_IN' ? r.total : 0), className: 'text-right', headerClassName: 'text-right', accessor: (r) => (r.kind === 'MONEY_IN' ? <Kwd value={r.total} /> : '') },
    { key: 'out', header: 'Out', sortable: true, sortValue: (r) => (r.kind === 'MONEY_OUT' ? r.total : 0), className: 'text-right', headerClassName: 'text-right', accessor: (r) => (r.kind === 'MONEY_OUT' ? <Kwd value={r.total} /> : '') },
    { key: 'status', header: 'Status', accessor: (r) => <DocStatus status={r.status} /> },
  ];
  return <DataTable data={rows} columns={columns} keyExtractor={(r) => r.id} loading={isLoading} error={error ? (error as Error).message : null} onRetry={refetch}
    onRowClick={(r) => navigate(`${ACC}/banking/vouchers/${r.id}`)}
    emptyState={{ title: 'No money in or out yet', description: 'Record bank charges, owner funds, rent and other items that are not customer receipts or vendor payments.' }} />;
}

// ── Transfers ────────────────────────────────────────────────────────────────

function TransferList() {
  const navigate = useNavigate();
  const { data: chart = [] } = useChart();
  const { data = [], isLoading, error, refetch } = useVouchers({ kind: 'CONTRA' });
  const name = (id?: string) => chart.find((a) => a.id === id)?.name ?? '';

  const columns: Column<Voucher>[] = [
    { key: 'number', header: 'Number', sortable: true, sortValue: (r) => r.number, accessor: (r) => <span className="font-medium text-surface-900">{r.number}</span> },
    { key: 'date', header: 'Date', sortable: true, sortValue: (r) => r.date, accessor: (r) => formatDate(r.date) },
    { key: 'from', header: 'From', sortable: true, sortValue: (r) => name(r.accountId), accessor: (r) => name(r.accountId) },
    { key: 'to', header: 'To', sortable: true, sortValue: (r) => name(r.counterAccountId), accessor: (r) => name(r.counterAccountId) },
    { key: 'amount', header: 'Amount', sortable: true, sortValue: (r) => r.total, className: 'text-right', headerClassName: 'text-right', accessor: (r) => <Kwd value={r.total} /> },
    { key: 'status', header: 'Status', accessor: (r) => <DocStatus status={r.status} /> },
  ];
  return <DataTable data={data} columns={columns} keyExtractor={(r) => r.id} loading={isLoading} error={error ? (error as Error).message : null} onRetry={refetch}
    onRowClick={(r) => navigate(`${ACC}/banking/vouchers/${r.id}`)}
    emptyState={{ title: 'No transfers yet', description: 'Record cash deposits, withdrawals and moves between bank accounts.' }} />;
}

function TransferDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const toast = useToast();
  const contra = useContra();
  const accounts = useMoneyAccounts();
  const [date, setDate] = useState(todayISO());
  const [fromId, setFromId] = useState('');
  const [toId, setToId] = useState('');
  const [amount, setAmount] = useState<Fils>(0);
  const [reference, setReference] = useState('');
  const [narration, setNarration] = useState('');
  const [submitted, setSubmitted] = useState(false);

  useEffect(() => {
    if (!open) return;
    setDate(todayISO());
    setFromId('');
    setToId('');
    setAmount(0);
    setReference('');
    setNarration('');
    setSubmitted(false);
  }, [open]);

  const problems = [
    !fromId && 'Choose the account the money leaves',
    !toId && 'Choose the account the money goes to',
    fromId && fromId === toId && 'Choose two different accounts',
    !(amount > 0) && 'Enter the amount',
  ].filter(Boolean) as string[];

  async function submit() {
    setSubmitted(true);
    if (problems.length) return;
    try {
      const v = await contra.mutateAsync({
        date, fromAccountId: fromId, toAccountId: toId, amount,
        reference: reference.trim() || undefined,
        narration: narration.trim() || undefined,
      });
      toast.success(`Transfer ${v.number} posted`, formatKwd(v.total, { code: true }));
      onClose();
    } catch (err) {
      toast.error('Could not post transfer', err instanceof Error ? err.message : '');
    }
  }

  const options = [{ label: 'Select account…', value: '' }, ...accounts.map((a) => ({ label: accountLabel(a), value: a.id }))];

  return (
    <Dialog open={open} onClose={onClose} title="New transfer" description="Move money between cash and bank accounts (deposit, withdrawal or bank to bank)." size="lg" dismissible={!contra.isPending}
      footer={<><Button variant="outline" onClick={onClose} disabled={contra.isPending}>Cancel</Button><Button onClick={submit} loading={contra.isPending}>Post transfer</Button></>}>
      <form noValidate onSubmit={(e) => { e.preventDefault(); submit(); }} className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Input label="Date" type="date" required value={date} max={todayISO()} onChange={(e) => e.target.value && setDate(e.target.value)} />
        <div>
          <label htmlFor="tr-amount" className="form-label">Amount (KWD) <span className="text-danger-500">*</span></label>
          <DecimalInput id="tr-amount" value={amount} onValueChange={setAmount} invalid={submitted && !(amount > 0)} />
        </div>
        <Select id="tr-from" label="From" required value={fromId} onChange={(e) => setFromId(e.target.value)} options={options} />
        <Select id="tr-to" label="To" required value={toId} onChange={(e) => setToId(e.target.value)} options={options} />
        <Input label="Reference" value={reference} maxLength={60} onChange={(e) => setReference(e.target.value)} placeholder="Deposit slip or cheque number" />
        <Input label="Narration" value={narration} maxLength={200} onChange={(e) => setNarration(e.target.value)} placeholder="Optional" />
        {submitted && problems.length > 0 && (
          <ul className="rounded-lg bg-danger-50 px-4 py-3 text-sm text-danger-700 sm:col-span-2">{problems.map((p) => <li key={p}>{p}</li>)}</ul>
        )}
      </form>
    </Dialog>
  );
}

// ── Reconciliation ───────────────────────────────────────────────────────────

function Reconciliation() {
  const toast = useToast();
  const [params] = useSearchParams();
  const accounts = useMoneyAccounts();
  const banks = useMemo(() => accounts.filter((a) => a.isBank), [accounts]);
  const [accountId, setAccountId] = useState(params.get('account') ?? '');
  const [statementDate, setStatementDate] = useState(todayISO());
  const [statementBalance, setStatementBalance] = useState<Fils>(0);
  const setCleared = useSetCleared();

  useEffect(() => {
    if (banks.length && !banks.some((a) => a.id === accountId)) setAccountId(banks[0].id);
  }, [banks, accountId]);

  const { data, isLoading, error, refetch } = useReconciliation(accountId, statementDate);
  const lines = data?.lines ?? [];
  const difference = statementBalance - (data?.clearedBalance ?? 0);

  async function mark(entryIds: string[], checked: boolean) {
    if (!entryIds.length) return;
    try {
      await setCleared.mutateAsync({ accountId, entryIds, clearedOn: checked ? statementDate : null });
    } catch (err) {
      toast.error('Could not update reconciliation', err instanceof Error ? err.message : '');
    }
  }

  const unticked = lines.filter((l) => !l.clearedOn).map((l) => l.entryId);
  const ticked = lines.filter((l) => l.clearedOn && l.docType !== 'OPENING').map((l) => l.entryId);
  // Tick all / untick all still act on every line, not just the page on screen.
  const paged = usePagedRows(lines);

  if (!banks.length) {
    return <Card><CardBody><p className="text-center text-sm text-surface-400">Add a bank account to reconcile it with a statement.</p></CardBody></Card>;
  }

  return (
    <div className="space-y-4">
      <Card>
        <CardBody className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <Select id="rec-account" label="Bank account" value={accountId} onChange={(e) => setAccountId(e.target.value)}
            options={banks.map((a) => ({ label: accountLabel(a), value: a.id }))} />
          <Input label="Statement date" type="date" value={statementDate} max={todayISO()} onChange={(e) => e.target.value && setStatementDate(e.target.value)} />
          <div>
            <label htmlFor="rec-balance" className="form-label">Statement closing balance (KWD)</label>
            <DecimalInput id="rec-balance" value={statementBalance} onValueChange={setStatementBalance} />
            <p className="mt-1 text-xs text-surface-400">What the bank statement says.</p>
          </div>
        </CardBody>
      </Card>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader title="Statement lines" subtitle="Tick each line that appears on the bank statement up to the statement date."
            action={
              <div className="flex flex-wrap gap-2">
                <Button size="sm" variant="outline" disabled={!unticked.length || setCleared.isPending} onClick={() => mark(unticked, true)}>Tick all</Button>
                <Button size="sm" variant="outline" disabled={!ticked.length || setCleared.isPending} onClick={() => mark(ticked, false)}>Untick all</Button>
              </div>
            } />
          {isLoading ? (
            <TableSkeleton rows={5} columns={5} />
          ) : error ? (
            <CardBody><ErrorState title="Could not load reconciliation" message={(error as Error).message} onRetry={refetch} /></CardBody>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[640px] text-sm">
                <thead>
                  <tr>
                    <th className="w-10 table-th"><span className="sr-only">Cleared</span></th>
                    <th className="table-th">Date</th><th className="table-th">Number</th><th className="table-th">Narration</th>
                    <th className="table-th text-right">Money in</th><th className="table-th text-right">Money out</th>
                  </tr>
                </thead>
                <tbody>
                  {lines.length === 0 && <tr><td colSpan={6} className="px-4 py-6 text-center text-surface-400">Nothing to reconcile up to {formatDate(statementDate)}</td></tr>}
                  {paged.pageRows.map((l) => <ReconLine key={l.entryId} line={l} disabled={setCleared.isPending || l.docType === 'OPENING'} onToggle={(checked) => mark([l.entryId], checked)} />)}
                </tbody>
              </table>
              <Pagination {...paged.pagination} />
            </div>
          )}
        </Card>

        <Card className="h-fit">
          <CardHeader title="Summary" subtitle={data ? `${accountLabel(data.account)} at ${formatDate(statementDate)}` : undefined} />
          <CardBody className="space-y-2 text-sm">
            <div className="flex justify-between"><span className="text-surface-500">Book balance</span><Kwd value={data?.bookBalance ?? 0} /></div>
            <div className="flex justify-between"><span className="text-surface-500">Cleared balance</span><Kwd value={data?.clearedBalance ?? 0} /></div>
            <div className="flex justify-between"><span className="text-surface-500">Statement balance</span><Kwd value={statementBalance} /></div>
            <div className="flex justify-between border-t border-surface-100 pt-2 font-semibold"><span>Difference</span><Kwd value={difference} code /></div>
            <div className="pt-2">
              {statementBalance === 0 && difference !== 0 ? (
                <p className="rounded-lg bg-surface-50 px-3 py-2 text-xs text-surface-600">
                  Enter the closing balance shown on the bank statement for {formatDate(statementDate)}.
                </p>
              ) : difference === 0 ? (
                <Badge variant="success" size="md"><CheckCircle2 className="h-3.5 w-3.5" /> Reconciled</Badge>
              ) : (
                <p className="rounded-lg bg-warning-50 px-3 py-2 text-xs text-warning-700">
                  Statement and cleared balances differ by {formatKwd(difference, { code: true })}. Tick or untick lines until the difference is zero.
                </p>
              )}
            </div>
          </CardBody>
        </Card>
      </div>
    </div>
  );
}

function ReconLine({ line, disabled, onToggle }: { line: BankLine; disabled: boolean; onToggle: (checked: boolean) => void }) {
  const checked = !!line.clearedOn;
  return (
    <tr className={checked ? 'bg-success-50/40' : undefined}>
      <td className="table-td">
        <input type="checkbox" className="h-4 w-4 rounded border-surface-300" checked={checked} disabled={disabled}
          onChange={(e) => onToggle(e.target.checked)} aria-label={`Cleared ${line.number}`} />
      </td>
      <td className="whitespace-nowrap table-td">{formatDate(line.date)}</td>
      <td className="whitespace-nowrap table-td font-medium">{line.number}</td>
      <td className="table-td text-surface-600">{line.narration}</td>
      <td className="table-td text-right">{line.debit ? <Kwd value={line.debit} /> : ''}</td>
      <td className="table-td text-right">{line.credit ? <Kwd value={line.credit} /> : ''}</td>
    </tr>
  );
}
