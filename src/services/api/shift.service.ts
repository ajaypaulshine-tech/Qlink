import type { CreateShiftPayload, Shift } from '@/types/shift';
import { del, get, patch, post } from './http';

export const shiftService = {
  getShifts: (subCompanyId?: string, companyId?: string) => get<Shift[]>('/shifts', { subCompanyId, companyId }),
  getShiftById: (id: string) => get<Shift>(`/shifts/${id}`),
  createShift: (payload: CreateShiftPayload) => post<Shift>('/shifts', payload),
  updateShift: (id: string, payload: Partial<CreateShiftPayload>) => patch<Shift>(`/shifts/${id}`, payload),
  deleteShift: (id: string) => del(`/shifts/${id}`),
  async toggleShiftStatus(id: string): Promise<Shift> {
    const current = await get<Shift>(`/shifts/${id}`);
    return patch<Shift>(`/shifts/${id}/status`, { status: current.status === 'ACTIVE' ? 'INACTIVE' : 'ACTIVE' });
  },
};
