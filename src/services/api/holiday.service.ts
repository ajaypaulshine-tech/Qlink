import type { CreateHolidayPayload, Holiday } from '@/types/holiday';
import { del, get, patch, post } from './http';

export const holidayService = {
  getHolidays: (subCompanyId?: string, year?: number, companyId?: string) =>
    get<Holiday[]>('/holidays', { subCompanyId, year, companyId }),
  createHoliday: (payload: CreateHolidayPayload) => post<Holiday>('/holidays', payload),
  updateHoliday: (id: string, payload: Partial<CreateHolidayPayload>) => patch<Holiday>(`/holidays/${id}`, payload),
  deleteHoliday: (id: string) => del(`/holidays/${id}`),
};
