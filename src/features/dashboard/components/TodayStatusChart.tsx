import { PieChart, Pie, Cell, ResponsiveContainer } from 'recharts';
import { useChartTheme } from '@/components/charts/useChartTheme';

interface TodayStatusChartProps {
  total: number;
  /** Everyone who attended today, late arrivals included. */
  present: number;
  late: number;
  absent: number;
}

/** Today split four ways as a ring, the attendance rate in the middle and a count and share beside each label. */
export function TodayStatusChart({ total, present, late, absent }: TodayStatusChartProps) {
  const c = useChartTheme();
  const lateIn = Math.min(late, present);
  const parts = [
    { label: 'On time', value: present - lateIn, color: c.status.onTime },
    { label: 'Late', value: lateIn, color: c.status.late },
    { label: 'Absent', value: absent, color: c.status.absent },
    { label: 'Not recorded', value: Math.max(total - present - absent, 0), color: c.status.none },
  ];
  const base = parts.reduce((n, p) => n + p.value, 0);
  const share = (n: number) => (base > 0 ? Math.round((n / base) * 100) : 0);

  return (
    <div className="flex flex-col items-center gap-6 sm:flex-row xl:flex-col 2xl:flex-row">
      <div className="relative h-44 w-44 flex-shrink-0">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie data={base ? parts : [{ label: 'None', value: 1, color: c.status.none }]} dataKey="value" nameKey="label"
              innerRadius="72%" outerRadius="100%" startAngle={90} endAngle={-270} stroke={c.surface} strokeWidth={2} isAnimationActive={false}>
              {(base ? parts : [{ label: 'None', color: c.status.none }]).map((p) => <Cell key={p.label} fill={p.color} />)}
            </Pie>
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 grid place-items-center text-center">
          <div>
            <p className="text-3xl font-semibold tabular-nums text-surface-900">{base ? `${share(present)}%` : '-'}</p>
            <p className="text-xs text-surface-500">attendance</p>
          </div>
        </div>
      </div>

      <table className="w-full text-sm">
        <tbody className="divide-y divide-surface-100">
          {parts.map((p) => (
            <tr key={p.label}>
              <td className="py-2.5">
                <span className="flex items-center gap-2.5 text-surface-700">
                  <span className="h-2.5 w-2.5 rounded-sm" style={{ backgroundColor: p.color }} />
                  {p.label}
                </span>
              </td>
              <td className="py-2.5 text-right font-semibold tabular-nums text-surface-900">{p.value}</td>
              <td className="w-14 py-2.5 text-right text-xs tabular-nums text-surface-500">{share(p.value)}%</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
