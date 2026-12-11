import type { Shift, CreateShiftPayload } from '@/types/shift';
import { mockShifts } from '@/mocks/data/shifts';
import { nextId, sleep } from '@/lib/utils';
import { logActivity } from './activityLog.service';
import { getSubCompaniesSnapshot } from './company.service';
import { getEmployeesSnapshot } from './employee.service';
import { assertInScope, assertWritable } from './writeGuard';
import { assertModuleEnabled } from './module.service';

let shifts = [...mockShifts];

function toMinutes(t: string): number {
  const [h, m] = t.split(':').map(Number);
  return (h ?? 0) * 60 + (m ?? 0);
}

/** Paid minutes in a shift: end − start (rolling past midnight) minus the break. */
function shiftMinutes(start: string, end: string, breakStart?: string, breakEnd?: string): number {
  let total = toMinutes(end) - toMinutes(start);
  if (total <= 0) total += 1440;
  if (breakStart && breakEnd) {
    let brk = toMinutes(breakEnd) - toMinutes(breakStart);
    if (brk < 0) brk += 1440;
    total -= brk;
  }
  return total;
}

/** A shift that employees are on cannot be removed or switched off; move them to another shift first. */
function assertUnused(shift: Shift, action: string): void {
  const count = getEmployeesSnapshot().filter((e) => e.shiftId === shift.id && e.status === 'ACTIVE').length;
  if (count > 0) {
    throw new Error(`Cannot ${action} "${shift.name}": ${count} active employee${count === 1 ? ' is' : 's are'} on it. Move them to another shift first.`);
  }
}

export function getShiftsSnapshot(): Shift[] {
  return shifts;
}

export const shiftService = {
  async getShifts(subCompanyId?: string, companyId?: string): Promise<Shift[]> {
    await sleep(300);
    return shifts.filter(
      (s) =>
        (!subCompanyId || s.subCompanyId === subCompanyId) &&
        (!companyId || s.companyId === companyId)
    );
  },

  async getShiftById(id: string): Promise<Shift> {
    await sleep(200);
    const shift = shifts.find((s) => s.id === id);
    if (!shift) throw new Error('Shift not found');
    return shift;
  },

  async createShift(payload: CreateShiftPayload): Promise<Shift> {
    assertWritable();
    assertModuleEnabled('time');
    await sleep(500);
    assertInScope({ companyId: getSubCompaniesSnapshot().find((sc) => sc.id === payload.subCompanyId)?.companyId, subCompanyId: payload.subCompanyId }, 'Sub company');
    const newShift: Shift = {
      ...payload,
      id: nextId('shift', shifts),
      isOvernight: toMinutes(payload.endTime) < toMinutes(payload.startTime),
      totalWorkMinutes: shiftMinutes(payload.startTime, payload.endTime, payload.breakStartTime, payload.breakEndTime),
      companyId: getSubCompaniesSnapshot().find((sc) => sc.id === payload.subCompanyId)?.companyId ?? '',
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
    };
    shifts.push(newShift);
    logActivity({ action: 'CREATED', module: 'Shifts', target: newShift.name, targetId: newShift.id, details: `${newShift.startTime} – ${newShift.endTime}`, companyId: newShift.companyId });
    return newShift;
  },

  async updateShift(id: string, payload: Partial<CreateShiftPayload>): Promise<Shift> {
    assertWritable();
    assertModuleEnabled('time');
    await sleep(400);
    const idx = shifts.findIndex((s) => s.id === id);
    if (idx === -1) throw new Error('Shift not found');
    assertInScope(shifts[idx], 'Shift');
    const next = { ...shifts[idx], ...payload };
    shifts[idx] = {
      ...next,
      isOvernight: toMinutes(next.endTime) < toMinutes(next.startTime),
      totalWorkMinutes: shiftMinutes(next.startTime, next.endTime, next.breakStartTime, next.breakEndTime),
      updatedAt: new Date().toISOString(),
    };
    for (const e of getEmployeesSnapshot()) if (e.shiftId === id) e.shiftName = shifts[idx].name;
    logActivity({ action: 'UPDATED', module: 'Shifts', target: shifts[idx].name, targetId: id, companyId: shifts[idx].companyId });
    return shifts[idx];
  },

  async deleteShift(id: string): Promise<void> {
    assertWritable();
    assertModuleEnabled('time');
    await sleep(300);
    const removed = shifts.find((s) => s.id === id);
    if (removed) {
      assertInScope(removed, 'Shift');
      assertUnused(removed, 'delete');
    }
    shifts = shifts.filter((s) => s.id !== id);
    if (removed) logActivity({ action: 'DELETED', module: 'Shifts', target: removed.name, targetId: id, companyId: removed.companyId });
  },

  async toggleShiftStatus(id: string): Promise<Shift> {
    assertWritable();
    assertModuleEnabled('time');
    await sleep(300);
    const idx = shifts.findIndex((s) => s.id === id);
    if (idx === -1) throw new Error('Shift not found');
    assertInScope(shifts[idx], 'Shift');
    if (shifts[idx].status === 'ACTIVE') assertUnused(shifts[idx], 'deactivate');
    shifts[idx].status = shifts[idx].status === 'ACTIVE' ? 'INACTIVE' : 'ACTIVE';
    shifts[idx].updatedAt = new Date().toISOString();
    logActivity({ action: shifts[idx].status === 'ACTIVE' ? 'ACTIVATED' : 'DEACTIVATED', module: 'Shifts', target: shifts[idx].name, targetId: id, companyId: shifts[idx].companyId });
    return shifts[idx];
  },
};
