import type { AttendanceRecord } from '@/types/attendance';
import type { MarkLeavePayload } from '../mock/leaveMark.service';
import { apiClient } from '@/lib/axios';
import { post } from './http';

const path = (employeeId: string, date: string) => `/attendance/employees/${employeeId}/days/${date}/leave-mark`;

export const leaveMarkService = {
  markPreApprovedLeave: (p: MarkLeavePayload) =>
    post<AttendanceRecord>(path(p.employeeId, p.date), { leaveType: p.leaveType, reason: p.reason }),
  async removeLeaveMark(employeeId: string, date: string): Promise<AttendanceRecord> {
    return (await apiClient.delete<AttendanceRecord>(path(employeeId, date))).data;
  },
};
