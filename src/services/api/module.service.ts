import type { CompanyModules } from '@/config/modules';
import { get, put } from './http';

export const moduleService = {
  getCompanyModules: (companyId: string) => get<CompanyModules>(`/platform/companies/${companyId}/modules`),
  updateCompanyModules: (companyId: string, modules: CompanyModules) =>
    put<CompanyModules>(`/platform/companies/${companyId}/modules`, modules),
};
