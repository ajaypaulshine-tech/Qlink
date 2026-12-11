import type { AttendanceSettings } from '@/types/settings';
import { get, put } from './http';

export const settingsService = {
  getAttendanceSettings: (companyId: string) => get<AttendanceSettings>('/attendance-settings', { companyId }),
  updateAttendanceSettings: (companyId: string, payload: AttendanceSettings) =>
    put<AttendanceSettings>(`/attendance-settings?companyId=${encodeURIComponent(companyId)}`, payload),
};
