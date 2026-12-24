import { ResponsiveContainer, BarChart, Bar, Rectangle, XAxis, YAxis, Tooltip, type RectangleProps, type TooltipProps } from 'recharts';
import { useChartTheme } from './useChartTheme';

interface TrendDataPoint {
  date: string;
  /** Everyone who attended, late arrivals included. */
  present: number;
  absent: number;
  late: number;
}

interface AttendanceTrendChartProps {
  data: TrendDataPoint[];
  height?: number;
}

/** The three parts of a day, bottom to top. They never overlap, so the column is everyone recorded that day. */
const SERIES = [
  { key: 'onTime', label: 'On time' },
  { key: 'late', label: 'Late' },
  { key: 'absent', label: 'Absent' },
] as const;
type SeriesKey = (typeof SERIES)[number]['key'];

interface Day {
  date: string;
  onTime: number;
  late: number;
  absent: number;
  recorded: number;
}

const rate = (attended: number, recorded: number) => (recorded > 0 ? Math.round((attended / recorded) * 100) : 0);

function toDays(data: TrendDataPoint[]): Day[] {
  return data.map((d) => {
    const late = Math.min(d.late, d.present);
    return { date: d.date, onTime: d.present - late, late, absent: d.absent, recorded: d.present + d.absent };
  });
}

/** The key drawn on top of a day's column: only that segment gets the rounded end. */
function topKey(day: Day): SeriesKey | undefined {
  return [...SERIES].reverse().find((s) => day[s.key] > 0)?.key;
}

function DayTooltip({ active, payload, colors }: TooltipProps<number, string> & { colors: Record<SeriesKey, string> }) {
  const day = payload?.[0]?.payload as Day | undefined;
  if (!active || !day) return null;
  return (
    <div className="min-w-[170px] rounded-xl border border-surface-200 bg-card px-3.5 py-3 shadow-soft-lg">
      <p className="mb-2 text-xs font-semibold text-surface-900">{day.date}</p>
      {[...SERIES].reverse().map((s) => (
        <div key={s.key} className="mb-1 flex items-center justify-between gap-6 text-xs last:mb-0">
          <span className="flex items-center gap-1.5 text-surface-600">
            <span className="h-2 w-2 rounded-sm" style={{ backgroundColor: colors[s.key] }} />
            {s.label}
          </span>
          <span className="font-semibold tabular-nums text-surface-900">{day[s.key]}</span>
        </div>
      ))}
      <div className="mt-2 flex justify-between border-t border-surface-100 pt-2 text-xs">
        <span className="text-surface-500">Attendance</span>
        <span className="font-semibold tabular-nums text-surface-900">{rate(day.onTime + day.late, day.recorded)}%</span>
      </div>
    </div>
  );
}

/**
 * The last seven days as stacked columns: on time, late and absent. A legend above carries the week's totals,
 * so every colour has a label and a number beside it; hovering a day shows its counts and attendance rate.
 */
export function AttendanceTrendChart({ data, height = 260 }: AttendanceTrendChartProps) {
  const c = useChartTheme();
  const days = toDays(data);
  const colors: Record<SeriesKey, string> = { onTime: c.status.onTime, late: c.status.late, absent: c.status.absent };
  const totals = Object.fromEntries(SERIES.map((s) => [s.key, days.reduce((n, d) => n + d[s.key], 0)])) as Record<SeriesKey, number>;
  const recorded = totals.onTime + totals.late + totals.absent;

  return (
    <div>
      <ul className="mb-4 flex flex-wrap gap-x-6 gap-y-1.5 text-xs" aria-label="Legend, with totals for the 7 days">
        {SERIES.map((s) => (
          <li key={s.key} className="flex items-center gap-1.5 text-surface-600">
            <span className="h-2.5 w-2.5 rounded-sm" style={{ backgroundColor: colors[s.key] }} />
            {s.label}
            <span className="font-semibold tabular-nums text-surface-900">{totals[s.key]}</span>
          </li>
        ))}
        <li className="ml-auto text-surface-500">
          Week attendance <span className="font-semibold tabular-nums text-surface-900">{recorded ? `${rate(totals.onTime + totals.late, recorded)}%` : '-'}</span>
        </li>
      </ul>

      {recorded === 0 ? (
        <div className="grid place-items-center rounded-xl border border-dashed border-surface-200 text-sm text-surface-400" style={{ height }}>
          No attendance recorded in the last 7 days
        </div>
      ) : (
        <ResponsiveContainer width="100%" height={height}>
          <BarChart data={days} margin={{ top: 8, right: 0, left: 0, bottom: 0 }} barCategoryGap="22%">
            <XAxis dataKey="date" tick={{ fontSize: 11, fill: c.axis, fontWeight: 500 }} axisLine={{ stroke: c.cursorLine }} tickLine={false} dy={6} />
            <YAxis tick={{ fontSize: 11, fill: c.axis }} axisLine={false} tickLine={false} width={32} allowDecimals={false} tickCount={5} />
            <Tooltip content={<DayTooltip colors={colors} />} cursor={false} />
            {SERIES.map((s) => (
              <Bar key={s.key} dataKey={s.key} name={s.label} stackId="day" fill={colors[s.key]} maxBarSize={40}
                background={s.key === 'onTime' ? { fill: c.cursorFill, radius: 6 } : undefined}
                stroke={c.surface} strokeWidth={2} isAnimationActive={false}
                // recharts types the shape's props as unknown; they are the bar's rectangle plus its data row.
                shape={(shape: unknown) => {
                  const props = shape as RectangleProps & { payload?: Day };
                  return <Rectangle {...props} radius={props.payload && topKey(props.payload) === s.key ? [6, 6, 0, 0] : 0} />;
                }} />
            ))}
          </BarChart>
        </ResponsiveContainer>
      )}
    </div>
  );
}
