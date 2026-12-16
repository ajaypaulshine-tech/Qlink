import { CalendarDays, RefreshCw } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { Card, CardHeader, CardBody } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { AttendanceTrendChart } from '@/components/charts/AttendanceTrendChart';
import { DepartmentAttendanceChart } from '@/components/charts/DepartmentAttendanceChart';
import { PageHeader } from '@/components/common/PageHeader';
import { ChartSkeleton, FieldsSkeleton } from '@/components/ui/Skeleton';
import { useAdminDashboard } from '../hooks/useDashboard';
import { AttendanceKpis } from '../components/AttendanceKpis';
import { TodayStatusChart } from '../components/TodayStatusChart';
import { useAuthStore } from '@/store/authStore';
import { useUIStore } from '@/store/uiStore';
import { useSubCompaniesByCompany } from '@/features/companies/hooks/useCompanies';
import { formatDate, todayISO } from '@/utils/date';

/** Time management overview for the company or the picked sub company: today's figures, the week, departments. */
export function AdminDashboard() {
  const { user } = useAuthStore();
  const navigate = useNavigate();
  const { selectedSubCompanyId } = useUIStore();
  const { data: subCompanies = [] } = useSubCompaniesByCompany(user?.companyId ?? '');
  const selectedSub = subCompanies.find((sc) => sc.id === selectedSubCompanyId);

  const { data, isLoading, isFetching, refetch } = useAdminDashboard(user?.companyId ?? '', selectedSubCompanyId || undefined);

  const scopeLabel = selectedSub ? selectedSub.name : 'All sub companies';

  const toAttendance = (status?: string) => {
    const params = new URLSearchParams({ date: todayISO() });
    if (status) params.set('status', status);
    navigate(`/admin/attendance?${params.toString()}`);
  };

  return (
    <div className="page-container">
      <PageHeader
        title="Attendance overview"
        subtitle={`${user?.companyName ?? 'Company'} · ${scopeLabel} · ${formatDate(new Date(), 'EEEE, d MMMM yyyy')}`}
        breadcrumbs={[{ label: user?.companyName ?? 'Company' }, { label: scopeLabel }, { label: 'Overview' }]}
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
        trend={data?.attendanceTrend ?? []}
        headcountNote={`${data?.totalSubCompanies ?? 0} sub companies · ${data?.totalDevices ?? 0} devices`}
        onSelect={toAttendance}
      />

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader title="Daily attendance" subtitle="Last 7 days, employees on time, late and absent" />
          <CardBody>
            {isLoading ? <ChartSkeleton /> : <AttendanceTrendChart data={data?.attendanceTrend ?? []} height={300} />}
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
    </div>
  );
}
