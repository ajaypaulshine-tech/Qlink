import { CalendarDays, RefreshCw } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { Card, CardHeader, CardBody } from '@/components/ui/Card';
import { StatusBadge } from '@/components/ui/Badge';
import { Avatar } from '@/components/ui/Avatar';
import { AttendanceTrendChart } from '@/components/charts/AttendanceTrendChart';
import { DepartmentAttendanceChart } from '@/components/charts/DepartmentAttendanceChart';
import { AttendanceKpis } from '../components/AttendanceKpis';
import { TodayStatusChart } from '../components/TodayStatusChart';
import { Button } from '@/components/ui/Button';
import { PageHeader } from '@/components/common/PageHeader';
import { ChartSkeleton, FieldsSkeleton } from '@/components/ui/Skeleton';
import { useHRDashboard } from '../hooks/useDashboard';
import { useAuthStore } from '@/store/authStore';
import { formatDate, formatTime, minutesToDisplay, todayISO } from '@/utils/date';

export function HRDashboard() {
  const { user } = useAuthStore();
  const navigate = useNavigate();
  const { data, isLoading, isFetching, refetch } = useHRDashboard(user?.subCompanyId ?? '');

  const toAttendance = (status?: string) => {
    const params = new URLSearchParams({ date: todayISO() });
    if (status) params.set('status', status);
    navigate(`/hr/attendance?${params.toString()}`);
  };

  return (
    <div className="page-container">
      <PageHeader
        title="Attendance overview"
        subtitle={`${user?.subCompanyName ?? 'Sub company'} · ${formatDate(new Date(), 'EEEE, d MMMM yyyy')}`}
        breadcrumbs={[{ label: user?.companyName ?? '' }, { label: user?.subCompanyName ?? '' }, { label: 'Overview' }]}
        action={
          <div className="flex gap-2">
            <Button variant="outline" leftIcon={<RefreshCw className={`h-4 w-4 ${isFetching ? 'animate-spin' : ''}`} />} onClick={() => void refetch()}>Refresh</Button>
            <Button leftIcon={<CalendarDays className="h-4 w-4" />} onClick={() => toAttendance()}>Today's attendance</Button>
          </div>
        }
      />

      <AttendanceKpis
        loading={isLoading}
        total={data?.totalEmployees ?? 0}
        present={data?.presentToday ?? 0}
        late={data?.lateToday ?? 0}
        absent={data?.absentToday ?? 0}
        trend={data?.weeklyAttendance ?? []}
        headcountNote={`${data?.onLeave ?? 0} on leave · ${data?.earlyOut ?? 0} left early · ${data?.missingPunch ?? 0} missing punch`}
        onSelect={toAttendance}
      />

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader title="Daily attendance" subtitle="Last 7 days, employees on time, late and absent" />
          <CardBody>
            {isLoading ? <ChartSkeleton /> : <AttendanceTrendChart data={data?.weeklyAttendance ?? []} height={300} />}
          </CardBody>
        </Card>

        <Card>
          <CardHeader title="Today's status" subtitle="Share of headcount" />
          <CardBody>
            {isLoading ? <FieldsSkeleton rows={4} /> : (
              <TodayStatusChart total={data?.totalEmployees ?? 0} present={data?.presentToday ?? 0} late={data?.lateToday ?? 0} absent={data?.absentToday ?? 0} />
            )}
          </CardBody>
        </Card>
      </div>

      <Card>
        <CardHeader title="Attendance by department" subtitle="Today, best attendance first" />
        {isLoading ? <CardBody><FieldsSkeleton rows={4} /></CardBody> : <DepartmentAttendanceChart data={data?.departmentAttendance ?? []} />}
      </Card>

      {/* ── Recent Attendance Table ────────────────────────────── */}
      <Card>
        <CardHeader
          title="Today's Attendance"
          subtitle="Recent employee punch records"
        />
        <CardBody className="p-0">
          <div className="overflow-x-auto scrollbar-thin">
            <table className="w-full text-sm">
              <thead>
                <tr>
                  <th className="table-th">Employee</th>
                  <th className="table-th">Shift</th>
                  <th className="table-th">Punch In</th>
                  <th className="table-th">Punch Out</th>
                  <th className="table-th text-right">Working</th>
                  <th className="table-th">Status</th>
                </tr>
              </thead>
              <tbody>
                {(data?.recentAttendance ?? []).slice(0, 8).map((r) => (
                  <tr key={r.id} className="table-tr">
                    <td className="table-td">
                      <div className="flex items-center gap-2.5">
                        <Avatar name={r.employeeName} size="xs" />
                        <div>
                          <p className="font-medium text-surface-900">{r.employeeName}</p>
                          <p className="text-xs text-surface-400">{r.employeeCode}</p>
                        </div>
                      </div>
                    </td>
                    <td className="table-td text-surface-600">{r.shiftName}</td>
                    <td className="table-td">
                      {r.firstPunchIn
                        ? <span className="font-mono text-xs">{formatTime(r.firstPunchIn)}</span>
                        : <span className="text-surface-300">—</span>}
                    </td>
                    <td className="table-td">
                      {r.lastPunchOut
                        ? <span className="font-mono text-xs">{formatTime(r.lastPunchOut)}</span>
                        : <span className="text-surface-300">—</span>}
                    </td>
                    <td className="table-td text-right font-mono text-xs">
                      {r.workingMinutes > 0 ? minutesToDisplay(r.workingMinutes) : '—'}
                    </td>
                    <td className="table-td">
                      <StatusBadge status={r.status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </CardBody>
      </Card>
    </div>
  );
}
