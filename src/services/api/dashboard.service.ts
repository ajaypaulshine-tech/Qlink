import type { AdminDashboardData, HRDashboardData, SuperAdminDashboardData } from '../mock/dashboard.service';
import { get } from './http';

export const dashboardService = {
  getSuperAdminDashboard: () => get<SuperAdminDashboardData>('/dashboard/super-admin'),
  getAdminDashboard: (_companyId: string, subCompanyId?: string) =>
    get<AdminDashboardData>('/dashboard/admin', { subCompanyId }),
  getHRDashboard: (_subCompanyId: string) => get<HRDashboardData>('/dashboard/hr'),
};
