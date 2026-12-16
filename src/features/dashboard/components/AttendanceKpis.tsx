import { ArrowDownRight, ArrowUpRight } from 'lucide-react';
import { Card } from '@/components/ui/Card';
import { useChartTheme } from '@/components/charts/useChartTheme';

type Status = 'PRESENT' | 'LATE' | 'ABSENT';

interface DayCounts {
  present: number;
  absent: number;
  late: number;
}

interface AttendanceKpisProps {
  loading?: boolean;
  total: number;
  present: number;
  late: number;
  absent: number;
  /** The last seven days, today last: yesterday gives the comparison under "Present". */
  trend: DayCounts[];
  /** Under the headcount, e.g. "3 sub companies · 5 devices". */
  headcountNote: string;
  onSelect: (status?: Status) => void;
}

const pct = (n: number, of: number) => (of > 0 ? Math.round((n / of) * 100) : 0);

/**
 * One strip of the day's key figures: headcount, present, late, absent and not recorded. Each figure opens the
 * attendance list for today; present compares with yesterday when yesterday has records.
 */
export function AttendanceKpis({ loading, total, present, late, absent, trend, headcountNote, onSelect }: AttendanceKpisProps) {
  const c = useChartTheme();
  const yesterday = trend.length > 1 ? trend[trend.length - 2] : undefined;
  const delta = yesterday && yesterday.present + yesterday.absent > 0 ? present - yesterday.present : undefined;
  const notRecorded = Math.max(total - present - absent, 0);

  const cells: Array<{ label: string; value: number; note: React.ReactNode; color?: string; status?: Status | 'ALL' }> = [
    { label: 'Headcount', value: total, note: headcountNote, status: 'ALL' },
    {
      label: 'Present',
      value: present,
      color: c.status.onTime,
      status: 'PRESENT',
      note: (
        <span className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
          <span className="whitespace-nowrap">{pct(present, total)}% attendance</span>
          {delta !== undefined && delta !== 0 && (
            <span className={`flex items-center whitespace-nowrap font-medium ${delta > 0 ? 'text-success-700' : 'text-danger-700'}`}>
              {delta > 0 ? <ArrowUpRight className="h-3.5 w-3.5" /> : <ArrowDownRight className="h-3.5 w-3.5" />}
              {Math.abs(delta)} vs yesterday
            </span>
          )}
        </span>
      ),
    },
    { label: 'Late', value: late, color: c.status.late, status: 'LATE', note: `${pct(late, present)}% of those present` },
    { label: 'Absent', value: absent, color: c.status.absent, status: 'ABSENT', note: `${pct(absent, total)}% of headcount` },
    { label: 'Not recorded', value: notRecorded, color: c.status.none, note: 'No punch yet today' },
  ];

  return (
    <Card className="overflow-hidden">
      <dl className="grid grid-cols-2 divide-surface-200 sm:grid-cols-3 lg:grid-cols-5 lg:divide-x">
        {cells.map((cell) => {
          const body = (
            <>
              <dt className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-surface-500">
                {cell.color && <span className="h-2 w-2 rounded-full" style={{ backgroundColor: cell.color }} />}
                {cell.label}
              </dt>
              <dd className="mt-2 text-3xl font-semibold tabular-nums tracking-tight text-surface-900">{loading ? '-' : cell.value}</dd>
              <dd className="mt-1 text-xs text-surface-500">{loading ? ' ' : cell.note}</dd>
            </>
          );
          const box = 'flex h-full w-full flex-col items-start justify-start border-b border-surface-200 px-5 py-4 text-left lg:border-b-0';
          return cell.status ? (
            <button key={cell.label} type="button" onClick={() => onSelect(cell.status === 'ALL' ? undefined : cell.status)}
              className={`${box} transition-colors hover:bg-surface-50`}>{body}</button>
          ) : <div key={cell.label} className={box}>{body}</div>;
        })}
      </dl>
    </Card>
  );
}
