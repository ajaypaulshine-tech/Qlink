import { Fragment, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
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
import { marginPercent, sumFils, toKwdString, type Fils } from '@/lib/money';
import { cn } from '@/lib/utils';
import { formatDate, todayISO } from '@/utils/date';
import type { ReportSection } from '@/services/accounts';
import { useAgeing, useAnalysis, useBalanceSheet, useJobCosting, useProfitAndLoss, useStockReport } from '../hooks/useAccounts';
import { useAccountsAccess } from '../hooks/useAccountsAccess';
import { ArabicText, DocStatus, Kwd, QtyText } from '../components/Money';
import { ACC } from '../components/shared';
import { downloadCsv } from '../components/csv';

const TABS = [
  { id: 'pl', label: 'Profit & Loss' },
  { id: 'balance-sheet', label: 'Balance Sheet' },
  { id: 'ageing', label: 'Ageing' },
  { id: 'jobs', label: 'Job Costing' },
  { id: 'stock', label: 'Stock' },
  { id: 'analysis', label: 'Sales & Purchase Analysis' },
];

const TH = 'px-3 py-2.5 whitespace-nowrap first:pl-4 last:pr-4';
const TD = 'px-3 py-2 first:pl-4 last:pr-4';
const THEAD = 'bg-surface-50 text-left text-xs font-semibold uppercase tracking-wider text-surface-500';
const yearStart = () => `${todayISO().slice(0, 4)}-01-01`;
const qtyString = (q: number) => toKwdString(q);

/** Reports area of Accounts: financial statements, ageing, job costing, stock and analysis. */
export function AccountsReportsPage() {
  const { tab = 'pl' } = useParams<{ tab?: string }>();
  const navigate = useNavigate();

  return (
    <div className="page-container">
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
      {tab === 'stock' && <StockReportView />}
      {tab === 'analysis' && <AnalysisReport />}
    </div>
  );
}

// ── Shared pieces ────────────────────────────────────────────────────────────

function ReportCard({
  title,
  subtitle,
  controls,
  onExport,
  children,
}: {
  title: string;
  subtitle?: string;
  controls?: React.ReactNode;
  onExport?: () => void;
  children: React.ReactNode;
}) {
  return (
    <Card className="print:border-0 print:shadow-none">
      {/* Title with export and print on one row; filters in their own row below. */}
      <div className="card-header space-y-4">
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

function DateInput({ label, value, onChange, min, max }: { label: string; value: string; onChange: (v: string) => void; min?: string; max?: string }) {
  return (
    <div className="w-full sm:w-44">
      <Input label={label} type="date" value={value} min={min} max={max} onChange={(e) => e.target.value && onChange(e.target.value)} />
    </div>
  );
}

function DateRange({ from, to, setFrom, setTo }: { from: string; to: string; setFrom: (v: string) => void; setTo: (v: string) => void }) {
  return (
    <>
      <DateInput label="From" value={from} max={to} onChange={setFrom} />
      <DateInput label="To" value={to} min={from} onChange={setTo} />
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

function ProfitAndLossReport() {
  const [from, setFrom] = useState(yearStart);
  const [to, setTo] = useState(todayISO);
  const { data, isLoading, error, refetch } = useProfitAndLoss({ from, to });

  const onExport = data && (() =>
    downloadCsv(`profit-and-loss_${from}_${to}`, [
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
    <ReportCard title="Profit & Loss" subtitle={`${formatDate(from)} to ${formatDate(to)}`} controls={<DateRange from={from} to={to} setFrom={setFrom} setTo={setTo} />} onExport={onExport}>
      {isLoading ? <Loading /> : error || !data ? <Failed error={error} onRetry={refetch} /> : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[520px] text-sm tabular-nums">
            <tbody className="divide-y divide-surface-100">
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
              <tbody className="divide-y divide-surface-100">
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
            <thead className={THEAD}>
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
            <tbody className="divide-y divide-surface-100">
              {data.rows.map((r) => (
                <tr key={r.partyId} className="cursor-pointer hover:bg-surface-50" onClick={() => navigate(partyPath(r.partyId))}>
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
  const { data, isLoading, error, refetch } = useJobCosting();
  const rows = data ?? [];
  const total = (pick: (r: (typeof rows)[number]) => Fils) => sumFils(rows.map(pick));
  const totals = {
    quoted: total((r) => r.quoted),
    revenue: total((r) => r.revenue),
    materials: total((r) => r.materials),
    otherCosts: total((r) => r.otherCosts),
    profit: total((r) => r.profit),
  };

  const onExport = data && (() =>
    downloadCsv('job-costing', [
      ['Job', 'Name', 'Customer', 'Status', 'Quoted', 'Revenue', 'Materials', 'Other costs', 'Profit', 'Margin %'],
      ...rows.map((r) => [
        r.code, r.name, r.customerName, r.status, toKwdString(r.quoted), toKwdString(r.revenue),
        toKwdString(r.materials), toKwdString(r.otherCosts), toKwdString(r.profit), marginPercent(r.profit, r.revenue),
      ]),
      ['Total', '', '', '', toKwdString(totals.quoted), toKwdString(totals.revenue), toKwdString(totals.materials), toKwdString(totals.otherCosts), toKwdString(totals.profit), marginPercent(totals.profit, totals.revenue)],
    ]));

  return (
    <ReportCard title="Job Costing" subtitle="Revenue and costs booked against each job" onExport={onExport}>
      {isLoading ? <Loading /> : error || !data ? <Failed error={error} onRetry={refetch} /> : rows.length === 0 ? (
        <Empty>No jobs yet. Costs and revenue appear here once documents are tagged to a job.</Empty>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[1000px] text-sm tabular-nums">
            <thead className={THEAD}>
              <tr>
                <th className={TH}>Job</th>
                <th className={TH}>Name</th>
                <th className={TH}>Customer</th>
                <th className={TH}>Status</th>
                <th className={cn(TH, 'text-right')}>Quoted</th>
                <th className={cn(TH, 'text-right')}>Revenue</th>
                <th className={cn(TH, 'text-right')}>Materials</th>
                <th className={cn(TH, 'text-right')}>Other costs</th>
                <th className={cn(TH, 'text-right')}>Profit</th>
                <th className={cn(TH, 'text-right')}>Margin %</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-surface-100">
              {rows.map((r) => (
                <tr key={r.jobId}>
                  <td className={cn(TD, 'whitespace-nowrap font-mono text-xs text-surface-500')}>{r.code}</td>
                  <td className={cn(TD, 'font-medium')}>{r.name}</td>
                  <td className={TD}>{r.customerName}</td>
                  <td className={TD}><DocStatus status={r.status} /></td>
                  <td className={cn(TD, 'text-right')}><Kwd value={r.quoted} muted /></td>
                  <td className={cn(TD, 'text-right')}><Kwd value={r.revenue} muted /></td>
                  <td className={cn(TD, 'text-right')}><Kwd value={r.materials} muted /></td>
                  <td className={cn(TD, 'text-right')}><Kwd value={r.otherCosts} muted /></td>
                  <td className={cn(TD, 'text-right font-semibold')}><Kwd value={r.profit} /></td>
                  <td className={cn(TD, 'text-right')}>{marginPercent(r.profit, r.revenue)}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="bg-surface-50 font-semibold">
                <td className={TH} colSpan={4}>Total</td>
                <td className={cn(TH, 'text-right')}><Kwd value={totals.quoted} /></td>
                <td className={cn(TH, 'text-right')}><Kwd value={totals.revenue} /></td>
                <td className={cn(TH, 'text-right')}><Kwd value={totals.materials} /></td>
                <td className={cn(TH, 'text-right')}><Kwd value={totals.otherCosts} /></td>
                <td className={cn(TH, 'text-right')}><Kwd value={totals.profit} code /></td>
                <td className={cn(TH, 'text-right')}>{marginPercent(totals.profit, totals.revenue)}</td>
              </tr>
            </tfoot>
          </table>
        </div>
      )}
    </ReportCard>
  );
}

// ── Stock ────────────────────────────────────────────────────────────────────

function StockReportView() {
  const navigate = useNavigate();
  const [from, setFrom] = useState(yearStart);
  const [to, setTo] = useState(todayISO);
  const { data, isLoading, error, refetch } = useStockReport({ from, to });
  const rows = data ?? [];
  const totalValue = sumFils(rows.map((r) => r.value));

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
            <thead className={THEAD}>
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
            <tbody className="divide-y divide-surface-100">
              {rows.map((r) => (
                <tr key={r.itemId} className="cursor-pointer hover:bg-surface-50" onClick={() => navigate(`${ACC}/inventory/items/${r.itemId}`)}>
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
        </div>
      )}
    </ReportCard>
  );
}

// ── Sales and purchase analysis ──────────────────────────────────────────────

const SIDE_OPTIONS = [
  { label: 'Sales', value: 'sales' },
  { label: 'Purchases', value: 'purchases' },
];

function AnalysisReport() {
  const { canSeeMargin } = useAccountsAccess();
  const [side, setSide] = useState<'sales' | 'purchases'>('sales');
  const [by, setBy] = useState<'party' | 'item'>('party');
  const [from, setFrom] = useState(yearStart);
  const [to, setTo] = useState(todayISO);
  const { data, isLoading, error, refetch } = useAnalysis({ side, by, from, to });
  const rows = data ?? [];
  const byItem = by === 'item';
  const showMargin = side === 'sales' && canSeeMargin;
  const partyLabel = side === 'sales' ? 'Customer' : 'Vendor';
  const countLabel = byItem ? (side === 'sales' ? 'Invoices containing it' : 'Bills containing it') : 'Documents';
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
            <thead className={THEAD}>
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
            <tbody className="divide-y divide-surface-100">
              {rows.map((r) => (
                <tr key={r.key}>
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
        </div>
      )}
      <p className="px-4 py-3 text-xs text-surface-500">Net of credit notes / purchase returns. Imported opening documents are excluded.</p>
    </ReportCard>
  );
}
