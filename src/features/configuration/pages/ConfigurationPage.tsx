import { useNavigate, useParams } from 'react-router-dom';
import {
  Building2,
  Layers,
  Timer,
  CalendarDays,
  SlidersHorizontal,
} from 'lucide-react';
import { PageHeader } from '@/components/common/PageHeader';
import { Tabs } from '@/components/ui/Tabs';
import { useAuthStore } from '@/store/authStore';
import { ShiftsPage } from '@/features/shifts/pages/ShiftsPage';
import { HolidaysPage } from '@/features/holidays/pages/HolidaysPage';
import { DepartmentsPage } from './DepartmentsPage';
import { BranchProfileCard } from '../components/BranchProfileCard';
import { CompanyProfileCard } from '../components/CompanyProfileCard';
import { BrandingCard } from '../components/BrandingCard';
import { AttendanceSettingsCard } from '../components/AttendanceSettingsCard';
import { useFeatureAccess } from '@/features/modules/hooks/useModules';
import { FeatureDisabled } from '@/features/modules/components/FeatureDisabled';

export function ConfigurationPage() {
  const { section } = useParams<{ section?: string }>();
  const navigate = useNavigate();
  const { user } = useAuthStore();

  const role = user?.role ?? 'HR';
  const basePath = role === 'ADMIN' ? '/admin/configuration' : '/hr/configuration';
  const activeTab = section ?? 'company';

  // Shifts, holidays and attendance rules belong to Time Management.
  const timeOn = useFeatureAccess().isModuleEnabled('time');
  const TIME_SECTIONS = ['shifts', 'holidays', 'attendance-settings'];

  const ALL_TABS = [
    { id: 'company',             label: 'Company',             icon: <Building2 className="h-4 w-4" /> },
    { id: 'departments',         label: 'Departments',         icon: <Layers className="h-4 w-4" /> },
    { id: 'shifts',              label: 'Shifts',              icon: <Timer className="h-4 w-4" /> },
    { id: 'holidays',            label: 'Holidays',            icon: <CalendarDays className="h-4 w-4" /> },
    { id: 'attendance-settings', label: 'Attendance Settings', icon: <SlidersHorizontal className="h-4 w-4" /> },
  ];
  const TABS = ALL_TABS.filter((t) => timeOn || !TIME_SECTIONS.includes(t.id));

  function handleTabChange(tab: string) {
    navigate(`${basePath}/${tab}`, { replace: true });
  }

  return (
    <div className="page-container">
      <PageHeader
        title="Configuration"
        subtitle="Manage company settings, departments, shifts and attendance policies"
        breadcrumbs={[
          { label: role === 'ADMIN' ? 'Admin' : 'HR' },
          { label: 'Configuration' },
        ]}
      />

      <Tabs tabs={TABS} activeTab={activeTab} onChange={handleTabChange} className="mb-4" />

      {/* ── Company ─────────────────────────────────────────────── */}
      {activeTab === 'company' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {role === 'ADMIN' && <CompanyProfileCard />}
          <BranchProfileCard />
          <BrandingCard />
        </div>
      )}

      {/* ── Departments ─────────────────────────────────────────── */}
      {activeTab === 'departments' && <DepartmentsPage />}

      {!timeOn && TIME_SECTIONS.includes(activeTab) && <FeatureDisabled name="Time Management" />}

      {/* ── Shifts ──────────────────────────────────────────────── */}
      {timeOn && activeTab === 'shifts' && <ShiftsPage />}

      {/* ── Holidays ────────────────────────────────────────────── */}
      {timeOn && activeTab === 'holidays' && <HolidaysPage />}

      {/* ── Attendance Settings ──────────────────────────────────── */}
      {timeOn && activeTab === 'attendance-settings' && <AttendanceSettingsCard />}
    </div>
  );
}
