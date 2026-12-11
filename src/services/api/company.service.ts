import type { Company, SubCompany, CreateCompanyPayload, CreateSubCompanyPayload } from '@/types/company';
import type { PaginatedResponse, PaginationParams, FilterParams } from '@/types/common';
import { get, patch, post } from './http';

export const companyService = {
  getCompanies: (params?: PaginationParams & FilterParams) => get<PaginatedResponse<Company>>('/companies', params),
  getCompanyById: (id: string) => get<Company>(`/companies/${id}`),
  createCompany: (payload: CreateCompanyPayload) => post<Company>('/companies', payload),
  updateCompany: (id: string, payload: Partial<CreateCompanyPayload>) => patch<Company>(`/companies/${id}`, payload),
  async toggleCompanyStatus(id: string): Promise<Company> {
    const current = await get<Company>(`/companies/${id}`);
    return patch<Company>(`/companies/${id}/status`, { status: current.status === 'ACTIVE' ? 'INACTIVE' : 'ACTIVE' });
  },

  getSubCompanies: (params?: PaginationParams & FilterParams & { companyId?: string }) =>
    get<PaginatedResponse<SubCompany>>('/sub-companies', params),
  getSubCompanyById: (id: string) => get<SubCompany>(`/sub-companies/${id}`),
  getSubCompaniesByCompany: (companyId: string) => get<SubCompany[]>(`/companies/${companyId}/sub-companies`),
  createSubCompany: (payload: CreateSubCompanyPayload) => post<SubCompany>('/sub-companies', payload),
  updateSubCompany: (id: string, payload: Partial<CreateSubCompanyPayload>) =>
    patch<SubCompany>(`/sub-companies/${id}`, payload),
  async toggleSubCompanyStatus(id: string): Promise<SubCompany> {
    const current = await get<SubCompany>(`/sub-companies/${id}`);
    return patch<SubCompany>(`/sub-companies/${id}/status`, { status: current.status === 'ACTIVE' ? 'INACTIVE' : 'ACTIVE' });
  },
};
