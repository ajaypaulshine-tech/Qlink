import { useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Plus, Trash2 } from 'lucide-react';
import { PageHeader } from '@/components/common/PageHeader';
import { Card, CardBody, CardHeader } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { PageLoader } from '@/components/feedback/PageLoader';
import { DataTable, type Column } from '@/components/tables/DataTable';
import { ErrorState } from '@/components/feedback/ErrorState';
import { useToast } from '@/components/feedback/ToastContext';
import { formatDate, formatDateTime, todayISO } from '@/utils/date';
import { formatQty, sumFils, valueOf, type Fils, type Qty } from '@/lib/money';
import type { StockAdjustment } from '@/types/accounts';
import { useAdjustment, useAdjustments, useCancelAdjustment, useCreateAdjustment, useItems } from '../hooks/useAccounts';
import { useAccountsAccess } from '../hooks/useAccountsAccess';
import { ArabicText, DecimalInput, DocStatus, Kwd, QtyText } from '../components/Money';
import { ACC, CancelDialog, Field } from '../components/shared';
import { newLineKey } from '../components/lines';

/** List of stock adjustments (shown as a tab on the Inventory page). */
export function AdjustmentList() {
  const navigate = useNavigate();
  const { data = [], isLoading, error, refetch } = useAdjustments();
  const columns: Column<StockAdjustment>[] = [
    { key: 'number', header: 'Adjustment', sortable: true, sortValue: (r) => r.number, accessor: (r) => <span className="font-medium text-surface-900">{r.number}</span> },
    { key: 'date', header: 'Date', sortable: true, sortValue: (r) => r.date, accessor: (r) => formatDate(r.date) },
    { key: 'reason', header: 'Reason', accessor: (r) => r.reason },
    { key: 'lines', header: 'Items', className: 'text-right', headerClassName: 'text-right', accessor: (r) => r.lines.length },
    { key: 'total', header: 'Value change', sortable: true, sortValue: (r) => r.total, className: 'text-right', headerClassName: 'text-right', accessor: (r) => <Kwd value={r.total} /> },
    { key: 'status', header: 'Status', accessor: (r) => <DocStatus status={r.status} /> },
  ];
  return <DataTable data={data} columns={columns} keyExtractor={(r) => r.id} loading={isLoading} error={error ? (error as Error).message : null} onRetry={refetch}
    onRowClick={(r) => navigate(`${ACC}/inventory/adjustments/${r.id}`)}
    emptyState={{ title: 'No stock adjustments yet', description: 'Use an adjustment after a stock count, or for damaged or missing goods.' }} />;
}

interface AdjLine { key: string; itemId: string; counted: Qty | null; unitCost: Fils | null }

/** Record a stock count or write-off: enter the quantity actually on hand and the difference is posted. */
export function AdjustmentFormPage() {
  const navigate = useNavigate();
  const toast = useToast();
  const create = useCreateAdjustment();
  const { data: items = [] } = useItems({ kind: 'STOCK', status: 'ACTIVE' });
  const [date, setDate] = useState(todayISO());
  const [reason, setReason] = useState('');
  const [notes, setNotes] = useState('');
  const [lines, setLines] = useState<AdjLine[]>([{ key: newLineKey(), itemId: '', counted: null, unitCost: null }]);
  const [submitted, setSubmitted] = useState(false);

  const byId = new Map(items.map((i) => [i.id, i]));
  const update = (key: string, patch: Partial<AdjLine>) => setLines((ls) => ls.map((l) => (l.key === key ? { ...l, ...patch } : l)));
  const change = (l: AdjLine) => {
    const item = byId.get(l.itemId);
    return item && l.counted !== null ? l.counted - item.stockQty : 0;
  };
  const lineValue = (l: AdjLine) => {
    const item = byId.get(l.itemId);
    const diff = change(l);
    if (!item || !diff) return 0;
    const cost = diff > 0 ? l.unitCost ?? (item.avgCost || item.purchasePrice) : item.avgCost;
    return diff > 0 ? valueOf(diff, cost) : -valueOf(-diff, cost);
  };
  const net = sumFils(lines.map(lineValue));
  const used = new Set(lines.map((l) => l.itemId));

  const problems = [
    reason.trim().length < 3 && 'Give a reason (e.g. Year-end stock count, Damaged in transit)',
    !lines.some((l) => change(l) !== 0) && 'Enter a counted quantity that differs from the system for at least one item',
    lines.some((l) => l.itemId && l.counted !== null && l.counted < 0) && 'Counted quantity cannot be negative',
  ].filter(Boolean) as string[];

  async function submit() {
    setSubmitted(true);
    if (problems.length) return;
    try {
      const adj = await create.mutateAsync({
        date, reason: reason.trim(), notes: notes.trim() || undefined,
        lines: lines.filter((l) => change(l) !== 0).map((l) => ({ itemId: l.itemId, qty: change(l), unitCost: l.unitCost ?? undefined })),
      });
      toast.success(`Adjustment ${adj.number} posted`);
      navigate(`${ACC}/inventory/adjustments/${adj.id}`, { replace: true });
    } catch (err) {
      toast.error('Could not post adjustment', err instanceof Error ? err.message : '');
    }
  }

  return (
    <div className="page-container">
      <div><Button variant="ghost" size="sm" leftIcon={<ArrowLeft className="h-4 w-4" />} onClick={() => navigate(-1)}>Back</Button></div>
      <PageHeader title="New stock adjustment" subtitle="Enter what is actually on hand; the difference is posted at average cost."
        breadcrumbs={[{ label: 'Accounts' }, { label: 'Inventory' }, { label: 'Adjustment' }]} />
      <Card>
        <CardBody className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <Input label="Date" type="date" required value={date} max={todayISO()} onChange={(e) => e.target.value && setDate(e.target.value)} />
          <Input label="Reason" required value={reason} maxLength={80} onChange={(e) => setReason(e.target.value)} placeholder="Year-end stock count"
            error={submitted && reason.trim().length < 3 ? 'Give a reason' : undefined} className="md:col-span-2" />
        </CardBody>
      </Card>

      <Card>
        <CardHeader title="Items" subtitle="Stock added is valued at the cost you enter (default: average cost). Stock removed leaves at average cost." />
        <div className="overflow-x-auto scrollbar-thin">
          <table className="w-full text-sm min-w-[860px]">
            <thead className="bg-surface-50 text-left text-xs font-semibold uppercase tracking-wider text-surface-500">
              <tr>
                <th className="px-3 py-2.5 min-w-[240px]">Item</th>
                <th className="px-3 py-2.5 text-right">In system</th>
                <th className="px-3 py-2.5 w-32 text-right">Counted</th>
                <th className="px-3 py-2.5 text-right">Difference</th>
                <th className="px-3 py-2.5 w-32 text-right">Cost (additions)</th>
                <th className="px-3 py-2.5 text-right">Value</th>
                <th className="px-3 py-2.5 w-10 text-right" aria-label="Remove" />
              </tr>
            </thead>
            <tbody className="divide-y divide-surface-100">
              {lines.map((l, idx) => {
                const item = byId.get(l.itemId);
                const diff = change(l);
                return (
                  <tr key={l.key} className="align-top">
                    <td className="px-3 py-2">
                      <select className="form-input text-sm" value={l.itemId} aria-label={`Line ${idx + 1} item`}
                        onChange={(e) => update(l.key, { itemId: e.target.value, counted: byId.get(e.target.value)?.stockQty ?? null, unitCost: null })}>
                        <option value="">Select item…</option>
                        {items.filter((i) => i.id === l.itemId || !used.has(i.id)).map((i) => <option key={i.id} value={i.id}>{i.code} · {i.nameEn}</option>)}
                      </select>
                      {item && <ArabicText className="mt-1 block text-xs text-surface-500">{item.nameAr}</ArabicText>}
                    </td>
                    <td className="px-3 py-2.5 text-right">{item ? <QtyText value={item.stockQty} uom={item.uom} /> : '-'}</td>
                    <td className="px-3 py-2 text-right">
                      <DecimalInput kind="qty" value={l.counted ?? 0} onValueChange={(counted) => update(l.key, { counted })} disabled={!item}
                        aria-label={`Line ${idx + 1} counted quantity`} className="text-sm" />
                    </td>
                    <td className={`px-3 py-2.5 text-right font-medium tabular-nums ${diff > 0 ? 'text-success-700' : diff < 0 ? 'text-danger-600' : 'text-surface-400'}`}>
                      {diff > 0 ? '+' : ''}{formatQty(diff)}
                    </td>
                    <td className="px-3 py-2 text-right">
                      {diff > 0 ? (
                        <DecimalInput value={l.unitCost ?? (item?.avgCost || item?.purchasePrice || 0)} onValueChange={(unitCost) => update(l.key, { unitCost })}
                          aria-label={`Line ${idx + 1} unit cost`} className="text-sm" />
                      ) : <p className="pt-2 text-right text-xs text-surface-400">{item ? 'Average cost' : '-'}</p>}
                    </td>
                    <td className="px-3 py-2.5 text-right"><Kwd value={lineValue(l)} /></td>
                    <td className="px-2 py-2 text-right">
                      <button type="button" onClick={() => setLines((ls) => ls.filter((x) => x.key !== l.key))} disabled={lines.length === 1}
                        className="p-1.5 rounded-lg text-surface-400 hover:text-danger-600 hover:bg-danger-50 disabled:opacity-30" aria-label={`Remove line ${idx + 1}`}>
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
            <tfoot className="bg-surface-50 font-semibold">
              <tr><td colSpan={5} className="px-3 py-2.5 text-right text-surface-600">Net change in stock value</td><td className="px-3 py-2.5 text-right"><Kwd value={net} code /></td><td /></tr>
            </tfoot>
          </table>
        </div>
        <CardBody>
          <Button variant="outline" size="sm" leftIcon={<Plus className="h-4 w-4" />} onClick={() => setLines((ls) => [...ls, { key: newLineKey(), itemId: '', counted: null, unitCost: null }])}>Add item</Button>
        </CardBody>
      </Card>

      <div>
        <label htmlFor="adj-notes" className="form-label">Notes</label>
        <textarea id="adj-notes" rows={2} maxLength={300} className="form-input" value={notes} onChange={(e) => setNotes(e.target.value)} />
      </div>
      {submitted && problems.length > 0 && <ul className="rounded-lg bg-danger-50 px-4 py-3 text-sm text-danger-700">{problems.map((p) => <li key={p}>{p}</li>)}</ul>}
      <div className="flex justify-end gap-2">
        <Button variant="outline" onClick={() => navigate(-1)} disabled={create.isPending}>Cancel</Button>
        <Button onClick={submit} loading={create.isPending}>Post adjustment</Button>
      </div>
    </div>
  );
}

export function AdjustmentViewPage() {
  const { id = '' } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const toast = useToast();
  const { canManage } = useAccountsAccess();
  const { data: adj, isLoading, error, refetch } = useAdjustment(id);
  const cancel = useCancelAdjustment();
  const [cancelOpen, setCancelOpen] = useState(false);

  if (isLoading) return <PageLoader />;
  if (error || !adj) return <div className="page-container"><ErrorState title="Adjustment not found" message={(error as Error | null)?.message} onRetry={refetch} /></div>;

  return (
    <div className="page-container">
      <div className="flex items-center gap-2">
        <Button variant="ghost" size="sm" leftIcon={<ArrowLeft className="h-4 w-4" />} onClick={() => navigate(`${ACC}/inventory/adjustments`)}>Back</Button>
        {canManage && adj.status === 'POSTED' && <div className="ml-auto"><Button variant="danger" size="sm" onClick={() => setCancelOpen(true)}>Cancel</Button></div>}
      </div>
      <Card>
        <CardBody className="space-y-5">
          <div className="flex items-start justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-surface-400">Stock adjustment</p>
              <h1 className="text-2xl font-bold text-surface-900">{adj.number}</h1>
            </div>
            <DocStatus status={adj.status} />
          </div>
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            <Field label="Date">{formatDate(adj.date)}</Field>
            <Field label="Reason">{adj.reason}</Field>
            <Field label="Value change"><Kwd value={adj.total} code /></Field>
          </div>
          {adj.notes && <p className="text-sm text-surface-600">{adj.notes}</p>}
          {adj.cancelReason && <p className="rounded-lg bg-danger-50 px-3 py-2 text-sm text-danger-700">Cancelled {adj.cancelledAt ? formatDateTime(adj.cancelledAt) : ''}: {adj.cancelReason}</p>}
        </CardBody>
      </Card>
      <Card>
        <div className="overflow-x-auto">
          <table className="w-full text-sm min-w-[640px]">
            <thead className="bg-surface-50 text-left text-xs font-semibold uppercase tracking-wider text-surface-500">
              <tr><th className="px-4 py-2.5">Code</th><th className="px-4 py-2.5">Item</th><th className="px-4 py-2.5 text-right">Change</th><th className="px-4 py-2.5 text-right">Unit cost</th><th className="px-4 py-2.5 text-right">Value</th></tr>
            </thead>
            <tbody className="divide-y divide-surface-100">
              {adj.lines.map((l) => (
                <tr key={l.id} className="cursor-pointer hover:bg-surface-50" onClick={() => navigate(`${ACC}/inventory/items/${l.itemId}`)}>
                  <td className="px-4 py-2.5 font-mono text-xs text-surface-500">{l.itemCode}</td>
                  <td className="px-4 py-2.5">{l.nameEn} <ArabicText className="ml-2 text-xs text-surface-500">{l.nameAr}</ArabicText></td>
                  <td className={`px-4 py-2.5 text-right font-medium ${l.qty > 0 ? 'text-success-700' : 'text-danger-600'}`}>{l.qty > 0 ? '+' : ''}{formatQty(l.qty)} {l.uom}</td>
                  <td className="px-4 py-2.5 text-right"><Kwd value={l.unitCost} /></td>
                  <td className="px-4 py-2.5 text-right"><Kwd value={l.value} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      <p className="text-xs text-surface-400">Posted by {adj.createdBy} on {formatDateTime(adj.createdAt)}</p>
      <CancelDialog open={cancelOpen} onClose={() => setCancelOpen(false)} title={`Cancel ${adj.number}?`}
        description="The stock changes and postings are reversed." loading={cancel.isPending}
        onConfirm={async (reason) => {
          try {
            await cancel.mutateAsync({ id: adj.id, reason });
            toast.success(`${adj.number} cancelled`);
            setCancelOpen(false);
          } catch (err) {
            toast.error('Could not cancel', err instanceof Error ? err.message : '');
          }
        }} />
    </div>
  );
}
