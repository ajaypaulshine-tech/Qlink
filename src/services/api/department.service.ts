import type { CreateDepartmentPayload, Department } from '@/types/department';
import { del, get, patch, post } from './http';

export const departmentService = {
  getDepartments: (companyId?: string) => get<Department[]>('/departments', { companyId }),
  getDepartmentById: (id: string) => get<Department>(`/departments/${id}`),
  createDepartment: ({ companyId, ...body }: CreateDepartmentPayload) => post<Department>('/departments', { ...body, companyId }),
  updateDepartment: (id: string, payload: Partial<CreateDepartmentPayload>) => patch<Department>(`/departments/${id}`, payload),
  deleteDepartment: (id: string) => del(`/departments/${id}`),
  async toggleDepartmentStatus(id: string): Promise<Department> {
    const current = await get<Department>(`/departments/${id}`);
    return patch<Department>(`/departments/${id}/status`, { status: current.status === 'ACTIVE' ? 'INACTIVE' : 'ACTIVE' });
  },
};
