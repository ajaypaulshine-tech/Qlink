import { useEffect, useMemo, useState } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';
import { PageHeader } from '@/components/common/PageHeader';
import { Card, CardBody, CardHeader } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { PageLoader } from '@/components/feedback/PageLoader';
import { ErrorState } from '@/components/feedback/ErrorState';
import { useToast } from '@/components/feedback/ToastContext';
import { todayISO, addDaysToDate } from '@/utils/date';
import { formatKwd, lineAmount, sumFils } from '@/lib/money';
import { fxService } from '@/services/api/accounts';
import type { DocLineInput } from '@/types/accounts';
import { useAttachPicked, useBill, useBills, useChart, useCreatePurchaseReturn, useItems, useJobs, useSaveBill, useVendors } from '../hooks/useAccounts';
import { AttachmentPicker } from '../components/Attachments';
import { LineItemsEditor } from '../components/LineItemsEditor';
import { ExpenseLinesEditor } from '../components/ExpenseLinesEditor';
import { expenseErrors, isExpenseTarget, type EditableExpense } from '../components/expenses';
import { blankLine, fromDocLines, lineErrors, newLineKey, type EditableLine } from '../components/lines';
import { ACC } from '../components/shared';
import { Amount, Kwd } from '../components/Money';
import { CurrencyFields, type CurrencyValue } from '../components/CurrencyFields';
import { isForeign } from '../components/fx';

export type PurchaseDocKind = 'bill' | 'return';

/** Enter a vendor bill (draft or posted) or a purchase return. */
export function PurchaseDocFormPage({ kind }: { kind: PurchaseDocKind }) {
  const { id = '' } = useParams<{ id?: string }>();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const toast = useToast();
  const attach = useAttachPicked();
  const [files, setFiles] = useState<File[]>([]);
  const isBill = kind === 'bill';
  const sourceBillId = isBill ? id : params.get('bill') ?? '';

  const { data: vendors = [] } = useVendors({ status: 'ACTIVE' });
  const { data: items = [] } = useItems();
  const { data: jobs = [] } = useJobs();
  const { data: chart = [] } = useChart();
  const source = useBill(sourceBillId);
  const saveBill = useSaveBill();
  const createReturn = useCreatePurchaseReturn();

  const [vendorId, setVendorId] = useState(params.get('vendor') ?? '');
  const [vendorRef, setVendorRef] = useState('');
  const [date, setDate] = useState(todayISO());
  const [dueDate, setDueDate] = useState(addDaysToDate(todayISO(), 30));
  const [dueTouched, setDueTouched] = useState(false);
  const [billId, setBillId] = useState(isBill ? '' : sourceBillId);
  const [jobId, setJobId] = useState('');
  const [reference, setReference] = useState('');
  const [notes, setNotes] = useState('');
  const [lines, setLines] = useState<EditableLine[]>([blankLine()]);
  const [expenses, setExpenses] = useState<EditableExpense[]>([]);
  // Document currency; a return takes its bill's.
  const [fx, setFx] = useState<CurrencyValue>({ currencyCode: 'KWD', exchangeRate: 1 });
  const code = fx.currencyCode;
  const [submitted, setSubmitted] = useState(false);
  const [busy, setBusy] = useState(false);
  const [loaded, setLoaded] = useState(!sourceBillId);

  // Load the draft being edited, or the bill a return is made against, once.
  useEffect(() => {
    if (loaded || !source.data) return;
    const src = source.data;
    setVendorId(src.vendorId);
    setJobId(src.jobId ?? '');
    setLines(fromDocLines(src.lines, isForeign(src)));
    setFx({ currencyCode: src.currencyCode ?? 'KWD', exchangeRate: src.exchangeRate ?? 1 });
    if (isBill) {
      setVendorRef(src.vendorRef ?? '');
      setDate(src.date);
      setDueDate(src.dueDate);
      setDueTouched(true);
      setReference(src.reference ?? '');
      setNotes(src.notes ?? '');
      setExpenses((src.expenseLines ?? []).map((e) => ({
        key: newLineKey(), accountId: e.accountId, description: e.description,
        amount: isForeign(src) && e.fxAmount !== undefined ? e.fxAmount : e.amount,
      })));
    }
    setLoaded(true);
  }, [loaded, source.data, isBill]);

  const vendor = vendors.find((v) => v.party.id === vendorId)?.party;

  // Due date follows the vendor's payment terms until the user picks one.
  useEffect(() => {
    if (!isBill || dueTouched) return;
    setDueDate(addDaysToDate(date, vendor?.paymentTermsDays ?? 30));
  }, [vendor, date, dueTouched, isBill]);

  // A return with no bill is in the vendor's currency, at the rate on its date (shown for the KWD total).
  useEffect(() => {
    if (isBill || billId || !loaded) return;
    const vendorCode = vendor?.currencyCode ?? 'KWD';
    if (vendorCode === 'KWD') { setFx({ currencyCode: 'KWD', exchangeRate: 1 }); return; }
    let alive = true;
    fxService.rateOn(vendorCode, date).then((rate) => alive && setFx({ currencyCode: vendorCode, exchangeRate: rate })).catch(() => alive && setFx({ currencyCode: vendorCode, exchangeRate: 1 }));
    return () => { alive = false; };
  }, [isBill, billId, loaded, vendor?.currencyCode, date]);

  const { data: vendorBills = [] } = useBills(!isBill && vendorId ? { vendorId } : undefined);
  const postedBills = vendorBills.filter((b) => b.status === 'POSTED');
  const linkedBill = postedBills.find((b) => b.id === billId);
  const jobOptions = jobs.filter((j) => j.status === 'OPEN');
  const expenseAccounts = useMemo(() => chart.filter(isExpenseTarget), [chart]);

  const itemsTotal = sumFils(lines.map((l) => lineAmount(l.qty, l.rate)));
  const expensesTotal = sumFils(expenses.map((e) => e.amount));
  const lineProblems = submitted ? lineErrors(lines) : {};
  const expenseProblems = submitted ? expenseErrors(expenses) : {};
  const headerError = submitted && !vendorId ? 'Choose a vendor' : '';
  const emptyError = submitted && lines.length === 0 && expenses.length === 0;

  function pickBill(next: string) {
    setBillId(next);
    const bill = postedBills.find((b) => b.id === next);
    if (bill) {
      setLines(fromDocLines(bill.lines, isForeign(bill)));
      setFx({ currencyCode: bill.currencyCode ?? 'KWD', exchangeRate: bill.exchangeRate ?? 1 });
      setJobId(bill.jobId ?? '');
    }
  }

  async function submit(post: boolean) {
    setSubmitted(true);
    if (!vendorId || Object.keys(lineErrors(lines)).length || Object.keys(expenseErrors(expenses)).length) return;
    if (lines.length === 0 && expenses.length === 0) return;
    const lineInputs: DocLineInput[] = lines.map((l) => ({ itemId: l.itemId, qty: l.qty, rate: l.rate }));
    setBusy(true);
    try {
      if (isBill) {
        const bill = await saveBill.mutateAsync({
          id: id || undefined,
          post,
          input: {
            vendorId, date, dueDate, currencyCode: code, exchangeRate: fx.exchangeRate,
            vendorRef: vendorRef.trim() || undefined,
            jobId: jobId || undefined,
            reference: reference.trim() || undefined,
            notes: notes.trim() || undefined,
            lines: lineInputs,
            expenseLines: expenses.map((e) => ({ accountId: e.accountId, description: e.description, amount: e.amount })),
          },
        });
        warnFailed(toast, await attach('bills', bill.id, files));
        toast.success(post ? `Bill ${bill.number} posted` : 'Draft saved');
        navigate(`${ACC}/purchases/bills/${bill.id}`, { replace: true });
      } else {
        const ret = await createReturn.mutateAsync({
          vendorId, date,
          billId: billId || undefined,
          jobId: jobId || undefined,
          reference: reference.trim() || undefined,
          notes: notes.trim() || undefined,
          lines: lineInputs,
        });
        toast.success(`Return ${ret.number} posted`);
        navigate(`${ACC}/purchases/returns/${ret.id}`, { replace: true });
      }
    } catch (err) {
      toast.error('Could not save', err instanceof Error ? err.message : '');
    } finally {
      setBusy(false);
    }
  }

  if (source.error && sourceBillId) return <div className="page-container"><ErrorState title="Bill not found" message={(source.error as Error).message} /></div>;
  if (!loaded) return <PageLoader />;
  if (isBill && id && source.data && source.data.status !== 'DRAFT') {
    return <div className="page-container"><ErrorState title="This bill is posted" message="Posted bills cannot be edited. Cancel it and enter it again." /></div>;
  }

  const title = isBill ? (id ? 'Edit bill' : 'New purchase bill') : 'New purchase return';
  return (
    <div className="page-container">
      <div><Button variant="ghost" size="sm" leftIcon={<ArrowLeft className="h-4 w-4" />} onClick={() => navigate(-1)}>Back</Button></div>
      <PageHeader title={title} breadcrumbs={[{ label: 'Accounts' }, { label: 'Purchases' }, { label: isBill ? 'Bill' : 'Return' }]} />

      <Card>
        <CardBody className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <Select label="Vendor" required value={vendorId} error={headerError}
            onChange={(e) => { setVendorId(e.target.value); setBillId(''); }}
            options={[{ label: 'Select vendor…', value: '' }, ...vendors.map((v) => ({ label: `${v.party.code} · ${v.party.name}`, value: v.party.id }))]} />
          {isBill && (
            <Input label="Vendor invoice number" value={vendorRef} maxLength={40} onChange={(e) => setVendorRef(e.target.value)}
              hint="Their number, so the same invoice is not entered twice" />
          )}
          <Input label="Date" type="date" required value={date} max={todayISO()} onChange={(e) => e.target.value && setDate(e.target.value)} />
          <CurrencyFields value={fx} onChange={setFx} date={date} partyCurrency={isBill ? vendor?.currencyCode : undefined} locked={!isBill} />
          {isBill && (
            <Input label="Due date" type="date" required value={dueDate} min={date} onChange={(e) => { if (e.target.value) { setDueDate(e.target.value); setDueTouched(true); } }} />
          )}
          {!isBill && (
            <Select label="Against bill" value={billId} onChange={(e) => pickBill(e.target.value)} disabled={!vendorId}
              hint="Optional. Linking reduces that bill's balance and returns goods at the cost they came in at."
              options={[{ label: 'No bill', value: '' }, ...postedBills.map((b) => ({ label: `${b.number}${b.vendorRef ? ` (${b.vendorRef})` : ''} · balance ${formatKwd(b.balance)}`, value: b.id }))]} />
          )}
          <Select label="Job / project" value={jobId} onChange={(e) => setJobId(e.target.value)}
            options={[{ label: 'No job', value: '' }, ...jobOptions.map((j) => ({ label: `${j.code} · ${j.name}`, value: j.id }))]} />
          <Input label="Reference" value={reference} maxLength={60} onChange={(e) => setReference(e.target.value)} placeholder="LPO number, shipment, etc." />
        </CardBody>
      </Card>

      <Card>
        <CardHeader title="Items" subtitle={isBill ? 'Stock items are added to inventory at these rates. Services go to Direct Job Expenses.' : 'Goods going back to the vendor.'} />
        <CardBody>
          <LineItemsEditor
            lines={lines}
            onChange={setLines}
            items={items}
            priceField="purchasePrice"
            errors={lineProblems}
            allowEmpty={isBill}
            totalLabel={isBill ? 'Items total' : 'Total'}
            allowedItemIds={linkedBill ? linkedBill.lines.map((l) => l.itemId) : undefined}
            currency={code}
            exchangeRate={fx.exchangeRate}
          />
        </CardBody>
      </Card>

      {isBill && (
        <Card>
          <CardHeader title="Expenses" subtitle="Costs that are not items, such as rent, transport or a subcontractor. Each posts to the account you choose." />
          <CardBody>
            <ExpenseLinesEditor lines={expenses} onChange={setExpenses} accounts={expenseAccounts} errors={expenseProblems} currency={code} />
          </CardBody>
        </Card>
      )}

      {isBill && (
        <div className="flex justify-end">
          <div className="w-full max-w-xs space-y-1 rounded-xl border border-surface-200 bg-card p-4 text-sm">
            <div className="flex justify-between text-surface-500"><span>Items</span><Amount value={itemsTotal} currency={code} /></div>
            <div className="flex justify-between text-surface-500"><span>Expenses</span><Amount value={expensesTotal} currency={code} /></div>
            <div className="flex justify-between border-t border-surface-100 pt-1 font-semibold text-surface-900"><span>Bill total</span><Amount value={itemsTotal + expensesTotal} currency={code} code /></div>
            {code !== 'KWD' && (
              <div className="flex justify-between text-xs text-surface-500"><span>In KWD at {fx.exchangeRate}</span><Kwd value={Math.round((itemsTotal + expensesTotal) * fx.exchangeRate)} code /></div>
            )}
          </div>
        </div>
      )}

      <div>
        <label htmlFor="doc-notes" className="form-label">Notes</label>
        <textarea id="doc-notes" rows={3} maxLength={500} className="form-input" value={notes} onChange={(e) => setNotes(e.target.value)}
          placeholder={isBill ? 'Internal notes about this bill' : 'Reason for the return'} />
      </div>
      {isBill && <AttachmentPicker files={files} onChange={setFiles} />}

      {emptyError && <p className="rounded-lg bg-danger-50 px-4 py-3 text-sm text-danger-700">Add at least one item or expense line.</p>}

      <div className="flex flex-wrap justify-end gap-2">
        <Button variant="outline" onClick={() => navigate(-1)} disabled={busy}>Cancel</Button>
        {isBill && <Button variant="secondary" onClick={() => submit(false)} loading={busy}>Save draft</Button>}
        <Button onClick={() => submit(true)} loading={busy}>{isBill ? 'Save & post' : 'Post return'}</Button>
      </div>
    </div>
  );
}

function warnFailed(toast: ReturnType<typeof useToast>, failed: string[]) {
  if (failed.length) toast.warning('Saved, but some files were not attached', `${failed.join('; ')}. Add them from the detail page.`);
}
