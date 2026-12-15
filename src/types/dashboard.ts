import type { AttendanceRecord } from './attendance';

export interface SuperAdminDashboardData {
  totalCompanies: number;
  activeCompanies: number;
  totalSubCompanies: number;
  totalEmployees: number;
  totalUsers: number;
  totalDevices: number;
  onlineDevices: number;
  offlineDevices: number;
  /** Cumulative companies registered per month, last 6 months. */
  companyTrend: Array<{ month: string; companies: number }>;
  deviceStatus: Array<{ name: string; value: number; color: string }>;
  topCompanies: Array<{ id: string; name: string; employees: number; subCompanies: number }>;
  recentActivity: Array<{ id: string; action: string; module: string; target: string; userName: string; date: string }>;
}

export interface AdminDashboardData {
  totalEmployees: number;
  presentToday: number;
  absentToday: number;
  lateToday: number;
  totalSubCompanies: number;
  totalDevices: number;
  attendanceTrend: Array<{ date: string; present: number; absent: number; late: number }>;
  departmentDistribution: Array<{ name: string; value: number; color: string }>;
  departmentAttendance: Array<{ dept: string; present: number; total: number }>;
}

export interface HRDashboardData {
  totalEmployees: number;
  presentToday: number;
  absentToday: number;
  lateToday: number;
  earlyOut: number;
  missingPunch: number;
  onLeave: number;
  holiday: number;
  weeklyAttendance: Array<{ date: string; present: number; absent: number; late: number }>;
  departmentAttendance: Array<{ dept: string; present: number; total: number }>;
  recentAttendance: AttendanceRecord[];
}
