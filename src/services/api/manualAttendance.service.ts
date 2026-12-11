import type { AttendanceRecord } from '@/types/attendance';
import type { ManualEntry } from '../mock/attendanceStore';
import type { ManualAttendancePayload } from '../mock/manualAttendance.service';
import { del, getOrNothing, post, put } from './http';

const path = (employeeId: string, date: string) => `/attendance/employees/${employeeId}/days/${date}/manual`;
const body = (p: ManualAttendancePayload) => ({ punches: p.punches, reason: p.reason });

export const manualAttendanceService = {
  addManualAttendance: (p: ManualAttendancePayload) => post<AttendanceRecord>(path(p.employeeId, p.date), body(p)),
  updateManualAttendance: (p: ManualAttendancePayload) => put<AttendanceRecord>(path(p.employeeId, p.date), body(p)),
  deleteManualAttendance: (employeeId: string, date: string) => del(path(employeeId, date)),
  getManualEntry: (employeeId: string, date: string) => getOrNothing<ManualEntry>(path(employeeId, date)),
};
