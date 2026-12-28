import { useEffect, useState } from 'react';
import { Plus } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { Dialog } from '@/components/ui/Dialog';
import { Card, CardBody, CardHeader } from '@/components/ui/Card';
import { useToast } from '@/components/feedback/ToastContext';
import { DataTable, type Column } from '@/components/tables/DataTable';
import { formatDate, todayISO } from '@/utils/date';
import type { Currency, Revaluation } from '@/types/accounts';
import { useAccountsAccess } from '../hooks/useAccountsAccess';
import {
  useCancelRevaluation,
  useCurrencies,
  usePostRevaluation,
  usePreviewRevaluation,
  useRates,
  useRevaluations,
  useSaveCurrency,
  useSaveRate,
} from '../hooks/useFx';
import { DocStatus, Kwd } from '../components/Money';
import { CancelDialog } from '../components/shared';

const rateText = (rate?: number) => (rate === undefined ? 'No rate yet' : `${rate} KWD`);

/** Foreign currencies with their exchange rates (KWD for one unit), typed in and kept by date. */
export function CurrenciesTab() {
  const { canSetup } = useAccountsAccess();
  const { data = [], isLoading, error, refetch } = useCurrencies();
  const [editing, setEditing] = useState<{ open: boolean; currency?: Currency }>({ open: false });
  const [rates, setRates] = useState<Currency>();

  const columns: Column<Currency>[] = [
    { key: 'code', header: 'Code', sortable: true, sortValue: (r) => r.code, accessor: (r) => <span className="font-medium text-surface-900">{r.code}</span> },
    { key: 'name', header: 'Currency', accessor: (r) => r.name },
    { key: 'rate', header: 'Latest rate', align: 'right', accessor: (r) => <span className="tabular-nums">{rateText(r.rate)}</span> },
    { key: 'from', header: 'From', accessor: (r) => (r.rateDate ? formatDate(r.rateDate) : '-') },
    { key: 'status', header: 'Status', accessor: (r) => <DocStatus status={r.status} /> },
    { key: 'act', header: '', align: 'right', accessor: (r) => (
      <div className="flex justify-end gap-1.5" onClick={(e) => e.stopPropagation()}>
        <Button size="xs" variant="outline" onClick={() => setRates(r)}>Rates</Button>
        {canSetup && <Button size="xs" variant="ghost" onClick={() => setEditing({ open: true, currency: r })}>Edit</Button>}
      </div>
    ) },
  ];

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader title="Currencies" subtitle="The books are kept in KWD. Documents in these currencies keep their own amounts and the rate they were booked at."
          action={canSetup ? <Button size="sm" leftIcon={<Plus className="h-4 w-4" />} onClick={() => setEditing({ open: true })}>Add currency</Button> : undefined} />
        <CardBody className="p-0">
          <DataTable data={data} columns={columns} keyExtractor={(r) => r.code} loading={isLoading} error={error ? (error as Error).message : null} onRetry={refetch}
            emptyState={{ title: 'No foreign currencies yet', description: 'Add USD, AED or any currency you buy or sell in, with its rate to KWD.' }} />
        </CardBody>
      </Card>
      <RevaluationCard />
      <CurrencyDialog open={editing.open} currency={editing.currency} onClose={() => setEditing({ open: false })} />
      <RatesDialog currency={rates} onClose={() => setRates(undefined)} canEdit={canSetup} />
    </div>
  );
}

function CurrencyDialog({ open, currency, onClose }: { open: boolean; currency?: Currency; onClose: () => void }) {
  const toast = useToast();
  const save = useSaveCurrency();
  const [code, setCode] = useState('');
  const [name, setName] = useState('');
  const [decimals, setDecimals] = useState(2);
  const [status, setStatus] = useState<Currency['status']>('ACTIVE');
  const [rate, setRate] = useState('');
  useEffect(() => {
    if (!open) return;
    setCode(currency?.code ?? '');
    setName(currency?.name ?? '');
    setDecimals(currency?.decimals ?? 2);
    setStatus(currency?.status ?? 'ACTIVE');
    setRate('');
  }, [open, currency]);

  const codeOk = /^[A-Z]{3}$/.test(code) && code !== 'KWD';
  async function submit() {
    try {
      await save.mutateAsync({ code, name: name.trim(), decimals, status, rate: Number(rate) > 0 ? Number(rate) : undefined, rateDate: todayISO() });
      toast.success(currency ? 'Currency updated' : 'Currency added', code);
      onClose();
    } catch (err) {
      toast.error('Could not save currency', err instanceof Error ? err.message : '');
    }
  }

  return (
    <Dialog open={open} onClose={onClose} title={currency ? `Edit ${currency.code}` : 'Add currency'} dismissible={!save.isPending}
      footer={<><Button variant="outline" onClick={onClose} disabled={save.isPending}>Cancel</Button><Button onClick={submit} loading={save.isPending} disabled={!codeOk || !name.trim()}>Save</Button></>}>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Input label="Code" required maxLength={3} placeholder="USD" disabled={!!currency} value={code} onChange={(e) => setCode(e.target.value.toUpperCase())}
          error={code && !codeOk ? 'Three letters, e.g. USD (KWD is the book currency)' : undefined} />
        <Input label="Name" required maxLength={100} placeholder="US Dollar" value={name} onChange={(e) => setName(e.target.value)} />
        <Select label="Decimal places" value={String(decimals)} onChange={(e) => setDecimals(Number(e.target.value))}
          options={[0, 1, 2, 3].map((d) => ({ label: String(d), value: String(d) }))} />
        {currency && <Select label="Status" value={status} onChange={(e) => setStatus(e.target.value as Currency['status'])}
          options={[{ label: 'Active', value: 'ACTIVE' }, { label: 'Inactive', value: 'INACTIVE' }]} />}
        {!currency && <Input label="Rate today (KWD per 1 unit)" inputMode="decimal" placeholder="0.30720" value={rate} onChange={(e) => setRate(e.target.value)}
          hint="Optional; rates can be added any time under Rates" />}
      </div>
    </Dialog>
  );
}

function RatesDialog({ currency, onClose, canEdit }: { currency?: Currency; onClose: () => void; canEdit: boolean }) {
  const toast = useToast();
  const { data = [], isLoading } = useRates(currency?.code ?? '');
  const save = useSaveRate();
  const [date, setDate] = useState(todayISO());
  const [rate, setRate] = useState('');
  useEffect(() => { setDate(todayISO()); setRate(''); }, [currency]);

  async function add() {
    if (!currency) return;
    try {
      await save.mutateAsync({ code: currency.code, date, rate: Number(rate) });
      toast.success('Rate saved', `${currency.code} ${rate} KWD from ${formatDate(date)}`);
      setRate('');
    } catch (err) {
      toast.error('Could not save rate', err instanceof Error ? err.message : '');
    }
  }

  return (
    <Dialog open={!!currency} onClose={onClose} size="lg" title={`${currency?.code ?? ''} exchange rates`}
      description="A document takes the latest rate on or before its date, and can change it. Saved documents keep the rate they were booked at.">
      <div className="space-y-4">
        {canEdit && (
          <div className="flex flex-wrap items-end gap-3">
            <div className="w-44"><Input label="From" type="date" value={date} onChange={(e) => setDate(e.target.value)} /></div>
            <div className="w-48"><Input label="KWD per 1 unit" inputMode="decimal" value={rate} onChange={(e) => setRate(e.target.value)} placeholder="0.30720" /></div>
            <Button onClick={add} loading={save.isPending} disabled={!(Number(rate) > 0) || !date}>Save rate</Button>
          </div>
        )}
        <div className="max-h-80 overflow-y-auto rounded-lg border border-surface-200">
          <table className="w-full text-sm">
            <thead className="bg-surface-50 text-left text-xs text-surface-500"><tr><th className="px-3 py-2">From</th><th className="px-3 py-2 text-right">Rate (KWD)</th><th className="px-3 py-2">By</th></tr></thead>
            <tbody>
              {isLoading ? <tr><td className="px-3 py-3 text-surface-400" colSpan={3}>Loading…</td></tr>
                : data.length === 0 ? <tr><td className="px-3 py-3 text-surface-400" colSpan={3}>No rates yet.</td></tr>
                : data.map((r) => (
                  <tr key={r.date} className="border-t border-surface-100">
                    <td className="px-3 py-2">{formatDate(r.date)}</td>
                    <td className="px-3 py-2 text-right tabular-nums">{r.rate}</td>
                    <td className="px-3 py-2 text-xs text-surface-500">{r.createdBy ?? ''}</td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      </div>
    </Dialog>
  );
}

/** Last day of the month before `iso`'s month (the usual month to revalue). */
function lastMonthEnd(iso: string): string {
  const [y, m] = iso.split('-').map(Number);
  const d = new Date(Date.UTC(y, m - 1, 0));
  return d.toISOString().slice(0, 10);
}

/** Month-end revaluation of open foreign invoices and bills: preview, post (reversed next day), cancel. */
function RevaluationCard() {
  const toast = useToast();
  const { canManage } = useAccountsAccess();
  const { data: runs = [] } = useRevaluations();
  const { data: currencies = [] } = useCurrencies();
  const preview = usePreviewRevaluation();
  const postRun = usePostRevaluation();
  const cancel = useCancelRevaluation();
  const [periodEnd, setPeriodEnd] = useState(lastMonthEnd(todayISO()));
  const [rates, setRates] = useState<Record<string, string>>({});
  const [shown, setShown] = useState<Revaluation>();
  const [cancelling, setCancelling] = useState<Revaluation>();

  const typed = () => Object.fromEntries(Object.entries(rates).filter(([, v]) => Number(v) > 0).map(([k, v]) => [k, Number(v)]));

  async function run(kind: 'preview' | 'post') {
    try {
      const result = kind === 'preview' ? await preview.mutateAsync({ periodEnd, rates: typed() }) : await postRun.mutateAsync({ periodEnd, rates: typed() });
      setShown(result);
      if (kind === 'post') toast.success('Revaluation posted', `${result.number}: reversed on the 1st of next month`);
    } catch (err) {
      setShown(undefined);
      toast.error(kind === 'preview' ? 'Could not preview' : 'Could not post', err instanceof Error ? err.message : '');
    }
  }

  return (
    <Card>
      <CardHeader title="Month-end revaluation" subtitle="Values open foreign invoices and bills at the month-end rate. The unrealised gain or loss is posted on the last day and reversed on the 1st." />
      <CardBody className="space-y-4">
        {canManage && (
          <div className="flex flex-wrap items-end gap-3">
            <div className="w-44"><Input label="Month end" type="date" value={periodEnd} onChange={(e) => { setPeriodEnd(e.target.value); setShown(undefined); }} /></div>
            {currencies.filter((c) => c.status === 'ACTIVE').map((c) => (
              <div key={c.code} className="w-40">
                <Input label={`${c.code} rate`} inputMode="decimal" placeholder="From rate table" value={rates[c.code] ?? ''} onChange={(e) => { setRates((r) => ({ ...r, [c.code]: e.target.value })); setShown(undefined); }} />
              </div>
            ))}
            <Button variant="outline" onClick={() => run('preview')} loading={preview.isPending}>Preview</Button>
            <Button onClick={() => run('post')} loading={postRun.isPending} disabled={!shown || !!shown.id}>Post revaluation</Button>
          </div>
        )}
        {shown && (
          <div className="overflow-x-auto rounded-lg border border-surface-200">
            <table className="w-full text-sm">
              <thead className="bg-surface-50 text-left text-xs text-surface-500">
                <tr><th className="px-3 py-2">Document</th><th className="px-3 py-2">Party</th><th className="px-3 py-2 text-right">Open</th><th className="px-3 py-2 text-right">In books</th><th className="px-3 py-2 text-right">At {shown.periodEnd}</th><th className="px-3 py-2 text-right">Difference</th></tr>
              </thead>
              <tbody>
                {shown.lines.map((l) => (
                  <tr key={l.docId} className="border-t border-surface-100">
                    <td className="px-3 py-2">{l.docNumber} <span className="text-xs text-surface-400">{l.docType === 'SALES_INVOICE' ? 'invoice' : 'bill'}</span></td>
                    <td className="px-3 py-2">{l.partyName}</td>
                    <td className="px-3 py-2 text-right tabular-nums">{(l.fxBalance / 1000).toFixed(2)} {l.currencyCode}</td>
                    <td className="px-3 py-2 text-right"><Kwd value={l.bookBalance} /></td>
                    <td className="px-3 py-2 text-right"><Kwd value={l.revaluedBalance} /> <span className="text-xs text-surface-400">@ {l.closingRate}</span></td>
                    <td className="px-3 py-2 text-right"><Kwd value={l.difference} /></td>
                  </tr>
                ))}
                <tr className="border-t border-surface-200 font-semibold">
                  <td className="px-3 py-2" colSpan={5}>{shown.totalDifference >= 0 ? 'Net unrealised gain' : 'Net unrealised loss'} ({shown.documentCount} document(s))</td>
                  <td className="px-3 py-2 text-right"><Kwd value={shown.totalDifference} /></td>
                </tr>
              </tbody>
            </table>
          </div>
        )}
        {runs.length > 0 && (
          <div className="space-y-1">
            <p className="text-xs font-medium uppercase tracking-wide text-surface-500">Past revaluations</p>
            {runs.map((r) => (
              <div key={r.id} className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-surface-100 px-3 py-2 text-sm">
                <span>{r.number} · {formatDate(r.periodEnd)} · {r.documentCount} document(s)</span>
                <span className="flex items-center gap-3"><Kwd value={r.totalDifference} /><DocStatus status={r.status ?? 'POSTED'} />
                  {canManage && r.status === 'POSTED' && <Button size="xs" variant="ghost" onClick={() => setCancelling(r)}>Cancel</Button>}
                </span>
              </div>
            ))}
          </div>
        )}
      </CardBody>
      <CancelDialog open={!!cancelling} onClose={() => setCancelling(undefined)} loading={cancel.isPending} title="Cancel revaluation"
        description="Both entries (month end and the reversal) are reversed, so the month can be revalued again."
        onConfirm={async (reason) => {
          if (!cancelling?.id) return;
          try { await cancel.mutateAsync({ id: cancelling.id, reason }); toast.success('Revaluation cancelled', cancelling.number); setCancelling(undefined); } catch (err) { toast.error('Could not cancel', err instanceof Error ? err.message : ''); }
        }} />
    </Card>
  );
}
