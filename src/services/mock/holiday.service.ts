import type { Holiday, CreateHolidayPayload } from '@/types/holiday';
import { mockHolidays } from '@/mocks/data/holidays';
import { nextId, sleep } from '@/lib/utils';
import { logActivity } from './activityLog.service';
import { getSubCompaniesSnapshot } from './company.service';
import { assertInScope, assertWritable } from './writeGuard';
import { assertModuleEnabled } from './module.service';

let holidays = [...mockHolidays];

export function getHolidaysSnapshot(): Holiday[] {
  return holidays;
}

export const holidayService = {
  async getHolidays(subCompanyId?: string, year?: number, companyId?: string): Promise<Holiday[]> {
    await sleep(300);
    let filtered = [...holidays];
    if (companyId) filtered = filtered.filter((h) => h.companyId === companyId);
    if (subCompanyId) filtered = filtered.filter((h) => h.subCompanyId === subCompanyId);
    if (year) filtered = filtered.filter((h) => h.year === year);
    return filtered.sort((a, b) => a.date.localeCompare(b.date));
  },

  async createHoliday(payload: CreateHolidayPayload): Promise<Holiday> {
    assertWritable();
    assertModuleEnabled('time');
    await sleep(500);
    const year = parseInt(payload.date.split('-')[0] ?? '2026');
    assertInScope({ companyId: getSubCompaniesSnapshot().find((sc) => sc.id === payload.subCompanyId)?.companyId, subCompanyId: payload.subCompanyId }, 'Sub company');
    const newHoliday: Holiday = {
      ...payload,
      id: nextId('hol', holidays),
      companyId: getSubCompaniesSnapshot().find((sc) => sc.id === payload.subCompanyId)?.companyId ?? '',
      year,
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
    };
    holidays.push(newHoliday);
    logActivity({ action: 'CREATED', module: 'Holidays', target: `${newHoliday.name} - ${newHoliday.date}`, targetId: newHoliday.id, companyId: newHoliday.companyId });
    return newHoliday;
  },

  async updateHoliday(id: string, payload: Partial<CreateHolidayPayload>): Promise<Holiday> {
    assertWritable();
    assertModuleEnabled('time');
    await sleep(400);
    const idx = holidays.findIndex((h) => h.id === id);
    if (idx === -1) throw new Error('Holiday not found');
    assertInScope(holidays[idx], 'Holiday');
    const year = payload.date ? parseInt(payload.date.slice(0, 4)) : holidays[idx].year;
    holidays[idx] = { ...holidays[idx], ...payload, year, updatedAt: new Date().toISOString() };
    logActivity({ action: 'UPDATED', module: 'Holidays', target: holidays[idx].name, targetId: id, companyId: holidays[idx].companyId });
    return holidays[idx];
  },

  async deleteHoliday(id: string): Promise<void> {
    assertWritable();
    assertModuleEnabled('time');
    await sleep(300);
    const removed = holidays.find((h) => h.id === id);
    if (removed) assertInScope(removed, 'Holiday');
    holidays = holidays.filter((h) => h.id !== id);
    if (removed) logActivity({ action: 'DELETED', module: 'Holidays', target: removed.name, targetId: id, companyId: removed.companyId });
  },
};
