import type { AttendanceFilters, AttendanceRecord, DailyAttendanceStats } from '@/types/attendance';
import { get, getOrNothing } from './http';

export const attendanceService = {
  getDailyAttendance: (filters?: AttendanceFilters) =>
    get<{ records: AttendanceRecord[]; stats: DailyAttendanceStats }>('/attendance/daily', {
      date: filters?.date,
      subCompanyId: filters?.subCompanyId,
      department: filters?.departmentId,
      status: filters?.status,
      search: filters?.search,
    }),

  getEmployeeMonthlyAttendance: (employeeId: string, month: number, year: number) =>
    get<AttendanceRecord[]>(`/attendance/employees/${employeeId}`, { month, year }),

  getAttendanceRecord: (employeeId: string, date: string) =>
    getOrNothing<AttendanceRecord>(`/attendance/employees/${employeeId}/days/${date}`),

  getMonthlyAttendance: (filters: AttendanceFilters) =>
    get<AttendanceRecord[]>('/attendance/monthly', {
      month: filters.month,
      year: filters.year,
      subCompanyId: filters.subCompanyId,
      department: filters.departmentId,
      employeeId: filters.employeeId,
    }),
};
