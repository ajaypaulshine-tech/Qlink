/**
 * The one place the app picks its data source. `VITE_USE_MOCK=true` uses the in-memory mock
 * (services/mock); `false` talks to the backend (services/api). Both must keep the same shape,
 * which the `typeof` annotations enforce at compile time.
 */
import { env } from '@/config/environment';
import * as mock from './mock';
import * as api from './api';
import { authService as mockAuthService } from '@/features/auth/services/auth.service';

const pick = <T>(mocked: T, real: T): T => (env.useMock ? mocked : real);

export const authService: typeof mockAuthService = pick(mockAuthService, api.authService);
export const companyService: typeof mock.companyService = pick(mock.companyService, api.companyService);
export const deviceService: typeof mock.deviceService = pick(mock.deviceService, api.deviceService);
export const employeeService: typeof mock.employeeService = pick(mock.employeeService, api.employeeService);
export const attendanceService: typeof mock.attendanceService = pick(mock.attendanceService, api.attendanceService);
export const shiftService: typeof mock.shiftService = pick(mock.shiftService, api.shiftService);
export const holidayService: typeof mock.holidayService = pick(mock.holidayService, api.holidayService);
export const userService: typeof mock.userService = pick(mock.userService, api.userService);
export const reportService: typeof mock.reportService = pick(mock.reportService, api.reportService);
export const dashboardService: typeof mock.dashboardService = pick(mock.dashboardService, api.dashboardService);
export const departmentService: typeof mock.departmentService = pick(mock.departmentService, api.departmentService);
export const manualAttendanceService: typeof mock.manualAttendanceService = pick(mock.manualAttendanceService, api.manualAttendanceService);
export const activityLogService: typeof mock.activityLogService = pick(mock.activityLogService, api.activityLogService);
export const requestService: typeof mock.requestService = pick(mock.requestService, api.requestService);
export const settingsService: typeof mock.settingsService = pick(mock.settingsService, api.settingsService);
export const leaveMarkService: typeof mock.leaveMarkService = pick(mock.leaveMarkService, api.leaveMarkService);
export const moduleService: typeof mock.moduleService = pick(mock.moduleService, api.moduleService);

export type { ManualAttendancePayload, ManualPunchEntry, MarkLeavePayload } from './mock';
export const brandingService: typeof mock.brandingService = pick(mock.brandingService, api.brandingService);
