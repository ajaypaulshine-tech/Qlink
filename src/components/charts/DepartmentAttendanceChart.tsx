interface DepartmentRow {
  dept: string;
  present: number;
  total: number;
}

interface DepartmentAttendanceChartProps {
  data: DepartmentRow[];
}

/**
 * Today's attendance per department as a table, best rate first: headcount, present, not in, and the rate with a
 * small bar in one neutral colour (the length carries the value).
 */
export function DepartmentAttendanceChart({ data }: DepartmentAttendanceChartProps) {
  if (!data.length) {
    return <p className="px-5 py-8 text-center text-sm text-surface-400">No department data available</p>;
  }

  const pct = (r: DepartmentRow) => (r.total > 0 ? Math.round((r.present / r.total) * 100) : 0);
  const sorted = [...data].sort((a, b) => pct(b) - pct(a) || b.total - a.total);
  const th = 'px-5 py-2.5 text-xs font-semibold uppercase tracking-wider text-surface-500';

  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[520px] text-sm tabular-nums">
        <thead className="border-b border-surface-200 bg-surface-50">
          <tr>
            <th className={`${th} text-left`}>Department</th>
            <th className={`${th} text-right`}>Headcount</th>
            <th className={`${th} text-right`}>Present</th>
            <th className={`${th} text-right`}>Not in</th>
            <th className={`${th} w-[34%] text-left`}>Attendance</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-surface-100">
          {sorted.map((row) => {
            const rate = pct(row);
            return (
              <tr key={row.dept}>
                <td className="px-5 py-3 font-medium text-surface-800">{row.dept}</td>
                <td className="px-5 py-3 text-right text-surface-600">{row.total}</td>
                <td className="px-5 py-3 text-right text-surface-900">{row.present}</td>
                <td className="px-5 py-3 text-right text-surface-600">{Math.max(row.total - row.present, 0)}</td>
                <td className="px-5 py-3">
                  <div className="flex items-center gap-3">
                    <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-surface-100">
                      <div className="h-full rounded-full bg-surface-500" style={{ width: `${rate}%` }} />
                    </div>
                    <span className="w-10 text-right font-semibold text-surface-900">{rate}%</span>
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
