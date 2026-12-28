import type { UserRole } from '@/types/auth';
import type { FeatureKey, ModuleKey } from './modules';

export interface NavItem {
  label: string;
  path: string;
  icon: string;
  children?: NavItem[];
  badge?: string;
  /** Sidebar heading shown above this item when it starts a new section. */
  section?: string;
  /** Shown only when the company has any of these features on (config/modules.ts). */
  features?: FeatureKey[];
  /** Shown only when the company has this module on. */
  module?: ModuleKey;
}

export const SUPER_ADMIN_NAV: NavItem[] = [
  { label: 'Dashboard', path: '/super-admin/dashboard', icon: 'LayoutDashboard', section: 'Overview' },
  { label: 'Companies', path: '/super-admin/companies', icon: 'Building2', section: 'Platform' },
  { label: 'Sub Companies', path: '/super-admin/sub-companies', icon: 'GitBranch' },
  { label: 'Devices', path: '/super-admin/devices', icon: 'Monitor' },
  { label: 'Users', path: '/super-admin/users', icon: 'Users' },
  { label: 'Activity Logs', path: '/super-admin/activity-logs', icon: 'ScrollText', section: 'Audit' },
];

/** The Accounts package. Admins see it after Time Management; Accountants see only this. */
const ACCOUNTS_NAV: NavItem[] = [
  { label: 'Dashboard', path: '/admin/accounts/dashboard', icon: 'LayoutDashboard', module: 'accounts', section: 'Accounts' },
  { label: 'Sales', path: '/admin/accounts/sales', icon: 'Receipt', module: 'accounts', features: ['accounts.sales'], section: 'Accounts' },
  { label: 'Purchases', path: '/admin/accounts/purchases', icon: 'ShoppingCart', module: 'accounts', features: ['accounts.purchases'], section: 'Accounts' },
  { label: 'Banking', path: '/admin/accounts/banking', icon: 'Landmark', module: 'accounts', features: ['accounts.banking'], section: 'Accounts' },
  { label: 'Inventory', path: '/admin/accounts/inventory', icon: 'Package', module: 'accounts', features: ['accounts.inventory'], section: 'Accounts' },
  { label: 'Reminders', path: '/admin/accounts/reminders', icon: 'BellRing', module: 'accounts', features: ['accounts.reminders'], section: 'Accounts' },
  { label: 'Payroll', path: '/admin/accounts/payroll', icon: 'Wallet', module: 'accounts', features: ['accounts.payroll'], section: 'Accounts' },
  { label: 'Accounting', path: '/admin/accounts/accounting', icon: 'BookOpen', module: 'accounts', features: ['accounts.accounting'], section: 'Accounts' },
  { label: 'Reports', path: '/admin/accounts/reports', icon: 'FileSpreadsheet', module: 'accounts', features: ['accounts.reports'], section: 'Accounts' },
];

export const ADMIN_NAV: NavItem[] = [
  { label: 'Dashboard', path: '/admin/dashboard', icon: 'LayoutDashboard', module: 'time', section: 'Time Management' },
  { label: 'Attendance', path: '/admin/attendance', icon: 'Clock', features: ['time.attendance'], section: 'Time Management' },
  { label: 'Requests', path: '/admin/requests', icon: 'ClipboardCheck', features: ['time.requests', 'time.leaves'], section: 'Time Management' },
  { label: 'Leaves', path: '/admin/leaves', icon: 'CalendarOff', features: ['time.leaves'], section: 'Time Management' },
  { label: 'Devices', path: '/admin/devices', icon: 'Monitor', features: ['time.devices'], section: 'Time Management' },
  { label: 'Reports', path: '/admin/reports', icon: 'FileBarChart', features: ['time.reports'], section: 'Time Management' },
  ...ACCOUNTS_NAV,
  { label: 'Employees', path: '/admin/employees', icon: 'Users', section: 'Organisation' },
  { label: 'Users', path: '/admin/users', icon: 'UserCog', section: 'Organisation' },
  { label: 'Configuration', path: '/admin/configuration', icon: 'Settings', section: 'Organisation' },
];

export const HR_NAV: NavItem[] = [
  { label: 'Dashboard', path: '/hr/dashboard', icon: 'LayoutDashboard', module: 'time', section: 'Time Management' },
  { label: 'Attendance', path: '/hr/attendance', icon: 'Clock', features: ['time.attendance'], section: 'Time Management' },
  { label: 'Requests', path: '/hr/requests', icon: 'ClipboardCheck', features: ['time.requests', 'time.leaves'], section: 'Time Management' },
  { label: 'Leaves', path: '/hr/leaves', icon: 'CalendarOff', features: ['time.leaves'], section: 'Time Management' },
  { label: 'Reports', path: '/hr/reports', icon: 'FileBarChart', features: ['time.reports'], section: 'Time Management' },
  { label: 'Employees', path: '/hr/employees', icon: 'Users', section: 'Organisation' },
  { label: 'Configuration', path: '/hr/configuration', icon: 'Settings', section: 'Organisation' },
];

/** Landing page for a role: where login, "/" and the error pages send a signed-in user. */
export function homePathForRole(role: UserRole): string {
  switch (role) {
    case 'SUPER_ADMIN':
    case 'SUPER_ADMIN_VIEWER':
      return '/super-admin/dashboard';
    case 'ADMIN':
      return '/admin/dashboard';
    case 'ACCOUNTANT':
      return '/admin/accounts/dashboard';
    default:
      return '/hr/dashboard';
  }
}

interface NavAccess {
  isFeatureEnabled: (f: FeatureKey) => boolean;
  isModuleEnabled: (m: ModuleKey) => boolean;
}

/** The nav items (and group children) the company is subscribed to; empty groups disappear. */
export function visibleNav(items: NavItem[], access: NavAccess): NavItem[] {
  const allowed = (i: NavItem) =>
    (!i.module || access.isModuleEnabled(i.module)) && (!i.features || i.features.some((f) => access.isFeatureEnabled(f)));
  return items
    .filter(allowed)
    .map((i) => (i.children ? { ...i, children: i.children.filter(allowed) } : i))
    .filter((i) => !i.children || i.children.length > 0);
}

export function getNavForRole(role: UserRole): NavItem[] {
  switch (role) {
    case 'SUPER_ADMIN':
    case 'SUPER_ADMIN_VIEWER':
      return SUPER_ADMIN_NAV;
    case 'ADMIN':
      return ADMIN_NAV;
    case 'HR':
      return HR_NAV;
    case 'ACCOUNTANT':
      return ACCOUNTS_NAV;
    default:
      return [];
  }
}
