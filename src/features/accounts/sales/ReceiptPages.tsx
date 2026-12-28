import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';
import { PageHeader } from '@/components/common/PageHeader';
import { Card, CardBody, CardHeader } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { PageLoader } from '@/components/feedback/PageLoader';
import { ErrorState } from '@/components/feedback/ErrorState';
import { useToast } from '@/components/feedback/ToastContext';
import { formatDate, formatDateTime, todayISO } from '@/utils/date';
import { formatKwd, formatMoney, sumFils, type Fils } from '@/lib/money';
import type { PayMethod } from '@/types/accounts';
import { useCancelReceipt, useChart, useCreateReceipt, useCustomers, useOpenInvoices, useReceipt } from '../hooks/useAccounts';
import { useAccountsAccess, useLookups } from '../hooks/useAccountsAccess';
import { Amount, DecimalInput, DocStatus, Kwd } from '../components/Money';
import { CurrencyFields, type CurrencyValue } from '../components/CurrencyFields';
import { isForeign, openBalance, payableDocs } from '../components/fx';
import { ACC, CancelDialog, Field } from '../components/shared';
import { PrintLink } from '../print/PrintLink';

/** Record money received from a customer and match it to their open invoices (BR-SAL-08, BR-ACC-05). */
export function ReceiptFormPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const toast = useToast();
  const create = useCreateReceipt();
  const { data: customers = [] } = useCustomers({ status: 'ACTIVE' });
  const { data: chart = [] } = useChart();

  const [customerId, setCustomerId] = useState(params.get('customer') ?? '');
  const [date, setDate] = useState(todayISO());
  const [method, setMethod] = useState<PayMethod>('BANK');
  const [accountId, setAccountId] = useState('');
  const [amount, setAmount] = useState<Fils>(0);
  const [reference, setReference] = useState('');
  const [notes, setNotes] = useState('');
  const [alloc, setAlloc] = useState<Record<string, Fils>>({});
  const [narr, setNarr] = useState<Record<string, string>>({});
  const [submitted, setSubmitted] = useState(false);
  const preselect = params.get('invoice');
  const [fx, setFx] = useState<CurrencyValue>({ currencyCode: 'KWD', exchangeRate: 1 });
  const code = fx.currencyCode;

  const { data: allOpen = [], isLoading: loadingOpen } = useOpenInvoices(customerId);
  // A foreign receipt settles invoices in its currency only, against their foreign balance.
  const open = useMemo(() => payableDocs(allOpen, code).map((o) => ({ ...o, balance: openBalance(o, code) })), [allOpen, code]);
  const customer = customers.find((c) => c.party.id === customerId)?.party;
  const moneyAccounts = useMemo(
    () => chart.filter((a) => !a.isGroup && a.status === 'ACTIVE' && (method === 'CASH' ? a.isCash : a.isBank)),
    [chart, method]
  );

  useEffect(() => {
    if (!moneyAccounts.some((a) => a.id === accountId)) setAccountId(moneyAccounts[0]?.id ?? '');
  }, [moneyAccounts, accountId]);

  // Arriving from an invoice: receive its balance and match it.
  const [prefilled, setPrefilled] = useState(false);
  useEffect(() => {
    if (prefilled || !preselect) return;
    const source = allOpen.find((o) => o.id === preselect);
    if (!source) return;
    if (isForeign(source) && source.currencyCode !== code) {
      setFx({ currencyCode: source.currencyCode!, exchangeRate: fx.exchangeRate });
      return;
    }
    const inv = open.find((o) => o.id === preselect);
    if (!inv) return;
    setAmount(inv.balance);
    setAlloc({ [inv.id]: inv.balance });
    setPrefilled(true);
  }, [open, allOpen, preselect, prefilled, code, fx.exchangeRate]);

  const allocated = sumFils(Object.values(alloc));
  const onAccount = amount - allocated;

  /** Fills invoices oldest first until the amount runs out. */
  function autoAllocate(total = amount) {
    let left = total;
    const next: Record<string, Fils> = {};
    for (const inv of open) {
      if (left <= 0) break;
      const take = Math.min(left, inv.balance);
      next[inv.id] = take;
      left -= take;
    }
    setAlloc(next);
  }

  const problems = [
    !customerId && 'Choose a customer',
    !accountId && `Choose a ${method === 'CASH' ? 'cash' : 'bank'} account`,
    !(amount > 0) && 'Enter the amount received',
    allocated > amount && `Matched ${formatMoney(allocated, code)} is more than the amount received`,
    ...open.filter((o) => (alloc[o.id] ?? 0) > o.balance).map((o) => `${o.number}: more than its balance`),
  ].filter(Boolean) as string[];

  async function submit() {
    setSubmitted(true);
    if (problems.length) return;
    try {
      const r = await create.mutateAsync({
        customerId, date, method, accountId, amount, currencyCode: code, exchangeRate: fx.exchangeRate,
        reference: reference.trim() || undefined,
        notes: notes.trim() || undefined,
        allocations: Object.entries(alloc).filter(([, v]) => v > 0)
          .map(([documentId, a]) => ({ documentId, amount: a, narration: narr[documentId]?.trim() || undefined })),
      });
      toast.success(`Receipt ${r.number} posted`);
      navigate(`${ACC}/sales/receipts/${r.id}`, { replace: true });
    } catch (err) {
      toast.error('Could not post receipt', err instanceof Error ? err.message : '');
    }
  }

  return (
    <div className="page-container">
      <div><Button variant="ghost" size="sm" leftIcon={<ArrowLeft className="h-4 w-4" />} onClick={() => navigate(-1)}>Back</Button></div>
      <PageHeader title="Record customer receipt" breadcrumbs={[{ label: 'Accounts' }, { label: 'Sales' }, { label: 'Receipts' }]} />
      <Card>
        <CardBody className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <Select label="Customer" required value={customerId} onChange={(e) => { setCustomerId(e.target.value); setAlloc({}); setNarr({}); }}
            options={[{ label: 'Select customer…', value: '' }, ...customers.map((c) => ({ label: `${c.party.code} · ${c.party.name} (${formatKwd(c.balance)})`, value: c.party.id }))]} />
          <Input label="Date" type="date" required value={date} max={todayISO()} onChange={(e) => e.target.value && setDate(e.target.value)} />
          <CurrencyFields value={fx} onChange={(next) => { if (next.currencyCode !== code) setAlloc({}); setFx(next); }} date={date} partyCurrency={customer?.currencyCode} />
          <Select label="Received by" value={method} onChange={(e) => setMethod(e.target.value as PayMethod)}
            options={[{ label: 'Bank (cheque / transfer / K-Net)', value: 'BANK' }, { label: 'Cash', value: 'CASH' }]}
            hint={method === 'CASH' ? 'Numbered in the Cash Receipts series' : 'Numbered in the Bank Receipts series'} />
          <Select label={method === 'CASH' ? 'Cash account' : 'Bank account'} required value={accountId} onChange={(e) => setAccountId(e.target.value)}
            options={moneyAccounts.map((a) => ({ label: `${a.code} · ${a.name}`, value: a.id }))} />
          <div>
            <label htmlFor="rc-amount" className="form-label">Amount received ({code}) <span className="text-danger-500">*</span></label>
            <DecimalInput id="rc-amount" value={amount} onValueChange={setAmount} invalid={submitted && !(amount > 0)} />
          </div>
          <Input label="Reference" value={reference} maxLength={60} onChange={(e) => setReference(e.target.value)} placeholder="Cheque or transfer number" />
        </CardBody>
      </Card>

      <Card>
        <CardHeader title="Match to invoices" subtitle="Marks invoices paid or partially paid. Anything not matched stays on the customer's account."
          action={open.length > 0 && <Button size="sm" variant="outline" onClick={() => autoAllocate()} disabled={!amount}>Match oldest first</Button>} />
        <div className="overflow-x-auto">
          <table className="w-full text-sm min-w-[860px]">
            <thead>
              <tr>
                <th className="table-th">Invoice</th><th className="table-th">Date</th><th className="table-th">Due</th>
                <th className="table-th text-right">Balance</th><th className="table-th">Narration</th><th className="table-th w-44 text-right">Apply</th>
              </tr>
            </thead>
            <tbody>
              {!customerId && <tr><td colSpan={6} className="px-4 py-6 text-center text-surface-400">Choose a customer to see their open invoices</td></tr>}
              {customerId && !loadingOpen && open.length === 0 && <tr><td colSpan={6} className="px-4 py-6 text-center text-surface-400">No open invoices. The receipt will be held on account.</td></tr>}
              {open.map((o) => (
                <tr key={o.id}>
                  <td className="table-td font-medium">{o.number}</td>
                  <td className="table-td">{formatDate(o.date)}</td>
                  <td className={`table-td ${o.daysOverdue ? 'text-danger-600' : ''}`}>{formatDate(o.dueDate)}{o.daysOverdue ? ` (${o.daysOverdue}d overdue)` : ''}</td>
                  <td className="table-td text-right"><Amount value={o.balance} currency={code} /></td>
                  <td className="table-td">
                    <input className="form-input text-sm" value={narr[o.id] ?? ''} maxLength={300} placeholder="Optional"
                      onChange={(e) => setNarr((n) => ({ ...n, [o.id]: e.target.value }))} aria-label={`Narration for ${o.number}`} />
                  </td>
                  <td className="table-td text-right">
                    <DecimalInput value={alloc[o.id] ?? 0} onValueChange={(v) => setAlloc((a) => ({ ...a, [o.id]: v }))} aria-label={`Apply to ${o.number}`} invalid={(alloc[o.id] ?? 0) > o.balance} className="text-sm" />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <CardBody className="flex flex-col items-end gap-1 border-t border-surface-100 text-sm">
          <div className="flex w-full max-w-xs justify-between"><span className="text-surface-500">Matched</span><Amount value={allocated} currency={code} /></div>
          <div className="flex w-full max-w-xs justify-between font-semibold"><span>On account</span><Amount value={onAccount} currency={code} code /></div>
          {code !== 'KWD' && (
            <div className="flex w-full max-w-xs justify-between text-xs text-surface-500"><span>Received in KWD</span><Kwd value={Math.round(amount * fx.exchangeRate)} code /></div>
          )}
        </CardBody>
      </Card>

      <div>
        <label htmlFor="rc-notes" className="form-label">Narration</label>
        <textarea id="rc-notes" rows={2} maxLength={300} className="form-input" value={notes} onChange={(e) => setNotes(e.target.value)} />
      </div>
      {submitted && problems.length > 0 && (
        <ul className="rounded-lg bg-danger-50 px-4 py-3 text-sm text-danger-700">{problems.map((p) => <li key={p}>{p}</li>)}</ul>
      )}
      <div className="flex justify-end gap-2">
        <Button variant="outline" onClick={() => navigate(-1)} disabled={create.isPending}>Cancel</Button>
        <Button onClick={submit} loading={create.isPending}>Post receipt</Button>
      </div>
    </div>
  );
}

export function ReceiptViewPage() {
  const { id = '' } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const toast = useToast();
  const { canManage } = useAccountsAccess();
  const { customerName } = useLookups();
  const { data: r, isLoading, error, refetch } = useReceipt(id);
  const { data: chart = [] } = useChart();
  const cancel = useCancelReceipt();
  const [cancelOpen, setCancelOpen] = useState(false);

  if (isLoading) return <PageLoader />;
  if (error || !r) return <div className="page-container"><ErrorState title="Receipt not found" message={(error as Error | null)?.message} onRetry={refetch} /></div>;
  const allocated = sumFils(r.allocations.map((a) => a.amount));
  const account = chart.find((a) => a.id === r.accountId);

  return (
    <div className="page-container">
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="ghost" size="sm" leftIcon={<ArrowLeft className="h-4 w-4" />} onClick={() => navigate(`${ACC}/sales/receipts`)}>Back</Button>
        <div className="ml-auto flex gap-2">
          <PrintLink path={`/print/accounts/receipt/${r.id}`} />
          {canManage && r.status === 'POSTED' && <Button variant="danger" size="sm" onClick={() => setCancelOpen(true)}>Cancel</Button>}
        </div>
      </div>
      <Card>
        <CardBody className="space-y-5">
          <div className="flex items-start justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-surface-400">{r.method === 'CASH' ? 'Cash receipt' : 'Bank receipt'}</p>
              <h1 className="text-2xl font-bold text-surface-900">{r.number}</h1>
            </div>
            <DocStatus status={r.status} />
          </div>
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            <Field label="Customer"><Link className="text-brand-600 hover:underline" to={`${ACC}/sales/customers/${r.customerId}`}>{customerName(r.customerId)}</Link></Field>
            <Field label="Date">{formatDate(r.date)}</Field>
            <Field label="Into">{account ? `${account.code} · ${account.name}` : ''}</Field>
            <Field label="Reference">{r.reference}</Field>
            {isForeign(r) ? (
              <>
                <Field label="Amount"><Amount value={r.fxTotal ?? 0} currency={r.currencyCode} code /></Field>
                <Field label="Rate">{`${r.exchangeRate} KWD per ${r.currencyCode}`}</Field>
                <Field label="Banked (KWD)"><Kwd value={r.amount + (r.fxGain ?? 0)} code /></Field>
                <Field label="Cleared from receivables"><Kwd value={r.amount} code /></Field>
                {!!r.fxGain && <Field label={r.fxGain > 0 ? 'Exchange gain' : 'Exchange loss'}><Kwd value={Math.abs(r.fxGain)} code /></Field>}
              </>
            ) : (
              <Field label="Amount"><Kwd value={r.amount} code /></Field>
            )}
            <Field label={isForeign(r) ? 'Matched (KWD)' : 'Matched'}><Kwd value={allocated} /></Field>
            <Field label={isForeign(r) ? 'On account (KWD)' : 'On account'}><Kwd value={r.amount - allocated} /></Field>
          </div>
          {r.notes && <Field label="Narration"><span className="whitespace-pre-line">{r.notes}</span></Field>}
        </CardBody>
      </Card>
      <Card>
        <CardHeader title="Matched invoices" />
        <CardBody className="divide-y divide-surface-100 py-0">
          {r.allocations.length === 0 && <p className="py-4 text-sm text-surface-400">Held on account; not matched to an invoice.</p>}
          {r.allocations.map((a) => (
            <Link key={a.documentId} to={`${ACC}/sales/invoices/${a.documentId}`} className="flex justify-between py-2.5 text-sm hover:text-brand-600">
              <span><span className="font-medium">{a.documentNumber}</span>{a.narration && <span className="ml-3 text-surface-500">{a.narration}</span>}</span>
              <Kwd value={a.amount} />
            </Link>
          ))}
        </CardBody>
      </Card>
      <p className="text-xs text-surface-400">Recorded by {r.createdBy} on {formatDateTime(r.createdAt)}</p>
      <CancelDialog open={cancelOpen} onClose={() => setCancelOpen(false)} title={`Cancel ${r.number}?`}
        description="The posting is reversed and the matched invoices become unpaid again (e.g. a bounced cheque)." loading={cancel.isPending}
        onConfirm={async (reason) => {
          try {
            await cancel.mutateAsync({ id: r.id, reason });
            toast.success(`${r.number} cancelled`);
            setCancelOpen(false);
          } catch (err) {
            toast.error('Could not cancel', err instanceof Error ? err.message : '');
          }
        }} />
    </div>
  );
}
