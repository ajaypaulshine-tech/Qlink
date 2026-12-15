import { Users, Clock, XCircle, AlertTriangle, GitBranch, Monitor } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { StatCard } from '@/components/ui/StatCard';
import { Card, CardHeader, CardBody } from '@/components/ui/Card';
import { AttendanceTrendChart } from '@/components/charts/AttendanceTrendChart';
import { DepartmentAttendanceChart } from '@/components/charts/DepartmentAttendanceChart';
import { PageHeader } from '@/components/common/PageHeader';
import { Skeleton } from '@/components/ui/Skeleton';
import { AppLoader } from '@/components/feedback/PageLoader';
import { useAdminDashboard } from '../hooks/useDashboard';
import { useAuthStore } from '@/store/authStore';
import { useUIStore } from '@/store/uiStore';
import { useSubCompaniesByCompany } from '@/features/companies/hooks/useCompanies';
import { todayISO } from '@/utils/date';

export function AdminDashboard() {
  const { user } = useAuthStore();
  const navigate = useNavigate();
  const { selectedSubCompanyId } = useUIStore();
  const { data: subCompanies = [] } = useSubCompaniesByCompany(user?.companyId ?? '');
  const selectedSub = subCompanies.find((sc) => sc.id === selectedSubCompanyId);

  const { data, isLoading } = useAdminDashboard(
    user?.companyId ?? '',
    selectedSubCompanyId || undefined
  );

  const scopeLabel = selectedSub ? selectedSub.name : 'All Sub Companies';
  const employeeSubtitle = selectedSub ? selectedSub.name : 'All branches';

  const toAttendance = (status?: string) => {
    const params = new URLSearchParams({ date: todayISO() });
    if (status) params.set('status', status);
    navigate(`/admin/attendance?${params.toString()}`);
  };

  const deptAttendance = data?.departmentAttendance ?? [];

  return (
    <div className="page-container">
      <PageHeader
        title="Company Overview"
        subtitle={`${user?.companyName ?? 'Company'} — ${scopeLabel}`}
        breadcrumbs={[
          { label: user?.companyName ?? 'Company' },
          { label: scopeLabel },
          { label: 'Dashboard' },
        ]}
      />

      {/* KPI cards */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4">
        {isLoading ? (
          <div className="col-span-full grid min-h-[140px] place-items-center" role="status" aria-label="Loading"><AppLoader /></div>
        ) : (
          <>
            <StatCard
              title="Employees"
              value={data?.totalEmployees ?? 0}
              icon={<Users className="h-5 w-5" />}
              color="blue"
              subtitle={employeeSubtitle}
              onClick={() => toAttendance()}
            />
            <StatCard
              title="Present"
              value={data?.presentToday ?? 0}
              icon={<Clock className="h-5 w-5" />}
              color="green"
              subtitle="Incl. late & early out"
              onClick={() => toAttendance('PRESENT')}
            />
            <StatCard
              title="Absent"
              value={data?.absentToday ?? 0}
              icon={<XCircle className="h-5 w-5" />}
              color="red"
              subtitle="No punch"
              onClick={() => toAttendance('ABSENT')}
            />
            <StatCard
              title="Late"
              value={data?.lateToday ?? 0}
              icon={<AlertTriangle className="h-5 w-5" />}
              color="yellow"
              subtitle="Past grace"
              onClick={() => toAttendance('LATE')}
            />
            <StatCard
              title="Branches"
              value={data?.totalSubCompanies ?? 0}
              icon={<GitBranch className="h-5 w-5" />}
              color="purple"
              subtitle="Active"
            />
            <StatCard
              title="Devices"
              value={data?.totalDevices ?? 0}
              icon={<Monitor className="h-5 w-5" />}
              color="cyan"
              subtitle="Registered"
            />
          </>
        )}
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-5 gap-4">
        <Card className="lg:col-span-3">
          <CardHeader
            title="7-Day Attendance Trend"
            subtitle="Daily present / absent / late breakdown"
          />
          <CardBody className="pt-2">
            <AttendanceTrendChart data={data?.attendanceTrend ?? []} height={240} />
          </CardBody>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader
            title="Department Distribution"
            subtitle="Employees by department"
          />
          <CardBody className="pt-2">
            {isLoading ? (
              <div className="space-y-3 py-2">
                {Array.from({ length: 4 }).map((_, i) => (
                  <div key={i} className="space-y-1.5">
                    <div className="flex justify-between">
                      <Skeleton className="h-3 w-24" />
                      <Skeleton className="h-3 w-10" />
                    </div>
                    <Skeleton className="h-2 rounded-full" />
                  </div>
                ))}
              </div>
            ) : (
              <DepartmentAttendanceChart data={deptAttendance} />
            )}
          </CardBody>
        </Card>
      </div>
    </div>
  );
}
