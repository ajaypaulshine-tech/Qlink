import { useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { ArrowLeft, Plus, Printer, Trash2 } from 'lucide-react';
import { PageHeader } from '@/components/common/PageHeader';
import { Card, CardBody, CardHeader } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { PageLoader } from '@/components/feedback/PageLoader';
import { DataTable, type Column } from '@/components/tables/DataTable';
import { ErrorState } from '@/components/feedback/ErrorState';
import { useToast } from '@/components/feedback/ToastContext';
import { formatDate, formatDateTime, todayISO } from '@/utils/date';
import { formatQty, sumFils, valueOf, type Fils, type Qty } from '@/lib/money';
import type { Item, MaterialIssue } from '@/types/accounts';
import { useCancelMaterialIssue, useChart, useCreateMaterialIssue, useItems, useJobs, useMaterialIssue, useMaterialIssues } from '../hooks/useAccounts';
import { useAccountsAccess } from '../hooks/useAccountsAccess';
import { ArabicText, DecimalInput, DocStatus, Kwd } from '../components/Money';
import { ACC, CancelDialog, Field } from '../components/shared';
import { newLineKey } from '../components/lines';

/** Material issues (a tab on the Inventory page). */
export function MaterialIssueList() {
  const navigate = useNavigate();
  const { data = [], isLoading, error, refetch } = useMaterialIssues();
  const { data: jobs = [] } = useJobs();
  const jobLabel = (id: string) => {
    const j = jobs.find((x) => x.id === id);
    return j ? `${j.code} · ${j.name}` : '';
  };
  const columns: Column<MaterialIssue>[] = [
    { key: 'number', header: 'Issue', sortable: true, sortValue: (r) => r.number, accessor: (r) => <span className="font-medium text-surface-900">{r.number}</span> },
    { key: 'date', header: 'Date', sortable: true, sortValue: (r) => r.date, accessor: (r) => formatDate(r.date) },
    { key: 'job', header: 'Job', sortable: true, sortValue: (r) => jobLabel(r.jobId), accessor: (r) => jobLabel(r.jobId) },
    { key: 'issuedTo', header: 'Issued to', accessor: (r) => r.issuedTo ?? '-' },
    { key: 'lines', header: 'Items', className: 'text-right', headerClassName: 'text-right', accessor: (r) => r.lines.length },
    { key: 'total', header: 'Cost to job', sortable: true, sortValue: (r) => r.total, className: 'text-right', headerClassName: 'text-right', accessor: (r) => <Kwd value={r.total} /> },
    { key: 'status', header: 'Status', accessor: (r) => <DocStatus status={r.status} /> },
  ];
  return <DataTable data={data} columns={columns} keyExtractor={(r) => r.id} loading={isLoading} error={error ? (error as Error).message : null} onRetry={refetch}
    onRowClick={(r) => navigate(`${ACC}/inventory/issues/${r.id}`)}
    emptyState={{ title: 'No material issued to jobs yet', description: 'Issue clamps, screws and other accessories to a job so its costing report shows what it really used.' }} />;
}

/**
 * One line of the issue. With an `itemId` it is a stock item: unit and cost come from the item and it leaves the store
 * at average cost. Without one it is a custom item: the name, unit, quantity and cost are typed in.
 */
interface IssueLine {
  key: string;
  itemId: string;
  /** What is in the item box: a stock item's label, or the custom item's name. */
  text: string;
  uom: string;
  qty: Qty;
  unitCost: Fils;
  value: Fils;
  /** The cost to the job was typed directly (a lump sum), so a quantity change keeps it and moves the unit cost. */
  valueTyped: boolean;
}

const DEFAULT_UOM = 'pcs';
const blankLine = (): IssueLine => ({ key: newLineKey(), itemId: '', text: '', uom: DEFAULT_UOM, qty: 0, unitCost: 0, value: 0, valueTyped: false });
const itemLabel = (i: Item) => `${i.code} · ${i.nameEn}`;
/** Unit cost that gives `value` for `qty` (both in thousandths), to the fils. */
const unitCostOf = (value: Fils, qty: Qty) => (qty ? Math.round((value * 1000) / qty) : 0);

/** Charge material to a job: stock items from the store at average cost, or custom items typed in. Nothing is billed. */
export function MaterialIssueFormPage() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const toast = useToast();
  const create = useCreateMaterialIssue();
  const { data: items = [] } = useItems({ kind: 'STOCK', status: 'ACTIVE' });
  const { data: jobs = [] } = useJobs();
  const { data: chart = [] } = useChart();
  const [date, setDate] = useState(todayISO());
  const [jobId, setJobId] = useState(params.get('job') ?? '');
  const [issuedTo, setIssuedTo] = useState('');
  const [notes, setNotes] = useState('');
  const [costAccountId, setCostAccountId] = useState('');
  const [lines, setLines] = useState<IssueLine[]>([blankLine()]);
  const [submitted, setSubmitted] = useState(false);

  const openJobs = jobs.filter((j) => j.status === 'OPEN');
  const byId = new Map(items.map((i) => [i.id, i]));
  const byLabel = new Map(items.map((i) => [itemLabel(i), i]));
  const used = new Set(lines.map((l) => l.itemId).filter(Boolean));
  const jobExpense = chart.find((a) => a.systemKey === 'PURCHASES_EXPENSE');
  const chargeFrom = costAccountId || jobExpense?.id || '';
  const accountOptions = chart.filter((a) => !a.isGroup && a.status === 'ACTIVE').sort((a, b) => a.code.localeCompare(b.code))
    .map((a) => ({ label: `${a.code} · ${a.name}`, value: a.id }));

  const update = (key: string, patch: Partial<IssueLine>) => setLines((ls) => ls.map((l) => (l.key === key ? { ...l, ...patch } : l)));

  function setText(l: IssueLine, text: string) {
    const item = byLabel.get(text);
    if (item && (item.id === l.itemId || !used.has(item.id))) {
      update(l.key, { text, itemId: item.id, uom: item.uom, unitCost: item.avgCost, value: valueOf(l.qty, item.avgCost), valueTyped: false });
    } else {
      // Typing over a stock item turns the line back into a custom item.
      update(l.key, { text, ...(l.itemId ? { itemId: '', uom: DEFAULT_UOM, unitCost: 0, value: 0, valueTyped: false } : {}) });
    }
  }
  const setQty = (l: IssueLine, qty: Qty) =>
    update(l.key, l.valueTyped ? { qty, unitCost: unitCostOf(l.value, qty) } : { qty, value: valueOf(qty, l.unitCost) });

  const filled = lines.filter((l) => l.text.trim() || l.itemId);
  const custom = filled.filter((l) => !l.itemId);
  const total = sumFils(filled.map((l) => l.value));

  const problems = [
    !jobId && 'Choose the job the material is for',
    !filled.length && 'Add at least one item',
    filled.some((l) => l.qty <= 0) && 'Every line needs a quantity more than zero',
    custom.some((l) => l.value <= 0) && 'Enter a cost for every custom item',
  ].filter(Boolean) as string[];

  async function submit() {
    setSubmitted(true);
    if (problems.length) return;
    try {
      const issue = await create.mutateAsync({
        date, jobId, issuedTo: issuedTo.trim() || undefined, notes: notes.trim() || undefined,
        costAccountId: custom.length && costAccountId ? costAccountId : undefined,
        lines: filled.map((l) => (l.itemId
          ? { itemId: l.itemId, qty: l.qty }
          : { description: l.text.trim(), uom: l.uom.trim() || DEFAULT_UOM, qty: l.qty, ...(l.valueTyped ? { value: l.value } : { unitCost: l.unitCost }) })),
      });
      toast.success(`Material issue ${issue.number} posted`);
      navigate(`${ACC}/inventory/issues/${issue.id}`, { replace: true });
    } catch (err) {
      toast.error('Could not issue material', err instanceof Error ? err.message : '');
    }
  }

  return (
    <div className="page-container">
      <div><Button variant="ghost" size="sm" leftIcon={<ArrowLeft className="h-4 w-4" />} onClick={() => navigate(-1)}>Back</Button></div>
      <PageHeader title="Issue material to a job" subtitle="For accessories and consumables that are part of the quoted price and not billed separately (clamps, screws, cable ties). Pick a stock item or type any item with its own quantity and cost."
        breadcrumbs={[{ label: 'Accounts' }, { label: 'Inventory' }, { label: 'Material issue' }]} />
      <Card>
        <CardBody className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <Select label="Job / project" required value={jobId} onChange={(e) => setJobId(e.target.value)} error={submitted && !jobId ? 'Choose a job' : undefined}
            options={[{ label: 'Select job…', value: '' }, ...openJobs.map((j) => ({ label: `${j.code} · ${j.name}`, value: j.id }))]} />
          <Input label="Date" type="date" required value={date} max={todayISO()} onChange={(e) => e.target.value && setDate(e.target.value)} />
          <Input label="Issued to" value={issuedTo} maxLength={200} onChange={(e) => setIssuedTo(e.target.value)} placeholder="Technician or team" />
        </CardBody>
      </Card>

      <Card>
        <CardHeader title="Items" subtitle="Type any item, or pick one from the store list. Stock items go out at their average cost; for custom items enter the unit cost or the total cost to the job." />
        <datalist id="issue-stock-items">
          {items.filter((i) => !used.has(i.id)).map((i) => <option key={i.id} value={itemLabel(i)} />)}
        </datalist>
        <div className="overflow-x-auto scrollbar-thin">
          <table className="w-full text-sm min-w-[820px]">
            <thead className="bg-surface-50 text-left text-xs font-semibold uppercase tracking-wider text-surface-500">
              <tr>
                <th className="px-3 py-2.5 min-w-[280px]">Item</th>
                <th className="px-3 py-2.5 w-24">Unit</th>
                <th className="px-3 py-2.5 w-28 text-right">Quantity</th>
                <th className="px-3 py-2.5 w-32 text-right">Unit cost</th>
                <th className="px-3 py-2.5 w-36 text-right">Cost to job</th>
                <th className="px-3 py-2.5 w-10 text-right" aria-label="Remove" />
              </tr>
            </thead>
            <tbody className="divide-y divide-surface-100">
              {lines.map((l, idx) => {
                const item = l.itemId ? byId.get(l.itemId) : undefined;
                const isCustom = !l.itemId && !!l.text.trim();
                return (
                  <tr key={l.key} className="align-top">
                    <td className="px-3 py-2">
                      <input className="form-input text-sm" list="issue-stock-items" value={l.text} maxLength={300} aria-label={`Line ${idx + 1} item`}
                        placeholder="Type an item or pick from stock" onChange={(e) => setText(l, e.target.value)} />
                      {item && <p className="mt-1 text-xs text-surface-500">From store at average cost{item.nameAr && <> · <ArabicText>{item.nameAr}</ArabicText></>}</p>}
                      {isCustom && <p className="mt-1 text-xs text-surface-500">Custom item</p>}
                    </td>
                    <td className="px-3 py-2">
                      {item ? <p className="py-2 text-surface-600">{item.uom}</p>
                        : <input className="form-input text-sm" value={l.uom} maxLength={20} aria-label={`Line ${idx + 1} unit`} onChange={(e) => update(l.key, { uom: e.target.value })} />}
                    </td>
                    <td className="px-3 py-2 text-right">
                      <DecimalInput kind="qty" value={l.qty} onValueChange={(qty) => setQty(l, qty)} aria-label={`Line ${idx + 1} quantity`} className="text-sm" />
                    </td>
                    <td className="px-3 py-2 text-right">
                      {item ? <p className="py-2"><Kwd value={l.unitCost} /></p>
                        : <DecimalInput value={l.unitCost} aria-label={`Line ${idx + 1} unit cost`} className="text-sm"
                            onValueChange={(unitCost) => update(l.key, { unitCost, value: valueOf(l.qty, unitCost), valueTyped: false })} />}
                    </td>
                    <td className="px-3 py-2 text-right">
                      {item ? <p className="py-2 font-medium"><Kwd value={l.value} /></p>
                        : <DecimalInput value={l.value} aria-label={`Line ${idx + 1} cost to job`} className="text-sm"
                            invalid={submitted && isCustom && l.value <= 0}
                            onValueChange={(value) => update(l.key, { value, unitCost: unitCostOf(value, l.qty) || l.unitCost, valueTyped: true })} />}
                    </td>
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
              <tr><td colSpan={4} className="px-3 py-2.5 text-right text-surface-600">Cost charged to the job</td><td className="px-3 py-2.5 text-right"><Kwd value={total} code /></td><td /></tr>
            </tfoot>
          </table>
        </div>
        <CardBody className="flex flex-wrap items-end justify-between gap-4">
          <Button variant="outline" size="sm" leftIcon={<Plus className="h-4 w-4" />} onClick={() => setLines((ls) => [...ls, blankLine()])}>Add item</Button>
          {custom.length > 0 && (
            <div className="w-full sm:w-80">
              <Select label="Charge custom items from" value={chargeFrom} onChange={(e) => setCostAccountId(e.target.value)} options={accountOptions}
                hint="Default Direct Job Expenses: a cost already booked there moves onto this job. Pick Cash if it was paid on the spot." />
            </div>
          )}
        </CardBody>
      </Card>

      <div>
        <label htmlFor="issue-notes" className="form-label">Notes</label>
        <textarea id="issue-notes" rows={2} maxLength={500} className="form-input" value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="e.g. Cabling, ground floor" />
      </div>
      {submitted && problems.length > 0 && <ul className="rounded-lg bg-danger-50 px-4 py-3 text-sm text-danger-700">{problems.map((p) => <li key={p}>{p}</li>)}</ul>}
      <div className="flex justify-end gap-2">
        <Button variant="outline" onClick={() => navigate(-1)} disabled={create.isPending}>Cancel</Button>
        <Button onClick={submit} loading={create.isPending}>Issue material</Button>
      </div>
    </div>
  );
}

export function MaterialIssueViewPage() {
  const { id = '' } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const toast = useToast();
  const { canManage } = useAccountsAccess();
  const { data: issue, isLoading, error, refetch } = useMaterialIssue(id);
  const { data: jobs = [] } = useJobs();
  const { data: chart = [] } = useChart();
  const cancel = useCancelMaterialIssue();
  const [cancelOpen, setCancelOpen] = useState(false);

  if (isLoading) return <PageLoader />;
  if (error || !issue) return <div className="page-container"><ErrorState title="Material issue not found" message={(error as Error | null)?.message} onRetry={refetch} /></div>;
  const job = jobs.find((j) => j.id === issue.jobId);
  const chargedFrom = issue.costAccountId ? chart.find((a) => a.id === issue.costAccountId) : undefined;

  return (
    <div className="page-container">
      <div className="flex items-center gap-2">
        <Button variant="ghost" size="sm" leftIcon={<ArrowLeft className="h-4 w-4" />} onClick={() => navigate(`${ACC}/inventory/issues`)}>Back</Button>
        <div className="ml-auto flex gap-2">
          <Button variant="outline" size="sm" leftIcon={<Printer className="h-4 w-4" />} onClick={() => window.open(`/print/accounts/material-issue/${issue.id}`, '_blank')}>Print</Button>
          {canManage && issue.status === 'POSTED' && <Button variant="danger" size="sm" onClick={() => setCancelOpen(true)}>Cancel</Button>}
        </div>
      </div>
      <Card>
        <CardBody className="space-y-5">
          <div className="flex items-start justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-surface-400">Material issue</p>
              <h1 className="text-2xl font-bold text-surface-900">{issue.number}</h1>
            </div>
            <DocStatus status={issue.status} />
          </div>
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            <Field label="Job / project">
              {job ? <Link className="text-brand-600 hover:underline" to={`${ACC}/reports/jobs?job=${job.id}`}>{job.code} · {job.name}</Link> : '-'}
            </Field>
            <Field label="Date">{formatDate(issue.date)}</Field>
            <Field label="Issued to">{issue.issuedTo ?? '-'}</Field>
            <Field label="Cost to job"><Kwd value={issue.total} code /></Field>
          </div>
          {chargedFrom && <p className="text-sm text-surface-500">Custom items charged from {chargedFrom.code} · {chargedFrom.name}</p>}
          {issue.notes && <p className="text-sm text-surface-600">{issue.notes}</p>}
          {issue.cancelReason && <p className="rounded-lg bg-danger-50 px-3 py-2 text-sm text-danger-700">Cancelled {issue.cancelledAt ? formatDateTime(issue.cancelledAt) : ''}: {issue.cancelReason}</p>}
        </CardBody>
      </Card>
      <Card>
        <div className="overflow-x-auto">
          <table className="w-full text-sm min-w-[640px]">
            <thead className="bg-surface-50 text-left text-xs font-semibold uppercase tracking-wider text-surface-500">
              <tr><th className="px-4 py-2.5">Code</th><th className="px-4 py-2.5">Item</th><th className="px-4 py-2.5 text-right">Quantity</th><th className="px-4 py-2.5 text-right">Unit cost</th><th className="px-4 py-2.5 text-right">Cost to job</th></tr>
            </thead>
            <tbody className="divide-y divide-surface-100">
              {issue.lines.map((l) => (
                <tr key={l.id} className={l.itemId ? 'cursor-pointer hover:bg-surface-50' : undefined} onClick={() => l.itemId && navigate(`${ACC}/inventory/items/${l.itemId}`)}>
                  <td className="px-4 py-2.5 font-mono text-xs text-surface-500">{l.itemCode ?? <span className="font-sans text-surface-400">Custom</span>}</td>
                  <td className="px-4 py-2.5">{l.nameEn} {l.nameAr && <ArabicText className="ml-2 text-xs text-surface-500">{l.nameAr}</ArabicText>}</td>
                  <td className="px-4 py-2.5 text-right">{formatQty(l.qty)} {l.uom}</td>
                  <td className="px-4 py-2.5 text-right"><Kwd value={l.unitCost} /></td>
                  <td className="px-4 py-2.5 text-right"><Kwd value={l.value} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      <p className="text-xs text-surface-400">Posted by {issue.createdBy} on {formatDateTime(issue.createdAt)}</p>
      <CancelDialog open={cancelOpen} onClose={() => setCancelOpen(false)} title={`Cancel ${issue.number}?`}
        description="Stock items go back into the store at the cost they left at, and the whole cost is removed from the job." loading={cancel.isPending}
        onConfirm={async (reason) => {
          try {
            await cancel.mutateAsync({ id: issue.id, reason });
            toast.success(`${issue.number} cancelled`);
            setCancelOpen(false);
          } catch (err) {
            toast.error('Could not cancel', err instanceof Error ? err.message : '');
          }
        }} />
    </div>
  );
}
