import { useNavigate } from 'react-router-dom';
import { Banknote, Boxes, HandCoins, Landmark, Receipt, ShoppingCart, TrendingUp, Wallet } from 'lucide-react';
import { PageHeader } from '@/components/common/PageHeader';
import { Card, CardBody, CardHeader } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { StatCard } from '@/components/ui/StatCard';
import { FieldsSkeleton, ChartSkeleton } from '@/components/ui/Skeleton';
import { AppLoader } from '@/components/feedback/PageLoader';
import { BarChart } from '@/components/charts/BarChart';
import { useChartTheme } from '@/components/charts/useChartTheme';
import { ErrorState } from '@/components/feedback/ErrorState';
import { formatDate } from '@/utils/date';
import { formatKwd } from '@/lib/money';
import { useFeatureAccess } from '@/features/modules/hooks/useModules';
import { useAccountsDashboard } from '../hooks/useAccounts';
import { useAccountsAccess } from '../hooks/useAccountsAccess';
import { Kwd } from '../components/Money';
import { ACC } from '../components/shared';

/** Accounts at a glance: cash, what is owed both ways, stock, this month's trading and what needs attention. */
export function AccountsDashboardPage() {
  const navigate = useNavigate();
  const access = useFeatureAccess();
  const { canManage } = useAccountsAccess();
  const chart = useChartTheme();
  const { data: d, isLoading, error, refetch } = useAccountsDashboard();
  const has = (f: Parameters<typeof access.isFeatureEnabled>[0]) => access.isFeatureEnabled(f);
  const go = (path: string, feature: Parameters<typeof access.isFeatureEnabled>[0]) => (has(feature) ? () => navigate(path) : undefined);

  if (error) return <div className="page-container"><ErrorState title="Could not load the dashboard" message={(error as Error).message} onRetry={refetch} /></div>;

  const month = new Date().toLocaleDateString('en', { month: 'long' });
  return (
    <div className="page-container">
      <PageHeader title="Accounts overview" subtitle={`Cash, receivables, payables and ${month} trading in KWD`} breadcrumbs={[{ label: 'Accounts' }, { label: 'Dashboard' }]}
        action={canManage && (
          <div className="flex flex-wrap gap-2">
            {has('accounts.sales') && <Button variant="outline" leftIcon={<Receipt className="h-4 w-4" />} onClick={() => navigate(`${ACC}/sales/invoices/new`)}>New invoice</Button>}
            {has('accounts.purchases') && <Button variant="outline" leftIcon={<ShoppingCart className="h-4 w-4" />} onClick={() => navigate(`${ACC}/purchases/bills/new`)}>New bill</Button>}
            {has('accounts.sales') && <Button leftIcon={<HandCoins className="h-4 w-4" />} onClick={() => navigate(`${ACC}/sales/receipts/new`)}>Record receipt</Button>}
          </div>
        )} />

      {isLoading || !d ? (
        <div className="grid min-h-[140px] place-items-center" role="status" aria-label="Loading"><AppLoader /></div>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard title="Cash & bank" value={formatKwd(d.cashAndBank)} icon={<Landmark className="h-4 w-4" />} color="blue" subtitle="All cash and bank accounts" onClick={go(`${ACC}/banking/accounts`, 'accounts.banking')} />
          <StatCard title="Customers owe" value={formatKwd(d.receivables)} icon={<Wallet className="h-4 w-4" />} color={d.receivablesOverdue ? 'yellow' : 'green'}
            subtitle={d.receivablesOverdue ? `${formatKwd(d.receivablesOverdue)} overdue` : 'Nothing overdue'} onClick={go(`${ACC}/sales/customers`, 'accounts.sales')} />
          <StatCard title="We owe vendors" value={formatKwd(d.payables)} icon={<Banknote className="h-4 w-4" />} color={d.payablesDueSoon ? 'red' : 'purple'}
            subtitle={d.payablesDueSoon ? `${formatKwd(d.payablesDueSoon)} due within 7 days` : 'Nothing due this week'} onClick={go(`${ACC}/purchases/vendors`, 'accounts.purchases')} />
          <StatCard title="Stock value" value={formatKwd(d.stockValue)} icon={<Boxes className="h-4 w-4" />} color="cyan" subtitle="At average cost" onClick={go(`${ACC}/inventory`, 'accounts.inventory')} />
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader title="Sales, purchases and profit" subtitle="Last 6 months, KWD" />
          <CardBody>
            {d ? (
              <BarChart data={d.trend} xAxisKey="month" height={260} bars={[
                { dataKey: 'sales', color: chart.accent, name: 'Sales' },
                { dataKey: 'purchases', color: '#94a3b8', name: 'Purchases' },
                { dataKey: 'profit', color: '#22c55e', name: 'Net profit' },
              ]} />
            ) : <ChartSkeleton />}
          </CardBody>
        </Card>
        <Card>
          <CardHeader title={`${month} so far`} />
          <CardBody className="space-y-3 text-sm">
            {d ? (
              <>
                <Row label="Sales" value={d.monthSales} />
                <Row label="Purchases (bills)" value={d.monthPurchases} />
                <Row label="Gross profit" value={d.monthGrossProfit} strong />
                <div className="flex items-center justify-between rounded-xl bg-surface-50 px-3 py-2.5">
                  <span className="flex items-center gap-2 font-medium text-surface-700"><TrendingUp className="h-4 w-4" /> Net profit</span>
                  <Kwd value={d.monthNetProfit} code className={d.monthNetProfit < 0 ? 'text-danger-600 font-semibold' : 'text-success-700 font-semibold'} />
                </div>
                {has('accounts.reports') && <Button variant="ghost" size="sm" className="w-full" onClick={() => navigate(`${ACC}/reports/pl`)}>Open profit & loss</Button>}
              </>
            ) : <FieldsSkeleton rows={4} />}
          </CardBody>
        </Card>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <ListCard title="Overdue invoices" empty="No overdue invoices"
          rows={(d?.overdueInvoices ?? []).map((o) => ({ id: o.id, label: o.number, sub: `${o.party} · ${o.daysOverdue} days overdue`, amount: o.balance, to: `${ACC}/sales/invoices/${o.id}` }))}
          onOpen={has('accounts.sales') ? navigate : undefined} />
        <ListCard title="Bills overdue or due within 7 days" empty="Nothing due this week"
          rows={(d?.billsDueSoon ?? []).map((o) => ({ id: o.id, label: o.number, sub: o.daysOverdue ? `${o.party} · ${o.daysOverdue} days overdue` : `${o.party} · due ${formatDate(o.dueDate)}`, amount: o.balance, to: `${ACC}/purchases/bills/${o.id}` }))}
          onOpen={has('accounts.purchases') ? navigate : undefined} />
        <ListCard title="Top debtors" empty="No customer owes anything"
          rows={(d?.topDebtors ?? []).map((c) => ({ id: c.id, label: c.name, sub: '', amount: c.balance, to: `${ACC}/sales/customers/${c.id}` }))}
          onOpen={has('accounts.sales') ? navigate : undefined} />
      </div>
    </div>
  );
}

function Row({ label, value, strong }: { label: string; value: number; strong?: boolean }) {
  return (
    <div className={`flex justify-between ${strong ? 'font-semibold text-surface-900' : 'text-surface-600'}`}>
      <span>{label}</span><Kwd value={value} />
    </div>
  );
}

function ListCard({ title, rows, empty, onOpen }: {
  title: string;
  empty: string;
  rows: Array<{ id: string; label: string; sub: string; amount: number; to: string }>;
  onOpen?: (to: string) => void;
}) {
  return (
    <Card>
      <CardHeader title={title} />
      <CardBody className="divide-y divide-surface-100 py-0">
        {rows.length === 0 && <p className="py-4 text-sm text-surface-400">{empty}</p>}
        {rows.map((r) => (
          <button key={r.id} type="button" disabled={!onOpen} onClick={() => onOpen?.(r.to)}
            className="flex w-full items-center justify-between gap-3 py-2.5 text-left text-sm enabled:hover:text-brand-600">
            <span className="min-w-0"><span className="block truncate font-medium">{r.label}</span>{r.sub && <span className="block truncate text-xs text-surface-400">{r.sub}</span>}</span>
            <Kwd value={r.amount} />
          </button>
        ))}
      </CardBody>
    </Card>
  );
}
