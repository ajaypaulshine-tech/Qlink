import { Fragment, useEffect, useState } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { Download, Printer } from 'lucide-react';
import { PageHeader } from '@/components/common/PageHeader';
import { Tabs } from '@/components/ui/Tabs';
import { Card, CardBody } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { Badge } from '@/components/ui/Badge';
import { TableSkeleton } from '@/components/ui/Skeleton';
import { ErrorState } from '@/components/feedback/ErrorState';
import { Pagination } from '@/components/ui/Pagination';
import { usePagedRows } from '@/hooks/usePagedRows';
import { formatKwd, formatQty, marginPercent, sumFils, toKwdString, type Fils } from '@/lib/money';
import { cn } from '@/lib/utils';
import { useAuthStore } from '@/store/authStore';
import { formatDate, todayISO } from '@/utils/date';
import type { ReportSection } from '@/services/accounts';
import type { DocType, ExpenseTagLine, ItemActivity, ItemActivityRow, JobCostingLine, JobLineCategory, ProfitAndLoss } from '@/types/accounts';
import { useAgeing, useAnalysis, useBalanceSheet, useExpenseTags, useItemActivity, useJobCosting, useJobCostingDetail, useProfitAndLoss, useStockReport } from '../hooks/useAccounts';
import { sourcePath } from '../components/paths';
import { useAccountsAccess } from '../hooks/useAccountsAccess';
import { ArabicText, DocStatus, Kwd, QtyText } from '../components/Money';
import { ACC } from '../components/shared';
import { downloadCsv } from '../components/csv';

const TABS = [
  { id: 'pl', label: 'Profit & Loss' },
  { id: 'balance-sheet', label: 'Balance Sheet' },
  { id: 'ageing', label: 'Ageing' },
  { id: 'jobs', label: 'Job Costing' },
  { id: 'expenses', label: 'Employee & Vehicle Expenses' },
  { id: 'stock', label: 'Stock' },
  { id: 'analysis', label: 'Sales & Purchase Analysis' },
];

const TH = 'table-th px-3 first:pl-4 last:pr-4';
const TD = 'table-td px-3 first:pl-4 last:pr-4';
const yearStart = () => `${todayISO().slice(0, 4)}-01-01`;
const qtyString = (q: number) => toKwdString(q);

/** Reports area of Accounts: financial statements, ageing, job costing, stock and analysis. */
export function AccountsReportsPage() {
  const { tab = 'pl' } = useParams<{ tab?: string }>();
  const navigate = useNavigate();

  return (
    <div className="page-container print:space-y-0 print:p-0">
      <PageHeader
        title="Reports"
        subtitle="Financial statements and business reports in KWD"
        breadcrumbs={[{ label: 'Accounts' }, { label: 'Reports' }]}
        className="print:hidden"
      />
      <div className="print:hidden">
        <Tabs tabs={TABS} activeTab={tab} onChange={(t) => navigate(`${ACC}/reports/${t}`, { replace: true })} />
      </div>

      {tab === 'pl' && <ProfitAndLossReport />}
      {tab === 'balance-sheet' && <BalanceSheetReport />}
      {tab === 'ageing' && <AgeingReportView />}
      {tab === 'jobs' && <JobCostingReport />}
      {tab === 'expenses' && <ExpenseTagsReport />}
      {tab === 'stock' && <StockReportView />}
      {tab === 'analysis' && <AnalysisReport />}
    </div>
  );
}

// ── Shared pieces ────────────────────────────────────────────────────────────

function ReportCard({
  title,
  subtitle,
  printSubtitle = subtitle,
  controls,
  onExport,
  children,
}: {
  title: string;
  subtitle?: string;
  /** What the printed heading says under the title, when the on-screen subtitle is a help text. */
  printSubtitle?: string;
  controls?: React.ReactNode;
  onExport?: () => void;
  children: React.ReactNode;
}) {
  const companyName = useAuthStore((s) => s.user?.companyName);
  // transition-none: the card's border and shadow change for paper, and must not fade back in after printing.
  return (
    <Card className="report-print transition-none print:rounded-none print:border-0 print:shadow-none">
      {/* On paper every report gets the same plain heading: company, report name, period and print date. */}
      <div className="hidden print:mb-4 print:flex print:items-end print:justify-between print:gap-6 print:border-b-2 print:border-surface-900 print:pb-3">
        <div className="min-w-0">
          {companyName && <p className="text-base font-bold uppercase tracking-wide text-surface-900">{companyName}</p>}
          <h2 className="mt-0.5 text-lg font-semibold text-surface-900">{title}</h2>
          {printSubtitle && <p className="text-xs text-surface-600">{printSubtitle}</p>}
        </div>
        <p className="shrink-0 text-xs text-surface-600">Printed {formatDate(todayISO())} · Amounts in KWD</p>
      </div>
      {/* Title with export and print on one row; filters in their own row below. */}
      <div className="card-header space-y-4 print:hidden">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <h3 className="font-semibold text-surface-900">{title}</h3>
            {subtitle && <p className="mt-0.5 text-sm text-surface-500">{subtitle}</p>}
          </div>
          <div className="flex flex-shrink-0 gap-2 print:hidden">
            <Button variant="outline" size="sm" leftIcon={<Download className="h-4 w-4" />} onClick={onExport} disabled={!onExport}>Export CSV</Button>
            <Button variant="outline" size="sm" leftIcon={<Printer className="h-4 w-4" />} onClick={() => window.print()}>Print</Button>
          </div>
        </div>
        {controls && <div className="flex flex-wrap items-end gap-3 print:hidden">{controls}</div>}
      </div>
      {children}
    </Card>
  );
}

/** A year typed digit by digit passes through 0002, 0020 and 0202; such dates are not used, so the report is
 * not fetched for each keystroke. */
const usableDate = (v: string) => /^\d{4}-\d{2}-\d{2}$/.test(v) && v >= '1900-01-01';

function DateInput({ label, value, onChange, min, max }: { label: string; value: string; onChange: (v: string) => void; min?: string; max?: string }) {
  const [draft, setDraft] = useState(value);
  useEffect(() => setDraft(value), [value]);
  return (
    <div className="w-full sm:w-44">
      <Input label={label} type="date" value={draft} min={min} max={max}
        onChange={(e) => { setDraft(e.target.value); if (usableDate(e.target.value)) onChange(e.target.value); }}
        onBlur={() => setDraft(value)} />
    </div>
  );
}

/** From and To; moving one past the other moves the other with it, so the range is never back to front. */
function DateRange({ from, to, setFrom, setTo }: { from: string; to: string; setFrom: (v: string) => void; setTo: (v: string) => void }) {
  return (
    <>
      <DateInput label="From" value={from} max={to} onChange={(v) => { setFrom(v); if (v > to) setTo(v); }} />
      <DateInput label="To" value={to} min={from} onChange={(v) => { setTo(v); if (v < from) setFrom(v); }} />
    </>
  );
}

function Loading() {
  return <TableSkeleton rows={8} columns={5} />;
}

function Failed({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  return <ErrorState title="Could not load the report" message={(error as Error | null)?.message} onRetry={onRetry} />;
}

function Empty({ children }: { children: React.ReactNode }) {
  return <p className="px-4 py-8 text-center text-sm text-surface-400">{children}</p>;
}

/** Account rows of one statement section, with a header row whenever the parent group changes. */
function SectionTable({ section, totalLabel }: { section: ReportSection; totalLabel?: string }) {
  return (
    <>
      <tr className="bg-surface-50">
        <td colSpan={3} className={cn(TD, 'text-xs font-semibold uppercase tracking-wider text-surface-500')}>{section.label}</td>
      </tr>
      {section.rows.length === 0 && (
        <tr><td colSpan={3} className={cn(TD, 'text-surface-400')}>Nothing in this period.</td></tr>
      )}
      {section.rows.map((r, i) => (
        <Fragment key={r.account.id}>
          {r.group && r.group !== section.rows[i - 1]?.group && (
            <tr><td colSpan={3} className={cn(TD, 'pt-3 text-xs font-medium text-surface-500')}>{r.group}</td></tr>
          )}
          <tr>
            <td className={cn(TD, 'w-28 font-mono text-xs text-surface-500')}>{r.account.code}</td>
            <td className={TD}>{r.account.name}</td>
            <td className={cn(TD, 'text-right')}><Kwd value={r.amount} /></td>
          </tr>
        </Fragment>
      ))}
      <tr className="font-semibold">
        <td className={TD} colSpan={2}>{totalLabel ?? `Total ${section.label.toLowerCase()}`}</td>
        <td className={cn(TD, 'text-right')}><Kwd value={section.total} /></td>
      </tr>
    </>
  );
}

function SummaryRow({ label, value, tone }: { label: string; value: Fils; tone?: boolean }) {
  return (
    <tr className="bg-surface-50 font-bold">
      <td className={cn(TH, 'text-base')} colSpan={2}>{label}</td>
      <td className={cn(TH, 'text-right text-base')}>
        <Kwd value={value} code className={cn(tone && (value >= 0 ? 'text-success-600' : 'text-danger-600'))} />
      </td>
    </tr>
  );
}

function sectionCsv(section: ReportSection): Array<Array<string | number>> {
  return [
    [section.label, '', ''],
    ...section.rows.map((r) => [r.account.code, r.account.name, toKwdString(r.amount)]),
    ['', `Total ${section.label.toLowerCase()}`, toKwdString(section.total)],
  ];
}

// ── Profit and loss ──────────────────────────────────────────────────────────

type PnlLayout = 'vertical' | 'horizontal';
/** Particulars, amount, and whether the row is a balance carried between the accounts (shown bold). */
type TRow = [string, Fils, boolean?];
interface TAccount { title: string; left: TRow[]; right: TRow[]; total: Fils }

/**
 * The two-sided (horizontal) P&L accountants know from the books: a trading account (cost of sales against sales,
 * balanced by the gross profit or loss carried down) and a profit and loss account (expenses against the gross
 * result and other income, balanced by the net profit or loss). Both sides of each always total the same.
 * The same layout as the server's PDF and Excel export.
 */
function horizontalPnl(d: ProfitAndLoss): TAccount[] {
  const side = (prefix: string, s: ReportSection): TRow[] => s.rows.map((r) => [`${prefix} ${r.account.name}`, r.amount]);
  const gross = d.grossProfit;
  const tradingLeft = side('To', d.costOfSales);
  const tradingRight = side('By', d.revenue);
  if (gross >= 0) tradingLeft.push(['To Gross profit c/d', gross, true]);
  else tradingRight.push(['By Gross loss c/d', -gross, true]);
  const pnlLeft = side('To', d.expenses);
  const pnlRight = side('By', d.otherIncome);
  if (gross >= 0) pnlRight.unshift(['By Gross profit b/d', gross, true]);
  else pnlLeft.unshift(['To Gross loss b/d', -gross, true]);
  if (d.netProfit >= 0) pnlLeft.push(['To Net profit', d.netProfit, true]);
  else pnlRight.push(['By Net loss', -d.netProfit, true]);
  const total = (rows: TRow[]) => sumFils(rows.map(([, v]) => v));
  return [
    { title: 'Trading account', left: tradingLeft, right: tradingRight, total: total(tradingLeft) },
    { title: 'Profit and loss account', left: pnlLeft, right: pnlRight, total: total(pnlLeft) },
  ];
}

function HorizontalPnl({ data }: { data: ProfitAndLoss }) {
  const cell = (row: TRow | undefined, edge?: boolean) => row
    ? <><td className={cn(TD, row[2] && 'font-semibold')}>{row[0]}</td><td className={cn(TD, 'text-right', edge && 'border-r border-surface-200', row[2] && 'font-semibold')}><Kwd value={row[1]} /></td></>
    : <><td className={TD} /><td className={cn(TD, edge && 'border-r border-surface-200')} /></>;
  return (
    <div className="space-y-6 overflow-x-auto">
      {horizontalPnl(data).map((t) => (
        <table key={t.title} className="w-full min-w-[720px] table-fixed text-sm tabular-nums break-inside-avoid">
          <colgroup><col /><col className="w-36" /><col /><col className="w-36" /></colgroup>
          <thead>
            <tr><th colSpan={4} className={cn(TH, 'text-left text-xs uppercase tracking-wider text-surface-500')}>{t.title}</th></tr>
            <tr className="bg-surface-50 text-xs font-semibold uppercase tracking-wider text-surface-500">
              <th className={cn(TH, 'text-left')}>Dr · Particulars</th><th className={cn(TH, 'border-r border-surface-200 text-right')}>Amount (KWD)</th>
              <th className={cn(TH, 'text-left')}>Cr · Particulars</th><th className={cn(TH, 'text-right')}>Amount (KWD)</th>
            </tr>
          </thead>
          <tbody>
            {Array.from({ length: Math.max(t.left.length, t.right.length) }, (_, i) => (
              <tr key={i}>{cell(t.left[i], true)}{cell(t.right[i])}</tr>
            ))}
            <tr className="bg-surface-50 font-bold">
              <td className={TH}>Total</td><td className={cn(TH, 'border-r border-surface-200 text-right')}><Kwd value={t.total} /></td>
              <td className={TH}>Total</td><td className={cn(TH, 'text-right')}><Kwd value={t.total} /></td>
            </tr>
          </tbody>
        </table>
      ))}
    </div>
  );
}

function ProfitAndLossReport() {
  const [from, setFrom] = useState(yearStart);
  const [to, setTo] = useState(todayISO);
  const [layout, setLayout] = useState<PnlLayout>('vertical');
  const { data, isLoading, error, refetch } = useProfitAndLoss({ from, to });

  const onExport = data && (() => layout === 'horizontal'
    ? downloadCsv(`profit-and-loss-horizontal_${from}_${to}`, [
      ['Profit and loss (horizontal)', `${from} to ${to}`, '', ''],
      ...horizontalPnl(data).flatMap((t) => [
        [t.title, '', '', ''],
        ['Dr Particulars', 'Amount (KWD)', 'Cr Particulars', 'Amount (KWD)'],
        ...Array.from({ length: Math.max(t.left.length, t.right.length) }, (_, i) => [
          t.left[i]?.[0] ?? '', t.left[i] ? toKwdString(t.left[i]![1]) : '', t.right[i]?.[0] ?? '', t.right[i] ? toKwdString(t.right[i]![1]) : '',
        ]),
        ['Total', toKwdString(t.total), 'Total', toKwdString(t.total)],
      ]),
    ])
    : downloadCsv(`profit-and-loss_${from}_${to}`, [
      ['Profit and loss', `${from} to ${to}`, ''],
      ['Code', 'Account', 'Amount (KWD)'],
      ...sectionCsv(data.revenue),
      ...sectionCsv(data.costOfSales),
      ['', 'Gross profit', toKwdString(data.grossProfit)],
      ...sectionCsv(data.otherIncome),
      ...sectionCsv(data.expenses),
      ['', 'Net profit', toKwdString(data.netProfit)],
    ]));

  return (
    <ReportCard title="Profit & Loss" subtitle={`${formatDate(from)} to ${formatDate(to)}`} onExport={onExport}
      controls={<>
        <DateRange from={from} to={to} setFrom={setFrom} setTo={setTo} />
        <div className="w-60"><Select label="Layout" value={layout} onChange={(e) => setLayout(e.target.value as PnlLayout)}
          options={[{ label: 'Vertical (statement)', value: 'vertical' }, { label: 'Horizontal (T account)', value: 'horizontal' }]} /></div>
      </>}>
      {isLoading ? <Loading /> : error || !data ? <Failed error={error} onRetry={refetch} /> : layout === 'horizontal' ? <HorizontalPnl data={data} /> : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[520px] text-sm tabular-nums">
            <tbody>
              <SectionTable section={data.revenue} />
              <SectionTable section={data.costOfSales} />
              <SummaryRow label="Gross profit" value={data.grossProfit} />
              <SectionTable section={data.otherIncome} />
              <SectionTable section={data.expenses} />
              <SummaryRow label="Net profit" value={data.netProfit} tone />
            </tbody>
          </table>
        </div>
      )}
    </ReportCard>
  );
}

// ── Balance sheet ────────────────────────────────────────────────────────────

function BalanceSheetReport() {
  const [asOf, setAsOf] = useState(todayISO);
  const { data, isLoading, error, refetch } = useBalanceSheet({ asOf });
  const difference = data ? data.assets.total - data.totalLiabilitiesAndEquity : 0;

  const onExport = data && (() =>
    downloadCsv(`balance-sheet_${asOf}`, [
      ['Balance sheet', `As of ${asOf}`, ''],
      ['Code', 'Account', 'Amount (KWD)'],
      ...sectionCsv(data.assets),
      ...sectionCsv(data.liabilities),
      ...sectionCsv(data.equity),
      ['', 'Profit to date (not yet closed)', toKwdString(data.profitToDate)],
      ['', 'Total liabilities and equity', toKwdString(data.totalLiabilitiesAndEquity)],
    ]));

  return (
    <ReportCard title="Balance Sheet" subtitle={`As of ${formatDate(asOf)}`} controls={<DateInput label="As of" value={asOf} onChange={setAsOf} />} onExport={onExport}>
      {isLoading ? <Loading /> : error || !data ? <Failed error={error} onRetry={refetch} /> : (
        <>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[520px] text-sm tabular-nums">
              <tbody>
                <SectionTable section={data.assets} />
                <SectionTable section={data.liabilities} />
                <SectionTable section={data.equity} />
                <tr>
                  <td className={TD} />
                  <td className={TD}>Profit to date (not yet closed)</td>
                  <td className={cn(TD, 'text-right')}><Kwd value={data.profitToDate} /></td>
                </tr>
                <SummaryRow label="Total liabilities and equity" value={data.totalLiabilitiesAndEquity} />
              </tbody>
            </table>
          </div>
          <CardBody>
            {difference === 0 ? (
              <Badge variant="success" dot>Balanced</Badge>
            ) : (
              <p className="text-sm font-medium text-danger-600">
                Not balanced: assets differ from liabilities and equity by <Kwd value={difference} code />.
              </p>
            )}
          </CardBody>
        </>
      )}
    </ReportCard>
  );
}

// ── Ageing ───────────────────────────────────────────────────────────────────

const AGEING_SIDES = [
  { id: 'customers', label: 'Customers (debtors)' },
  { id: 'vendors', label: 'Vendors (creditors)' },
];

function AgeingReportView() {
  const navigate = useNavigate();
  const [side, setSide] = useState<'customers' | 'vendors'>('customers');
  const [asOf, setAsOf] = useState(todayISO);
  const { data, isLoading, error, refetch } = useAgeing({ side, asOf });
  const labels = data?.bucketLabels ?? [];
  const paged = usePagedRows(data?.rows ?? []);
  const partyPath = (id: string) => (side === 'customers' ? `${ACC}/sales/customers/${id}` : `${ACC}/purchases/vendors/${id}`);

  const onExport = data && (() =>
    downloadCsv(`ageing-${side}_${asOf}`, [
      ['Code', 'Name', 'Phone', 'Current', ...labels, 'Unapplied', 'Total', 'Last payment'],
      ...data.rows.map((r) => [
        r.code, r.name, r.phone ?? '', toKwdString(r.current), ...r.buckets.map(toKwdString),
        toKwdString(r.unapplied), toKwdString(r.total), r.lastPaymentDate ?? '',
      ]),
      ['', 'Total', '', toKwdString(data.totals.current), ...data.totals.buckets.map(toKwdString), toKwdString(data.totals.unapplied), toKwdString(data.totals.total), ''],
    ]));

  return (
    <ReportCard
      title={side === 'customers' ? 'Debtors ageing' : 'Creditors ageing'}
      subtitle={`As of ${formatDate(asOf)}`}
      controls={
        <>
          <div>
            <p className="form-label">Show</p>
            <Tabs variant="pill" tabs={AGEING_SIDES} activeTab={side} onChange={(t) => setSide(t as 'customers' | 'vendors')} />
          </div>
          <DateInput label="As of" value={asOf} onChange={setAsOf} />
        </>
      }
      onExport={onExport}
    >
      {isLoading ? <Loading /> : error || !data ? <Failed error={error} onRetry={refetch} /> : data.rows.length === 0 ? (
        <Empty>{side === 'customers' ? 'No customer owes anything on this date.' : 'Nothing owed to vendors on this date.'}</Empty>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[900px] text-sm tabular-nums">
            <thead>
              <tr>
                <th className={TH}>Code</th>
                <th className={TH}>Name</th>
                <th className={cn(TH, 'hidden 2xl:table-cell')}>Phone</th>
                <th className={cn(TH, 'text-right')}>Current</th>
                {labels.map((l) => <th key={l} className={cn(TH, 'text-right')}>{l}</th>)}
                <th className={cn(TH, 'text-right')}>Unapplied</th>
                <th className={cn(TH, 'text-right')}>Total</th>
                <th className={TH}>Last payment</th>
              </tr>
            </thead>
            <tbody>
              {data.rows.map((r, i) => (
                <tr key={r.partyId} className={cn('cursor-pointer hover:bg-surface-50', paged.rowClass(i))} onClick={() => navigate(partyPath(r.partyId))}>
                  <td className={cn(TD, 'whitespace-nowrap font-mono text-xs text-surface-500')}>{r.code}</td>
                  <td className={cn(TD, 'min-w-[180px] font-medium')}>{r.name}</td>
                  <td className={cn(TD, 'hidden whitespace-nowrap text-surface-500 2xl:table-cell')}>{r.phone}</td>
                  <td className={cn(TD, 'text-right')}><Kwd value={r.current} muted /></td>
                  {r.buckets.map((b, i) => <td key={labels[i] ?? i} className={cn(TD, 'text-right')}><Kwd value={b} muted /></td>)}
                  <td className={cn(TD, 'text-right')}><Kwd value={r.unapplied} muted /></td>
                  <td className={cn(TD, 'text-right font-semibold')}><Kwd value={r.total} /></td>
                  <td className={cn(TD, 'whitespace-nowrap text-surface-500')}>{r.lastPaymentDate ? formatDate(r.lastPaymentDate) : '-'}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="bg-surface-50 font-semibold">
                <td className={TH} colSpan={2}>Total</td>
                <td className={cn(TH, 'hidden 2xl:table-cell')} />
                <td className={cn(TH, 'text-right')}><Kwd value={data.totals.current} /></td>
                {data.totals.buckets.map((b, i) => <td key={labels[i] ?? i} className={cn(TH, 'text-right')}><Kwd value={b} /></td>)}
                <td className={cn(TH, 'text-right')}><Kwd value={data.totals.unapplied} /></td>
                <td className={cn(TH, 'text-right')}><Kwd value={data.totals.total} /></td>
                <td className={TH} />
              </tr>
            </tfoot>
          </table>
          <Pagination {...paged.pagination} />
        </div>
      )}
      <p className="px-4 py-3 text-xs text-surface-500">
        Unapplied is balance not tied to an open invoice/bill: opening balances, or payments and credits not yet applied.
      </p>
    </ReportCard>
  );
}

// ── Job costing ──────────────────────────────────────────────────────────────

function JobCostingReport() {
  const [params, setParams] = useSearchParams();
  const jobId = params.get('job') ?? '';
  const { data, isLoading, error, refetch } = useJobCosting();
  const paged = usePagedRows(data ?? []);
  if (jobId) return <JobCostingDetailView jobId={jobId} onBack={() => setParams({}, { replace: true })} />;
  const rows = data ?? [];
  const total = (pick: (r: (typeof rows)[number]) => Fils) => sumFils(rows.map(pick));
  const totals = {
    quoted: total((r) => r.quoted),
    revenue: total((r) => r.revenue),
    materials: total((r) => r.materials),
    issued: total((r) => r.issued),
    otherCosts: total((r) => r.otherCosts),
    profit: total((r) => r.profit),
  };

  const onExport = data && (() =>
    downloadCsv('job-costing', [
      ['Job', 'Name', 'Customer', 'Status', 'Quoted', 'Invoiced', 'Materials sold', 'Accessories issued', 'Other costs', 'Profit', 'Margin %'],
      ...rows.map((r) => [
        r.code, r.name, r.customerName, r.status, toKwdString(r.quoted), toKwdString(r.revenue), toKwdString(r.materials),
        toKwdString(r.issued), toKwdString(r.otherCosts), toKwdString(r.profit), marginPercent(r.profit, r.revenue),
      ]),
      ['Total', '', '', '', toKwdString(totals.quoted), toKwdString(totals.revenue), toKwdString(totals.materials), toKwdString(totals.issued),
        toKwdString(totals.otherCosts), toKwdString(totals.profit), marginPercent(totals.profit, totals.revenue)],
    ]));

  return (
    <ReportCard title="Job Costing" subtitle="What each job was invoiced against everything it cost: materials sold, accessories issued from the store, and other expenses. Select a job to see every line." printSubtitle="All jobs to date" onExport={onExport}>
      {isLoading ? <Loading /> : error || !data ? <Failed error={error} onRetry={refetch} /> : rows.length === 0 ? (
        <Empty>No jobs yet. Costs and revenue appear here once documents are tagged to a job.</Empty>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[900px] text-sm tabular-nums">
            <thead>
              <tr>
                <th className={TH}>Job</th>
                <th className={TH}>Status</th>
                <th className={cn(TH, 'text-right')}>Quoted</th>
                <th className={cn(TH, 'text-right')}>Invoiced</th>
                <th className={cn(TH, 'text-right')} title="Materials sold: average cost of the goods on the job's invoices">Materials</th>
                <th className={cn(TH, 'text-right')} title="Accessories issued: clamps, screws and other items issued from the store, not billed separately">Accessories</th>
                <th className={cn(TH, 'text-right')} title="Bills, expenses and journals tagged to the job">Other costs</th>
                <th className={cn(TH, 'text-right')}>Profit</th>
                <th className={cn(TH, 'text-right')}>Margin %</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={r.jobId} className={cn('cursor-pointer hover:bg-surface-50', paged.rowClass(i))} onClick={() => setParams({ job: r.jobId })}>
                  <td className={cn(TD, 'min-w-[220px]')}>
                    <p className="font-medium text-brand-600"><span className="mr-1.5 font-mono text-xs text-surface-500">{r.code}</span>{r.name}</p>
                    {r.customerName && <p className="text-xs text-surface-500">{r.customerName}</p>}
                  </td>
                  <td className={TD}><DocStatus status={r.status} /></td>
                  <td className={cn(TD, 'text-right')}><Kwd value={r.quoted} muted /></td>
                  <td className={cn(TD, 'text-right')}><Kwd value={r.revenue} muted /></td>
                  <td className={cn(TD, 'text-right')}><Kwd value={r.materials} muted /></td>
                  <td className={cn(TD, 'text-right')}><Kwd value={r.issued} muted /></td>
                  <td className={cn(TD, 'text-right')}><Kwd value={r.otherCosts} muted /></td>
                  <td className={cn(TD, 'text-right font-semibold')}><Kwd value={r.profit} /></td>
                  <td className={cn(TD, 'text-right')}>{marginPercent(r.profit, r.revenue)}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="bg-surface-50 font-semibold">
                <td className={TH} colSpan={2}>Total</td>
                <td className={cn(TH, 'text-right')}><Kwd value={totals.quoted} /></td>
                <td className={cn(TH, 'text-right')}><Kwd value={totals.revenue} /></td>
                <td className={cn(TH, 'text-right')}><Kwd value={totals.materials} /></td>
                <td className={cn(TH, 'text-right')}><Kwd value={totals.issued} /></td>
                <td className={cn(TH, 'text-right')}><Kwd value={totals.otherCosts} /></td>
                <td className={cn(TH, 'text-right')}><Kwd value={totals.profit} code /></td>
                <td className={cn(TH, 'text-right')}>{marginPercent(totals.profit, totals.revenue)}</td>
              </tr>
            </tfoot>
          </table>
          <Pagination {...paged.pagination} />
        </div>
      )}
    </ReportCard>
  );
}

const JOB_SECTIONS: Array<{ category: JobLineCategory; title: string; hint: string; sign: '' | '-' }> = [
  { category: 'REVENUE', title: 'Invoiced', hint: 'Sales invoices (net of discounts and returns)', sign: '' },
  { category: 'MATERIALS', title: 'Materials sold', hint: 'Each item at the average cost it left stock at, with the purchase bill it came from', sign: '-' },
  { category: 'ISSUED', title: 'Accessories issued', hint: 'Clamps, screws and other items issued from the store, not billed separately', sign: '-' },
  { category: 'OTHER', title: 'Other costs', hint: 'Bills, expenses and journals tagged to the job', sign: '-' },
];

/**
 * Materials sold to a job, one row per item and invoice: quantity, the average unit cost it left stock at, and the
 * latest purchase bill for the item on or before the sale (opening stock when it was never bought on a bill).
 */
function MaterialsTable({ lines, total }: { lines: JobCostingLine[]; total: Fils }) {
  const navigate = useNavigate();
  return (
    <div className="overflow-x-auto rounded-lg border border-surface-200">
      <table className="w-full min-w-[860px] text-sm tabular-nums">
        <thead>
          <tr>
            <th className={TH}>Date</th><th className={TH}>Document</th><th className={TH}>Item</th><th className={cn(TH, 'text-right')}>Qty</th>
            <th className={cn(TH, 'text-right')}>Unit cost</th><th className={TH}>Purchased from</th><th className={cn(TH, 'text-right')}>Amount</th>
          </tr>
        </thead>
        <tbody>
          {lines.map((l, i) => {
            const doc = sourcePath(l.docType as DocType, l.sourceId);
            const bill = l.billId ? sourcePath('PURCHASE_BILL' as DocType, l.billId) : undefined;
            return (
              <tr key={i}>
                <td className={cn(TD, 'whitespace-nowrap')}>{formatDate(l.date)}</td>
                <td className={cn(TD, 'whitespace-nowrap font-medium')}>
                  {doc ? <button type="button" className="text-brand-600 hover:underline" onClick={() => navigate(doc)}>{l.number}</button> : l.number}
                  {l.docType === 'SALES_RETURN' && <span className="ml-1 text-xs text-surface-400">returned</span>}
                </td>
                <td className={TD}><span className="font-medium text-surface-900">{l.itemCode}</span> <span className="text-surface-500">{l.itemName}</span></td>
                <td className={cn(TD, 'text-right')}>{l.qty !== undefined ? <QtyText value={l.qty} uom={l.uom} /> : ''}</td>
                <td className={cn(TD, 'text-right')}>{l.unitCost !== undefined ? <Kwd value={l.unitCost} /> : ''}</td>
                <td className={TD}>
                  {l.stockSource === 'BILL' ? (
                    <span>
                      {bill ? <button type="button" className="font-medium text-brand-600 hover:underline" onClick={() => navigate(bill)}>{l.billNumber}</button> : l.billNumber}
                      <span className="text-surface-500"> · {l.billDate ? formatDate(l.billDate) : ''}{l.vendorName ? ` · ${l.vendorName}` : ''}</span>
                      {l.billRate !== undefined && <span className="block text-xs text-surface-400">Bought at {formatKwd(l.billRate)}</span>}
                    </span>
                  ) : (
                    <span className="text-surface-600">Opening stock<span className="block text-xs text-surface-400">Average unit cost {l.unitCost !== undefined ? formatKwd(l.unitCost) : ''}</span></span>
                  )}
                </td>
                <td className={cn(TD, 'text-right')}><Kwd value={l.amount} /></td>
              </tr>
            );
          })}
        </tbody>
        <tfoot>
          <tr className="bg-surface-50 font-semibold">
            <td className={TH} colSpan={6}>Total materials sold</td>
            <td className={cn(TH, 'text-right')}><Kwd value={total} /></td>
          </tr>
        </tfoot>
      </table>
    </div>
  );
}

/** One job: invoices against every cost, line by line, adding up to the summary row. */
function JobCostingDetailView({ jobId, onBack }: { jobId: string; onBack: () => void }) {
  const navigate = useNavigate();
  const { canManage } = useAccountsAccess();
  const { data, isLoading, error, refetch } = useJobCostingDetail(jobId);
  const job = data?.job;
  const amountOf = (c: JobLineCategory) => (c === 'REVENUE' ? job?.revenue : c === 'MATERIALS' ? job?.materials : c === 'ISSUED' ? job?.issued : job?.otherCosts) ?? 0;

  const onExport = data && (() =>
    downloadCsv(`job-costing-${data.job.code}`, [
      ['Section', 'Date', 'Document', 'Account', 'Detail', 'Item', 'Qty', 'Unit cost', 'Purchased from', 'Bill price', 'Amount'],
      ...data.lines.map((l) => [
        JOB_SECTIONS.find((s) => s.category === l.category)?.title ?? l.category, l.date, l.number, `${l.accountCode} ${l.accountName}`,
        [l.memo, l.category === 'MATERIALS' ? undefined : l.itemName].filter(Boolean).join(' · '),
        l.itemCode ? `${l.itemCode} ${l.itemName ?? ''}` : '', l.qty !== undefined ? formatQty(l.qty) : '', l.unitCost !== undefined ? toKwdString(l.unitCost) : '',
        l.stockSource === 'BILL' ? `${l.billNumber ?? ''} ${l.billDate ?? ''} ${l.vendorName ?? ''}`.trim() : l.stockSource === 'OPENING' ? 'Opening stock' : '',
        l.billRate !== undefined ? toKwdString(l.billRate) : '', toKwdString(l.amount),
      ]),
      ['Profit', '', '', '', '', '', '', '', '', '', toKwdString(data.job.profit)],
    ]));

  return (
    <ReportCard
      title={job ? `${job.code} · ${job.name}` : 'Job costing'}
      subtitle={job ? `${job.customerName || 'No customer'} · quoted ${formatKwd(job.quoted)}` : undefined}
      onExport={onExport}
      controls={
        <div className="flex flex-wrap gap-2 print:hidden">
          <Button variant="outline" size="sm" onClick={onBack}>All jobs</Button>
          {canManage && job?.status === 'OPEN' && (
            <Button variant="outline" size="sm" onClick={() => navigate(`${ACC}/inventory/issues/new?job=${jobId}`)}>Issue material to this job</Button>
          )}
        </div>
      }>
      {isLoading ? <Loading /> : error || !data || !job ? <Failed error={error} onRetry={refetch} /> : (
        <div className="space-y-6 px-4 pb-5 pt-1">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5 print:grid-cols-5">
            {JOB_SECTIONS.map((s) => (
              <div key={s.category} className="min-w-0 rounded-lg border border-surface-200 px-3 py-2.5">
                <p className="text-xs text-surface-500">{s.title}</p>
                <p className="mt-0.5 whitespace-nowrap font-semibold tabular-nums text-surface-900">{amountOf(s.category) ? s.sign : ''}<Kwd value={amountOf(s.category)} /></p>
              </div>
            ))}
            {/* No KWD after the figure (the heading says Amounts in KWD), so a five-figure profit still fits a fifth of an A4 page. */}
            <div className="min-w-0 rounded-lg border border-brand-200 bg-brand-50 px-3 py-2.5">
              <p className="text-xs text-brand-700">Profit · {marginPercent(job.profit, job.revenue)}</p>
              <p className="mt-0.5 whitespace-nowrap font-bold tabular-nums text-surface-900"><Kwd value={job.profit} /></p>
            </div>
          </div>

          {JOB_SECTIONS.map((s) => {
            const lines = data.lines.filter((l) => l.category === s.category);
            return (
              <section key={s.category}>
                <div className="mb-1.5 flex items-baseline justify-between gap-4">
                  <h3 className="text-sm font-semibold text-surface-900">{s.title}</h3>
                  <p className="text-xs text-surface-400">{s.hint}</p>
                </div>
                {s.category === 'MATERIALS' && lines.length > 0 ? (
                  <MaterialsTable lines={lines} total={amountOf(s.category)} />
                ) : lines.length === 0 ? (
                  <p className="rounded-lg bg-surface-50 px-3 py-2 text-sm text-surface-400">
                    {s.category === 'ISSUED' ? 'Nothing issued from the store to this job yet.' : 'None.'}
                  </p>
                ) : (
                  <div className="overflow-x-auto rounded-lg border border-surface-200">
                    <table className="w-full min-w-[720px] text-sm tabular-nums">
                      <thead>
                        <tr><th className={TH}>Date</th><th className={TH}>Document</th><th className={TH}>Account</th><th className={TH}>Detail</th><th className={cn(TH, 'text-right')}>Amount</th></tr>
                      </thead>
                      <tbody>
                        {lines.map((l, i) => {
                          const to = sourcePath(l.docType as DocType, l.sourceId);
                          return (
                            <tr key={i} className={to ? 'cursor-pointer hover:bg-surface-50' : undefined} onClick={to ? () => navigate(to) : undefined}>
                              <td className={cn(TD, 'whitespace-nowrap')}>{formatDate(l.date)}</td>
                              <td className={cn(TD, 'whitespace-nowrap font-medium', to && 'text-brand-600')}>{l.number}</td>
                              <td className={cn(TD, 'text-surface-500')}>{l.accountName}</td>
                              <td className={TD}>{l.memo}{l.itemName && <span className="text-surface-500"> · {l.itemName}</span>}</td>
                              <td className={cn(TD, 'text-right')}><Kwd value={l.amount} /></td>
                            </tr>
                          );
                        })}
                      </tbody>
                      <tfoot>
                        <tr className="bg-surface-50 font-semibold">
                          <td className={TH} colSpan={4}>Total {s.title.toLowerCase()}</td>
                          <td className={cn(TH, 'text-right')}><Kwd value={amountOf(s.category)} /></td>
                        </tr>
                      </tfoot>
                    </table>
                  </div>
                )}
              </section>
            );
          })}
        </div>
      )}
    </ReportCard>
  );
}

// ── Employee & vehicle expenses ──────────────────────────────────────────────

type TagSide = 'employee' | 'vehicle';

const TAG_SIDES = [
  { id: 'employee', label: 'By employee' },
  { id: 'vehicle', label: 'By vehicle' },
];

interface TagGroup {
  id: string;
  code: string;
  name: string;
  byAccount: Record<string, Fils>;
  total: Fils;
  lines: ExpenseTagLine[];
}

/** The tag of a line on one side: its employee or its vehicle. Lines without that tag are left out of that view. */
const tagOf = (l: ExpenseTagLine, side: TagSide) =>
  side === 'employee'
    ? l.employeeId && { id: l.employeeId, code: l.employeeCode ?? '', name: l.employeeName ?? '' }
    : l.vehicleId && { id: l.vehicleId, code: l.vehicleCode ?? '', name: l.vehicleName ?? '' };

function groupTagLines(lines: ExpenseTagLine[], side: TagSide): { groups: TagGroup[]; accounts: Array<{ id: string; code: string; name: string }> } {
  const groups = new Map<string, TagGroup>();
  const accounts = new Map<string, { id: string; code: string; name: string }>();
  for (const l of lines) {
    const tag = tagOf(l, side);
    if (!tag) continue;
    accounts.set(l.accountId, { id: l.accountId, code: l.accountCode, name: l.accountName });
    const g = groups.get(tag.id) ?? { ...tag, byAccount: {}, total: 0, lines: [] };
    g.byAccount[l.accountId] = sumFils([g.byAccount[l.accountId] ?? 0, l.amount]);
    g.total = sumFils([g.total, l.amount]);
    g.lines.push(l);
    groups.set(tag.id, g);
  }
  return {
    groups: [...groups.values()].sort((a, b) => b.total - a.total || a.code.localeCompare(b.code)),
    accounts: [...accounts.values()].sort((a, b) => a.code.localeCompare(b.code)),
  };
}

/** Travel, fuel, maintenance and other expenses per employee or per vehicle, one column per expense account. */
function ExpenseTagsReport() {
  const [params, setParams] = useSearchParams();
  const side: TagSide = params.get('by') === 'vehicle' ? 'vehicle' : 'employee';
  const selected = params.get('id') ?? '';
  const [from, setFrom] = useState(yearStart);
  const [to, setTo] = useState(todayISO);
  const { data, isLoading, error, refetch } = useExpenseTags({ from, to });
  const { groups, accounts } = groupTagLines(data ?? [], side);
  const paged = usePagedRows(groups);
  const sideLabel = side === 'employee' ? 'Employee' : 'Vehicle';
  const period = `${formatDate(from)} to ${formatDate(to)}`;
  const accountTotal = (id: string) => sumFils(groups.map((g) => g.byAccount[id] ?? 0));
  const grandTotal = sumFils(groups.map((g) => g.total));
  const group = groups.find((g) => g.id === selected);

  if (selected) {
    return <ExpenseTagDetail side={side} group={group} loading={isLoading} error={error} onRetry={refetch} period={period}
      dates={<DateRange from={from} to={to} setFrom={setFrom} setTo={setTo} />} onBack={() => setParams({ by: side }, { replace: true })} />;
  }

  const onExport = data && (() =>
    downloadCsv(`expenses-by-${side}`, [
      [sideLabel, 'Name', ...accounts.map((a) => `${a.code} ${a.name}`), 'Total'],
      ...groups.map((g) => [g.code, g.name, ...accounts.map((a) => toKwdString(g.byAccount[a.id] ?? 0)), toKwdString(g.total)]),
      ['Total', '', ...accounts.map((a) => toKwdString(accountTotal(a.id))), toKwdString(grandTotal)],
    ]));

  return (
    <ReportCard
      title={`Expenses by ${side}`}
      subtitle="Travel, fuel, maintenance and other expenses tagged to an employee or a vehicle on Money out and journal lines. Select a row to see every payment."
      printSubtitle={period}
      onExport={onExport}
      controls={
        <>
          <Tabs variant="pill" tabs={TAG_SIDES} activeTab={side} onChange={(t) => setParams({ by: t }, { replace: true })} />
          <DateRange from={from} to={to} setFrom={setFrom} setTo={setTo} />
        </>
      }>
      {isLoading ? <Loading /> : error || !data ? <Failed error={error} onRetry={refetch} /> : groups.length === 0 ? (
        <Empty>
          No expenses tagged to {side === 'employee' ? 'an employee' : 'a vehicle'} in this period. Pick the {side} when you record Money out
          under Banking{side === 'vehicle' ? ', after adding your cars under Inventory > Vehicles' : ''}.
        </Empty>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm tabular-nums" style={{ minWidth: `${360 + accounts.length * 130}px` }}>
            <thead>
              <tr>
                <th className={TH}>{sideLabel}</th>
                {accounts.map((a) => <th key={a.id} className={cn(TH, 'text-right')} title={`${a.code} ${a.name}`}>{a.name}</th>)}
                <th className={cn(TH, 'text-right')}>Total</th>
              </tr>
            </thead>
            <tbody>
              {groups.map((g, i) => (
                <tr key={g.id} className={cn('cursor-pointer hover:bg-surface-50', paged.rowClass(i))} onClick={() => setParams({ by: side, id: g.id })}>
                  <td className={cn(TD, 'min-w-[200px]')}>
                    <p className="font-medium text-brand-600">{side === 'employee' ? g.name : g.code}</p>
                    <p className="text-xs text-surface-500">{side === 'employee' ? g.code : g.name}</p>
                  </td>
                  {accounts.map((a) => <td key={a.id} className={cn(TD, 'text-right')}>{g.byAccount[a.id] ? <Kwd value={g.byAccount[a.id]!} muted /> : <span className="text-surface-300">-</span>}</td>)}
                  <td className={cn(TD, 'text-right font-semibold')}><Kwd value={g.total} /></td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="bg-surface-50 font-semibold">
                <td className={TH}>Total ({groups.length})</td>
                {accounts.map((a) => <td key={a.id} className={cn(TH, 'text-right')}><Kwd value={accountTotal(a.id)} /></td>)}
                <td className={cn(TH, 'text-right')}><Kwd value={grandTotal} code /></td>
              </tr>
            </tfoot>
          </table>
          <Pagination {...paged.pagination} />
        </div>
      )}
    </ReportCard>
  );
}

/** One employee or vehicle: a total per expense account, then every payment behind it. */
function ExpenseTagDetail({ side, group, loading, error, onRetry, period, dates, onBack }: {
  side: TagSide;
  group?: TagGroup;
  loading: boolean;
  error: unknown;
  onRetry: () => void;
  period: string;
  dates: React.ReactNode;
  onBack: () => void;
}) {
  const navigate = useNavigate();
  const other = side === 'employee' ? 'Vehicle' : 'Employee';
  const otherOf = (l: ExpenseTagLine) => (side === 'employee' ? [l.vehicleCode, l.vehicleName] : [l.employeeName, l.employeeCode]).filter(Boolean).join(' · ');
  const lines = group?.lines ?? [];
  const byAccount = groupTagLines(lines, side).accounts;

  const onExport = group && (() =>
    downloadCsv(`expenses-${side}-${group.code}`, [
      ['Date', 'Document', 'Account', other, 'Detail', 'Amount'],
      ...lines.map((l) => [l.date, l.number, `${l.accountCode} ${l.accountName}`, otherOf(l), l.detail ?? '', toKwdString(l.amount)]),
      ['Total', '', '', '', '', toKwdString(group.total)],
    ]));

  return (
    <ReportCard
      title={group ? (side === 'employee' ? `${group.name} (${group.code})` : `${group.code} · ${group.name}`) : `Expenses by ${side}`}
      subtitle={`${side === 'employee' ? 'Employee' : 'Vehicle'} expenses · ${period}`}
      printSubtitle={period}
      onExport={onExport}
      controls={<><Button variant="outline" size="sm" onClick={onBack}>{side === 'employee' ? 'All employees' : 'All vehicles'}</Button>{dates}</>}>
      {loading ? <Loading /> : error ? <Failed error={error} onRetry={onRetry} /> : !group ? (
        <Empty>No expenses for this {side} in the period.</Empty>
      ) : (
        <div className="space-y-6 px-4 pb-5 pt-1">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5 print:grid-cols-5">
            {byAccount.map((a) => (
              <div key={a.id} className="min-w-0 rounded-lg border border-surface-200 px-3 py-2.5">
                <p className="truncate text-xs text-surface-500" title={`${a.code} ${a.name}`}>{a.name}</p>
                <p className="mt-0.5 whitespace-nowrap font-semibold tabular-nums text-surface-900"><Kwd value={group.byAccount[a.id] ?? 0} /></p>
              </div>
            ))}
            <div className="min-w-0 rounded-lg border border-brand-200 bg-brand-50 px-3 py-2.5">
              <p className="text-xs text-brand-700">Total · {lines.length} {lines.length === 1 ? 'payment' : 'payments'}</p>
              <p className="mt-0.5 whitespace-nowrap font-bold tabular-nums text-surface-900"><Kwd value={group.total} /></p>
            </div>
          </div>
          <div className="overflow-x-auto rounded-lg border border-surface-200">
            <table className="w-full min-w-[760px] text-sm tabular-nums">
              <thead>
                <tr><th className={TH}>Date</th><th className={TH}>Document</th><th className={TH}>Account</th><th className={TH}>{other}</th><th className={TH}>Detail</th><th className={cn(TH, 'text-right')}>Amount</th></tr>
              </thead>
              <tbody>
                {lines.map((l, i) => {
                  const to = sourcePath(l.docType as DocType, l.sourceId);
                  return (
                    <tr key={i} className={to ? 'cursor-pointer hover:bg-surface-50' : undefined} onClick={to ? () => navigate(to) : undefined}>
                      <td className={cn(TD, 'whitespace-nowrap')}>{formatDate(l.date)}</td>
                      <td className={cn(TD, 'whitespace-nowrap font-medium', to && 'text-brand-600')}>{l.number}</td>
                      <td className={cn(TD, 'text-surface-500')}>{l.accountName}</td>
                      <td className={TD}>{otherOf(l) || '-'}</td>
                      <td className={TD}>{l.detail}</td>
                      <td className={cn(TD, 'text-right')}><Kwd value={l.amount} /></td>
                    </tr>
                  );
                })}
              </tbody>
              <tfoot>
                <tr className="bg-surface-50 font-semibold">
                  <td className={TH} colSpan={5}>Total</td>
                  <td className={cn(TH, 'text-right')}><Kwd value={group.total} /></td>
                </tr>
              </tfoot>
            </table>
          </div>
        </div>
      )}
    </ReportCard>
  );
}

// ── Stock ────────────────────────────────────────────────────────────────────

function StockReportView() {
  const [params, setParams] = useSearchParams();
  const [from, setFrom] = useState(yearStart);
  const [to, setTo] = useState(todayISO);
  const { data, isLoading, error, refetch } = useStockReport({ from, to });
  const rows = data ?? [];
  const paged = usePagedRows(rows);
  const totalValue = sumFils(rows.map((r) => r.value));
  const itemId = params.get('item') ?? '';
  if (itemId) {
    return <ItemActivityView itemId={itemId} from={from} to={to} setFrom={setFrom} setTo={setTo} backLabel="Stock report" onBack={() => setParams({}, { replace: true })} />;
  }

  const onExport = data && (() =>
    downloadCsv(`stock_${from}_${to}`, [
      ['Code', 'Item (English)', 'Item (Arabic)', 'UOM', 'Opening', 'Received', 'Issued', 'Closing', 'Avg cost', 'Value'],
      ...rows.map((r) => [
        r.code, r.nameEn, r.nameAr, r.uom, qtyString(r.opening), qtyString(r.received), qtyString(r.issued),
        qtyString(r.closing), toKwdString(r.avgCost), toKwdString(r.value),
      ]),
      ['', 'Total value', '', '', '', '', '', '', '', toKwdString(totalValue)],
    ]));

  return (
    <ReportCard title="Stock Report" subtitle={`Movements ${formatDate(from)} to ${formatDate(to)}`} controls={<DateRange from={from} to={to} setFrom={setFrom} setTo={setTo} />} onExport={onExport}>
      {isLoading ? <Loading /> : error || !data ? <Failed error={error} onRetry={refetch} /> : rows.length === 0 ? (
        <Empty>No stock items to report yet.</Empty>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[1000px] text-sm tabular-nums">
            <thead>
              <tr>
                <th className={TH}>Code</th>
                <th className={TH}>Item (English)</th>
                <th className={cn(TH, 'text-right')}>Item (Arabic)</th>
                <th className={cn(TH, 'text-right')}>Opening</th>
                <th className={cn(TH, 'text-right')}>Received</th>
                <th className={cn(TH, 'text-right')}>Issued</th>
                <th className={cn(TH, 'text-right')}>Closing</th>
                <th className={cn(TH, 'text-right')}>Avg cost</th>
                <th className={cn(TH, 'text-right')}>Value</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={r.itemId} className={cn('cursor-pointer hover:bg-surface-50', paged.rowClass(i))} onClick={() => setParams({ item: r.itemId })}>
                  <td className={cn(TD, 'whitespace-nowrap font-mono text-xs text-surface-500')}>{r.code}</td>
                  <td className={cn(TD, 'font-medium')}>{r.nameEn}</td>
                  <td className={cn(TD, 'text-right')}><ArabicText>{r.nameAr}</ArabicText></td>
                  <td className={cn(TD, 'text-right')}><QtyText value={r.opening} uom={r.uom} /></td>
                  <td className={cn(TD, 'text-right')}><QtyText value={r.received} uom={r.uom} /></td>
                  <td className={cn(TD, 'text-right')}><QtyText value={r.issued} uom={r.uom} /></td>
                  <td className={cn(TD, 'text-right font-semibold')}><QtyText value={r.closing} uom={r.uom} /></td>
                  <td className={cn(TD, 'text-right')}><Kwd value={r.avgCost} muted /></td>
                  <td className={cn(TD, 'text-right font-semibold')}><Kwd value={r.value} /></td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="bg-surface-50 font-semibold">
                <td className={TH} colSpan={8}>Total value</td>
                <td className={cn(TH, 'text-right')}><Kwd value={totalValue} code /></td>
              </tr>
            </tfoot>
          </table>
          <Pagination {...paged.pagination} />
        </div>
      )}
    </ReportCard>
  );
}

// ── Item drill-down: vendors and customers of one item ───────────────────────

/** One line per vendor or customer: quantity, average rate, amount and the last document date, biggest first. */
function PartySummary({ title, partyLabel, rateLabel, rows, uom }: { title: string; partyLabel: string; rateLabel: string; rows: ItemActivityRow[]; uom: string }) {
  const byParty = new Map<string, { name: string; code: string; qty: number; amount: number; last: string }>();
  for (const r of rows) {
    const p = byParty.get(r.partyId) ?? { name: r.partyName, code: r.partyCode, qty: 0, amount: 0, last: r.date };
    p.qty += r.qty;
    p.amount += r.amount;
    if (r.date > p.last) p.last = r.date;
    byParty.set(r.partyId, p);
  }
  const parties = [...byParty.values()].sort((a, b) => b.amount - a.amount);
  return (
    <section className="min-w-0">
      <h3 className="mb-1.5 text-sm font-semibold text-surface-900">{title}</h3>
      {parties.length === 0 ? (
        <p className="rounded-lg bg-surface-50 px-3 py-2 text-sm text-surface-400">None in this period.</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-surface-200">
          <table className="w-full text-sm tabular-nums">
            <thead>
              <tr>
                <th className={TH}>{partyLabel}</th><th className={cn(TH, 'text-right')}>Qty ({uom})</th>
                <th className={cn(TH, 'text-right')}>Avg {rateLabel.toLowerCase()}</th><th className={cn(TH, 'text-right')}>Amount</th>
              </tr>
            </thead>
            <tbody>
              {parties.map((p) => (
                <tr key={p.code}>
                  <td className={TD}><span className="block font-medium">{p.name}</span><span className="block text-xs text-surface-400"><span className="font-mono">{p.code}</span> · last {formatDate(p.last)}</span></td>
                  <td className={cn(TD, 'text-right')}><QtyText value={p.qty} /></td>
                  <td className={cn(TD, 'text-right')}>{p.qty ? <Kwd value={Math.round((p.amount * 1000) / p.qty)} muted /> : '-'}</td>
                  <td className={cn(TD, 'text-right font-medium')}><Kwd value={p.amount} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function ItemActivityTable({ title, partyLabel, rows, uom, qty, amount, rateLabel, avg, empty }: {
  title: string; partyLabel: string; rows: ItemActivityRow[]; uom: string; qty: number; amount: Fils; rateLabel: string; avg?: Fils; empty: string;
}) {
  const navigate = useNavigate();
  const parties = new Set(rows.map((r) => r.partyId)).size;
  return (
    <section className="min-w-0">
      <div className="mb-1.5 flex items-baseline justify-between gap-4">
        <h3 className="text-sm font-semibold text-surface-900">{title}</h3>
        <p className="text-xs text-surface-400">{rows.length ? `${parties} ${partyLabel.toLowerCase()}${parties === 1 ? '' : 's'} · ${rows.length} line${rows.length === 1 ? '' : 's'}` : ''}</p>
      </div>
      {rows.length === 0 ? (
        <p className="rounded-lg bg-surface-50 px-3 py-2 text-sm text-surface-400">{empty}</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-surface-200">
          <table className="w-full min-w-[720px] text-sm tabular-nums">
            <thead>
              <tr>
                <th className={TH}>Date</th><th className={TH}>Document</th><th className={TH}>{partyLabel}</th>
                <th className={cn(TH, 'text-right')}>Qty</th><th className={cn(TH, 'text-right')}>{rateLabel}</th><th className={cn(TH, 'text-right')}>Amount</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => {
                const to = sourcePath(r.docType, r.documentId);
                const isReturn = r.qty < 0;
                return (
                  <tr key={i} className={to ? 'cursor-pointer hover:bg-surface-50' : undefined} onClick={to ? () => navigate(to) : undefined}>
                    <td className={cn(TD, 'whitespace-nowrap')}>{formatDate(r.date)}</td>
                    <td className={cn(TD, 'whitespace-nowrap font-medium', to && 'text-brand-600')}>
                      {r.number}{isReturn && <span className="ml-1.5 text-xs font-normal text-surface-400">return</span>}
                    </td>
                    <td className={TD}>{r.partyName}<span className="ml-1.5 font-mono text-xs text-surface-400">{r.partyCode}</span></td>
                    <td className={cn(TD, 'text-right')}><QtyText value={r.qty} /></td>
                    <td className={cn(TD, 'text-right')}><Kwd value={r.rate} muted /></td>
                    <td className={cn(TD, 'text-right font-medium')}><Kwd value={r.amount} /></td>
                  </tr>
                );
              })}
            </tbody>
            <tfoot>
              <tr className="bg-surface-50 font-semibold">
                <td className={TH} colSpan={3}>Total{avg !== undefined && <span className="ml-2 text-xs font-normal text-surface-500">average {rateLabel.toLowerCase()} {formatKwd(avg)}</span>}</td>
                <td className={cn(TH, 'text-right')}><QtyText value={qty} uom={uom} /></td>
                <td className={TH} />
                <td className={cn(TH, 'text-right')}><Kwd value={amount} /></td>
              </tr>
            </tfoot>
          </table>
        </div>
      )}
    </section>
  );
}

/**
 * One item from the Stock or Sales by item report: who supplied it (bills, less purchase returns) and who bought it
 * (invoices, less credit notes) in the period, side by side, with averages and (when allowed) the margin.
 */
function ItemActivityView({ itemId, from, to, setFrom, setTo, backLabel, onBack }: {
  itemId: string; from: string; to: string; setFrom: (v: string) => void; setTo: (v: string) => void; backLabel: string; onBack: () => void;
}) {
  const navigate = useNavigate();
  const { data, isLoading, error, refetch } = useItemActivity(itemId, { from, to });

  const onExport = data && (() => {
    const lines = (side: string, rows: ItemActivityRow[]) => rows.map((r) => [side, r.date, r.number, r.partyCode, r.partyName, qtyString(r.qty), toKwdString(r.rate), toKwdString(r.amount)]);
    downloadCsv(`item-${data.code}_${from}_${to}`, [
      [`${data.code} ${data.nameEn}`, `${from} to ${to}`],
      ['Side', 'Date', 'Document', 'Party code', 'Party', 'Qty', 'Rate', 'Amount (KWD)'],
      ...lines('Purchased from', data.purchases),
      ['Purchased', '', '', '', 'Total', qtyString(data.purchasedQty), data.avgCost !== undefined ? toKwdString(data.avgCost) : '', toKwdString(data.purchasedAmount)],
      ...lines('Sold to', data.sales),
      ['Sold', '', '', '', 'Total', qtyString(data.soldQty), data.avgPrice !== undefined ? toKwdString(data.avgPrice) : '', toKwdString(data.soldAmount)],
      ...(data.margin !== undefined ? [['Margin', '', '', '', '', '', '', toKwdString(data.margin)]] : []),
    ]);
  });

  return (
    <ReportCard title={data ? `${data.code} · ${data.nameEn}` : 'Item'} subtitle={`Purchases and sales ${formatDate(from)} to ${formatDate(to)}`} onExport={onExport}
      controls={<>
        <div className="flex flex-wrap gap-2 print:hidden">
          <Button variant="outline" size="sm" onClick={onBack}>Back to {backLabel.toLowerCase()}</Button>
          <Button variant="outline" size="sm" onClick={() => navigate(`${ACC}/inventory/items/${itemId}`)}>Stock ledger</Button>
        </div>
        <DateRange from={from} to={to} setFrom={setFrom} setTo={setTo} />
      </>}>
      {isLoading ? <Loading /> : error || !data ? <Failed error={error} onRetry={refetch} /> : <ItemActivityBody data={data} />}
    </ReportCard>
  );
}

function ItemActivityBody({ data }: { data: ItemActivity }) {
  const cards: Array<{ label: string; value: React.ReactNode; sub?: React.ReactNode; tone?: boolean }> = [
    { label: 'Purchased', value: <Kwd value={data.purchasedAmount} />, sub: <QtyText value={data.purchasedQty} uom={data.uom} /> },
    { label: 'Average cost', value: data.avgCost !== undefined ? <Kwd value={data.avgCost} /> : '-', sub: 'per unit' },
    { label: 'Sold', value: <Kwd value={data.soldAmount} />, sub: <QtyText value={data.soldQty} uom={data.uom} /> },
    { label: 'Average selling price', value: data.avgPrice !== undefined ? <Kwd value={data.avgPrice} /> : '-', sub: 'per unit' },
    ...(data.margin !== undefined ? [{ label: 'Margin', value: <Kwd value={data.margin} />, sub: `${marginPercent(data.margin, data.soldAmount)} of sales`, tone: true }] : []),
  ];
  return (
    <div className="space-y-6 px-4 pb-5 pt-1">
      {data.nameAr && <ArabicText className="block text-left text-sm text-surface-600">{data.nameAr}</ArabicText>}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5 print:grid-cols-5">
        {cards.map((c) => (
          <div key={c.label} className={cn('min-w-0 rounded-lg border px-3 py-2.5', c.tone ? 'border-brand-200 bg-brand-50' : 'border-surface-200')}>
            <p className={cn('text-xs', c.tone ? 'text-brand-700' : 'text-surface-500')}>{c.label}</p>
            <p className="mt-0.5 whitespace-nowrap font-semibold tabular-nums text-surface-900">{c.value}</p>
            {c.sub && <p className="mt-0.5 text-xs text-surface-500">{c.sub}</p>}
          </div>
        ))}
      </div>
      {/* Vendors and customers side by side, then every document line. */}
      <div className="grid gap-6 lg:grid-cols-2 print:grid-cols-2">
        <PartySummary title="Vendors (supplied by)" partyLabel="Vendor" rateLabel="Cost" rows={data.purchases} uom={data.uom} />
        <PartySummary title="Customers (sold to)" partyLabel="Customer" rateLabel="Price" rows={data.sales} uom={data.uom} />
      </div>
      <div className="space-y-6">
        <ItemActivityTable title="Purchased from (vendors)" partyLabel="Vendor" rows={data.purchases} uom={data.uom} qty={data.purchasedQty}
          amount={data.purchasedAmount} rateLabel="Cost" avg={data.avgCost} empty="No purchase bills for this item in the period." />
        <ItemActivityTable title="Sold to (customers)" partyLabel="Customer" rows={data.sales} uom={data.uom} qty={data.soldQty}
          amount={data.soldAmount} rateLabel="Price" avg={data.avgPrice} empty="No sales invoices for this item in the period." />
      </div>
      <p className="text-xs text-surface-500">Posted documents only; returns are shown as negative lines and reduce the totals. Imported opening documents are excluded.</p>
    </div>
  );
}

// ── Sales and purchase analysis ──────────────────────────────────────────────

const SIDE_OPTIONS = [
  { label: 'Sales', value: 'sales' },
  { label: 'Purchases', value: 'purchases' },
];

function AnalysisReport() {
  const [params, setParams] = useSearchParams();
  const { canSeeMargin } = useAccountsAccess();
  const [side, setSide] = useState<'sales' | 'purchases'>('sales');
  const [by, setBy] = useState<'party' | 'item'>('party');
  const [from, setFrom] = useState(yearStart);
  const [to, setTo] = useState(todayISO);
  const { data, isLoading, error, refetch } = useAnalysis({ side, by, from, to });
  const rows = data ?? [];
  const paged = usePagedRows(rows);
  const byItem = by === 'item';
  const showMargin = side === 'sales' && canSeeMargin;
  const partyLabel = side === 'sales' ? 'Customer' : 'Vendor';
  const countLabel = byItem ? (side === 'sales' ? 'Invoices containing it' : 'Bills containing it') : 'Documents';
  const itemId = params.get('item') ?? '';
  const totals = {
    count: rows.reduce((a, r) => a + r.count, 0),
    amount: sumFils(rows.map((r) => r.amount)),
    cost: sumFils(rows.map((r) => r.cost ?? 0)),
    margin: sumFils(rows.map((r) => r.margin ?? 0)),
  };

  const onExport = data && (() =>
    downloadCsv(`${side}-by-${byItem ? 'item' : partyLabel.toLowerCase()}_${from}_${to}`, [
      ['Name', 'Code', countLabel, ...(byItem ? ['Qty'] : []), 'Amount', ...(showMargin ? ['Cost', 'Margin', 'Margin %'] : [])],
      ...rows.map((r) => [
        r.label, r.sub ?? '', r.count, ...(byItem ? [qtyString(r.qty ?? 0)] : []), toKwdString(r.amount),
        ...(showMargin ? [toKwdString(r.cost ?? 0), toKwdString(r.margin ?? 0), marginPercent(r.margin ?? 0, r.amount)] : []),
      ]),
      ['Total', '', totals.count, ...(byItem ? [''] : []), toKwdString(totals.amount),
        ...(showMargin ? [toKwdString(totals.cost), toKwdString(totals.margin), marginPercent(totals.margin, totals.amount)] : [])],
    ]));

  if (itemId) {
    return <ItemActivityView itemId={itemId} from={from} to={to} setFrom={setFrom} setTo={setTo}
      backLabel={`${side === 'sales' ? 'Sales' : 'Purchases'} by item`} onBack={() => setParams({}, { replace: true })} />;
  }

  return (
    <ReportCard
      title={`${side === 'sales' ? 'Sales' : 'Purchases'} by ${byItem ? 'item' : partyLabel.toLowerCase()}`}
      subtitle={`${formatDate(from)} to ${formatDate(to)}`}
      controls={
        <>
          <div className="w-full sm:w-40">
            <Select label="Report" options={SIDE_OPTIONS} value={side} onChange={(e) => setSide(e.target.value as 'sales' | 'purchases')} />
          </div>
          <div className="w-full sm:w-44">
            <Select
              label="Group by"
              options={[{ label: `By ${partyLabel.toLowerCase()}`, value: 'party' }, { label: 'By item', value: 'item' }]}
              value={by}
              onChange={(e) => setBy(e.target.value as 'party' | 'item')}
            />
          </div>
          <DateRange from={from} to={to} setFrom={setFrom} setTo={setTo} />
        </>
      }
      onExport={onExport}
    >
      {isLoading ? <Loading /> : error || !data ? <Failed error={error} onRetry={refetch} /> : rows.length === 0 ? (
        <Empty>No posted {side === 'sales' ? 'invoices' : 'bills'} in this period.</Empty>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[720px] text-sm tabular-nums">
            <thead>
              <tr>
                <th className={TH}>Name</th>
                <th className={TH}>Code</th>
                <th className={cn(TH, 'text-right')}>{countLabel}</th>
                {byItem && <th className={cn(TH, 'text-right')}>Qty</th>}
                <th className={cn(TH, 'text-right')}>Amount</th>
                {showMargin && <th className={cn(TH, 'text-right')}>Cost</th>}
                {showMargin && <th className={cn(TH, 'text-right')}>Margin</th>}
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={r.key} className={cn(paged.rowClass(i), byItem && 'cursor-pointer hover:bg-surface-50')}
                  onClick={byItem ? () => setParams({ item: r.key }) : undefined}>
                  <td className={cn(TD, 'font-medium')}>{r.label}</td>
                  <td className={cn(TD, 'font-mono text-xs text-surface-500')}>{r.sub}</td>
                  <td className={cn(TD, 'text-right')}>{r.count}</td>
                  {byItem && <td className={cn(TD, 'text-right')}><QtyText value={r.qty ?? 0} /></td>}
                  <td className={cn(TD, 'text-right font-semibold')}><Kwd value={r.amount} /></td>
                  {showMargin && <td className={cn(TD, 'text-right')}><Kwd value={r.cost ?? 0} muted /></td>}
                  {showMargin && (
                    <td className={cn(TD, 'text-right')}>
                      <Kwd value={r.margin ?? 0} /> <span className="text-xs text-surface-400">{marginPercent(r.margin ?? 0, r.amount)}</span>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="bg-surface-50 font-semibold">
                <td className={TH} colSpan={2}>Total</td>
                <td className={cn(TH, 'text-right')}>{totals.count}</td>
                {byItem && <td className={TH} />}
                <td className={cn(TH, 'text-right')}><Kwd value={totals.amount} code /></td>
                {showMargin && <td className={cn(TH, 'text-right')}><Kwd value={totals.cost} /></td>}
                {showMargin && (
                  <td className={cn(TH, 'text-right')}>
                    <Kwd value={totals.margin} /> <span className="text-xs text-surface-400">{marginPercent(totals.margin, totals.amount)}</span>
                  </td>
                )}
              </tr>
            </tfoot>
          </table>
          <Pagination {...paged.pagination} />
        </div>
      )}
      <p className="px-4 py-3 text-xs text-surface-500">Net of credit notes / purchase returns. Imported opening documents are excluded.</p>
    </ReportCard>
  );
}
