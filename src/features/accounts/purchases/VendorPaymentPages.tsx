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
import { useAccountBalances, useCancelVendorPayment, useChart, useCreateVendorPayment, useOpenBills, useVendorPayment, useVendors } from '../hooks/useAccounts';
import { useAccountsAccess, useLookups } from '../hooks/useAccountsAccess';
import { Amount, DecimalInput, DocStatus, Kwd } from '../components/Money';
import { CurrencyFields, type CurrencyValue } from '../components/CurrencyFields';
import { isForeign, openBalance, payableDocs } from '../components/fx';
import { ACC, CancelDialog, Field } from '../components/shared';
import { PrintLink } from '../print/PrintLink';

/** Pay a vendor from cash or bank and match the payment to their open bills. */
export function VendorPaymentFormPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const toast = useToast();
  const create = useCreateVendorPayment();
  const { data: vendors = [] } = useVendors({ status: 'ACTIVE' });
  const { data: chart = [] } = useChart();
  const { data: balances = {} } = useAccountBalances();

  const [vendorId, setVendorId] = useState(params.get('vendor') ?? '');
  const [date, setDate] = useState(todayISO());
  const [method, setMethod] = useState<PayMethod>('BANK');
  const [accountId, setAccountId] = useState('');
  const [amount, setAmount] = useState<Fils>(0);
  const [reference, setReference] = useState('');
  const [notes, setNotes] = useState('');
  const [alloc, setAlloc] = useState<Record<string, Fils>>({});
  const [narr, setNarr] = useState<Record<string, string>>({});
  const [submitted, setSubmitted] = useState(false);
  const preselect = params.get('bill');

  const [fx, setFx] = useState<CurrencyValue>({ currencyCode: 'KWD', exchangeRate: 1 });
  const code = fx.currencyCode;
  const { data: allOpen = [], isLoading: loadingOpen } = useOpenBills(vendorId);
  // A foreign payment settles bills in its currency only, against their foreign balance.
  const open = useMemo(() => payableDocs(allOpen, code).map((o) => ({ ...o, balance: openBalance(o, code) })), [allOpen, code]);
  const vendor = vendors.find((v) => v.party.id === vendorId)?.party;
  const moneyAccounts = useMemo(
    () => chart.filter((a) => !a.isGroup && a.status === 'ACTIVE' && (method === 'CASH' ? a.isCash : a.isBank)),
    [chart, method]
  );

  useEffect(() => {
    if (!moneyAccounts.some((a) => a.id === accountId)) setAccountId(moneyAccounts[0]?.id ?? '');
  }, [moneyAccounts, accountId]);

  // Arriving from a bill: pay its balance and match it.
  const [prefilled, setPrefilled] = useState(false);
  useEffect(() => {
    if (prefilled || !preselect) return;
    const source = allOpen.find((o) => o.id === preselect);
    if (!source) return;
    if (isForeign(source) && source.currencyCode !== code) {
      setFx({ currencyCode: source.currencyCode!, exchangeRate: fx.exchangeRate });
      return;
    }
    const bill = open.find((o) => o.id === preselect);
    if (!bill) return;
    setAmount(bill.balance);
    setAlloc({ [bill.id]: bill.balance });
    setPrefilled(true);
  }, [open, allOpen, preselect, prefilled, code, fx.exchangeRate]);

  const allocated = sumFils(Object.values(alloc));
  const advance = amount - allocated;
  const available = balances[accountId] ?? 0;

  /** Fills bills oldest first until the amount runs out. */
  function autoAllocate() {
    let left = amount;
    const next: Record<string, Fils> = {};
    for (const bill of open) {
      if (left <= 0) break;
      const take = Math.min(left, bill.balance);
      next[bill.id] = take;
      left -= take;
    }
    setAlloc(next);
  }

  const problems = [
    !vendorId && 'Choose a vendor',
    !accountId && `Choose a ${method === 'CASH' ? 'cash' : 'bank'} account`,
    !(amount > 0) && 'Enter the amount paid',
    allocated > amount && `Matched ${formatMoney(allocated, code)} is more than the amount paid`,
    ...open.filter((o) => (alloc[o.id] ?? 0) > o.balance).map((o) => `${o.number}: more than its balance`),
  ].filter(Boolean) as string[];

  async function submit() {
    setSubmitted(true);
    if (problems.length) return;
    try {
      const p = await create.mutateAsync({
        vendorId, date, method, accountId, amount, currencyCode: code, exchangeRate: fx.exchangeRate,
        reference: reference.trim() || undefined,
        notes: notes.trim() || undefined,
        allocations: Object.entries(alloc).filter(([, v]) => v > 0)
          .map(([documentId, a]) => ({ documentId, amount: a, narration: narr[documentId]?.trim() || undefined })),
      });
      toast.success(`Payment ${p.number} posted`);
      navigate(`${ACC}/purchases/payments/${p.id}`, { replace: true });
    } catch (err) {
      toast.error('Could not post payment', err instanceof Error ? err.message : '');
    }
  }

  return (
    <div className="page-container">
      <div><Button variant="ghost" size="sm" leftIcon={<ArrowLeft className="h-4 w-4" />} onClick={() => navigate(-1)}>Back</Button></div>
      <PageHeader title="Record vendor payment" breadcrumbs={[{ label: 'Accounts' }, { label: 'Purchases' }, { label: 'Payments' }]} />
      <Card>
        <CardBody className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <Select label="Vendor" required value={vendorId} onChange={(e) => { setVendorId(e.target.value); setAlloc({}); setNarr({}); }}
            options={[{ label: 'Select vendor…', value: '' }, ...vendors.map((v) => ({ label: `${v.party.code} · ${v.party.name} (we owe ${formatKwd(v.balance)})`, value: v.party.id }))]} />
          <Input label="Date" type="date" required value={date} max={todayISO()} onChange={(e) => e.target.value && setDate(e.target.value)} />
          <CurrencyFields value={fx} onChange={(next) => { if (next.currencyCode !== code) setAlloc({}); setFx(next); }} date={date} partyCurrency={vendor?.currencyCode} />
          <Select label="Paid by" value={method} onChange={(e) => setMethod(e.target.value as PayMethod)}
            options={[{ label: 'Bank (cheque / transfer)', value: 'BANK' }, { label: 'Cash', value: 'CASH' }]}
            hint={method === 'CASH' ? 'Numbered in the Cash Payments series' : 'Numbered in the Bank Payments series'} />
          <Select label={method === 'CASH' ? 'Cash account' : 'Bank account'} required value={accountId} onChange={(e) => setAccountId(e.target.value)}
            hint={accountId ? `Balance ${formatKwd(available)}` : undefined}
            options={moneyAccounts.map((a) => ({ label: `${a.code} · ${a.name}`, value: a.id }))} />
          <div>
            <label htmlFor="vp-amount" className="form-label">Amount paid ({code}) <span className="text-danger-500">*</span></label>
            <DecimalInput id="vp-amount" value={amount} onValueChange={setAmount} invalid={submitted && !(amount > 0)} />
            {Math.round(amount * fx.exchangeRate) > available && accountId && <p className="mt-1 text-xs text-warning-700">More than the account balance of {formatKwd(available)}</p>}
          </div>
          <Input label="Reference" value={reference} maxLength={60} onChange={(e) => setReference(e.target.value)} placeholder="Cheque or transfer number" />
        </CardBody>
      </Card>

      <Card>
        <CardHeader title="Match to bills" subtitle="Marks bills paid or partially paid. Anything not matched is an advance to the vendor."
          action={open.length > 0 && <Button size="sm" variant="outline" onClick={autoAllocate} disabled={!amount}>Match oldest first</Button>} />
        <div className="overflow-x-auto">
          <table className="w-full text-sm min-w-[860px]">
            <thead>
              <tr>
                <th className="table-th">Bill</th><th className="table-th">Date</th><th className="table-th">Due</th>
                <th className="table-th text-right">Balance</th><th className="table-th">Narration</th><th className="table-th w-44 text-right">Apply</th>
              </tr>
            </thead>
            <tbody>
              {!vendorId && <tr><td colSpan={6} className="px-4 py-6 text-center text-surface-400">Choose a vendor to see their open bills</td></tr>}
              {vendorId && !loadingOpen && open.length === 0 && <tr><td colSpan={6} className="px-4 py-6 text-center text-surface-400">No open bills. The payment will be held as an advance.</td></tr>}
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
          <div className="flex w-full max-w-xs justify-between font-semibold"><span>Advance</span><Amount value={advance} currency={code} code /></div>
          {code !== 'KWD' && (
            <div className="flex w-full max-w-xs justify-between text-xs text-surface-500"><span>Paid in KWD</span><Kwd value={Math.round(amount * fx.exchangeRate)} code /></div>
          )}
        </CardBody>
      </Card>

      <div>
        <label htmlFor="vp-notes" className="form-label">Narration</label>
        <textarea id="vp-notes" rows={2} maxLength={300} className="form-input" value={notes} onChange={(e) => setNotes(e.target.value)} />
      </div>
      {submitted && problems.length > 0 && (
        <ul className="rounded-lg bg-danger-50 px-4 py-3 text-sm text-danger-700">{problems.map((p) => <li key={p}>{p}</li>)}</ul>
      )}
      <div className="flex justify-end gap-2">
        <Button variant="outline" onClick={() => navigate(-1)} disabled={create.isPending}>Cancel</Button>
        <Button onClick={submit} loading={create.isPending}>Post payment</Button>
      </div>
    </div>
  );
}

export function VendorPaymentViewPage() {
  const { id = '' } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const toast = useToast();
  const { canManage } = useAccountsAccess();
  const { vendorName } = useLookups();
  const { data: p, isLoading, error, refetch } = useVendorPayment(id);
  const { data: chart = [] } = useChart();
  const cancel = useCancelVendorPayment();
  const [cancelOpen, setCancelOpen] = useState(false);

  if (isLoading) return <PageLoader />;
  if (error || !p) return <div className="page-container"><ErrorState title="Payment not found" message={(error as Error | null)?.message} onRetry={refetch} /></div>;
  const allocated = sumFils(p.allocations.map((a) => a.amount));
  const account = chart.find((a) => a.id === p.accountId);

  return (
    <div className="page-container">
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="ghost" size="sm" leftIcon={<ArrowLeft className="h-4 w-4" />} onClick={() => navigate(`${ACC}/purchases/payments`)}>Back</Button>
        <div className="ml-auto flex flex-wrap gap-2">
          <PrintLink path={`/print/accounts/vendor-payment/${p.id}`}>Print voucher</PrintLink>
          {canManage && p.status === 'POSTED' && <Button variant="danger" size="sm" onClick={() => setCancelOpen(true)}>Cancel</Button>}
        </div>
      </div>
      <Card>
        <CardBody className="space-y-5">
          <div className="flex items-start justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-surface-400">{p.method === 'CASH' ? 'Cash payment' : 'Bank payment'}</p>
              <h1 className="text-2xl font-bold text-surface-900">{p.number}</h1>
            </div>
            <DocStatus status={p.status} />
          </div>
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            <Field label="Vendor"><Link className="text-brand-600 hover:underline" to={`${ACC}/purchases/vendors/${p.vendorId}`}>{vendorName(p.vendorId)}</Link></Field>
            <Field label="Date">{formatDate(p.date)}</Field>
            <Field label="From">{account ? `${account.code} · ${account.name}` : ''}</Field>
            <Field label="Reference">{p.reference}</Field>
            {isForeign(p) ? (
              <>
                <Field label="Amount"><Amount value={p.fxTotal ?? 0} currency={p.currencyCode} code /></Field>
                <Field label="Rate">{`${p.exchangeRate} KWD per ${p.currencyCode}`}</Field>
                <Field label="Paid out (KWD)"><Kwd value={p.amount - (p.fxGain ?? 0)} code /></Field>
                <Field label="Cleared from payables"><Kwd value={p.amount} code /></Field>
                {!!p.fxGain && <Field label={p.fxGain > 0 ? 'Exchange gain' : 'Exchange loss'}><Kwd value={Math.abs(p.fxGain)} code /></Field>}
              </>
            ) : (
              <Field label="Amount"><Kwd value={p.amount} code /></Field>
            )}
            <Field label={isForeign(p) ? 'Matched (KWD)' : 'Matched'}><Kwd value={allocated} /></Field>
            <Field label={isForeign(p) ? 'Advance (KWD)' : 'Advance'}><Kwd value={p.amount - allocated} /></Field>
          </div>
          {p.notes && <Field label="Narration"><span className="whitespace-pre-line">{p.notes}</span></Field>}
        </CardBody>
      </Card>
      <Card>
        <CardHeader title="Matched bills" />
        <CardBody className="divide-y divide-surface-100 py-0">
          {p.allocations.length === 0 && <p className="py-4 text-sm text-surface-400">Held as an advance; not matched to a bill.</p>}
          {p.allocations.map((a) => (
            <Link key={a.documentId} to={`${ACC}/purchases/bills/${a.documentId}`} className="flex justify-between py-2.5 text-sm hover:text-brand-600">
              <span><span className="font-medium">{a.documentNumber}</span>{a.narration && <span className="ml-3 text-surface-500">{a.narration}</span>}</span>
              <Kwd value={a.amount} />
            </Link>
          ))}
        </CardBody>
      </Card>
      <p className="text-xs text-surface-400">Recorded by {p.createdBy} on {formatDateTime(p.createdAt)}</p>
      <CancelDialog open={cancelOpen} onClose={() => setCancelOpen(false)} title={`Cancel ${p.number}?`}
        description="The posting is reversed and the matched bills become unpaid again (e.g. a stopped cheque)." loading={cancel.isPending}
        onConfirm={async (reason) => {
          try {
            await cancel.mutateAsync({ id: p.id, reason });
            toast.success(`${p.number} cancelled`);
            setCancelOpen(false);
          } catch (err) {
            toast.error('Could not cancel', err instanceof Error ? err.message : '');
          }
        }} />
    </div>
  );
}
