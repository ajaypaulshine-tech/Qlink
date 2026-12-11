import type { CreateEmployeePayload, Employee } from '@/types/employee';
import type { PaginatedResponse, PaginationParams, FilterParams } from '@/types/common';
import { get, patch, post, put } from './http';

export const employeeService = {
  getEmployees: (
    params?: PaginationParams & FilterParams & { companyId?: string; subCompanyId?: string; department?: string; shiftId?: string }
  ) => get<PaginatedResponse<Employee>>('/employees', params),
  getEmployeeById: (id: string) => get<Employee>(`/employees/${id}`),
  getEmployeesBySubCompany: (subCompanyId: string) => get<Employee[]>(`/sub-companies/${subCompanyId}/employees`),
  createEmployee: (payload: CreateEmployeePayload) => post<Employee>('/employees', payload),
  updateEmployee: (id: string, payload: Partial<CreateEmployeePayload>) => patch<Employee>(`/employees/${id}`, payload),
  async toggleEmployeeStatus(id: string): Promise<Employee> {
    const current = await get<Employee>(`/employees/${id}`);
    return patch<Employee>(`/employees/${id}/status`, { status: current.status === 'ACTIVE' ? 'INACTIVE' : 'ACTIVE' });
  },
  assignShift: (employeeId: string, shiftId: string) => put<Employee>(`/employees/${employeeId}/shift`, { shiftId }),
};
