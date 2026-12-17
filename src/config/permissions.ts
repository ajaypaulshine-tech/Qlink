import type { UserRole } from '@/types/auth';

export type Permission =
  | 'companies:create'
  | 'companies:update'
  | 'companies:delete'
  | 'companies:view'
  | 'subCompanies:create'
  | 'subCompanies:update'
  | 'subCompanies:view'
  | 'devices:create'
  | 'devices:update'
  | 'devices:view'
  | 'devices:allocate'
  | 'devices:deallocate'
  | 'admins:create'
  | 'admins:update'
  | 'admins:view'
  | 'hr:create'
  | 'hr:update'
  | 'hr:view'
  | 'employees:create'
  | 'employees:update'
  | 'employees:delete'
  | 'employees:view'
  | 'shifts:manage'
  | 'shifts:view'
  | 'holidays:manage'
  | 'holidays:view'
  | 'attendance:view'
  | 'attendance:manage'
  | 'requests:view'
  | 'requests:create'
  | 'requests:approve'
  | 'reports:view'
  | 'reports:generate'
  | 'configuration:view'
  | 'configuration:manage'
  | 'activityLogs:view'
  | 'dashboard:super'
  | 'dashboard:admin'
  | 'dashboard:hr'
  | 'accounts:view'
  | 'accounts:manage'
  | 'accounts:viewMargin'
  | 'accounts:setup';

export const ROLE_PERMISSIONS: Record<UserRole, Permission[]> = {
  SUPER_ADMIN: [
    'companies:create',
    'companies:update',
    'companies:delete',
    'companies:view',
    'subCompanies:create',
    'subCompanies:update',
    'subCompanies:view',
    'devices:create',
    'devices:update',
    'devices:view',
    'devices:allocate',
    'devices:deallocate',
    'admins:create',
    'admins:update',
    'admins:view',
    'hr:create',
    'hr:update',
    'hr:view',
    'employees:view',
    'shifts:view',
    'holidays:view',
    'attendance:view',
    'reports:view',
    'activityLogs:view',
    'dashboard:super',
  ],
  // Read-only mirror of SUPER_ADMIN: every *:view permission, no create / update / delete / allocate.
  SUPER_ADMIN_VIEWER: [
    'companies:view',
    'subCompanies:view',
    'devices:view',
    'admins:view',
    'hr:view',
    'employees:view',
    'shifts:view',
    'holidays:view',
    'attendance:view',
    'reports:view',
    'activityLogs:view',
    'dashboard:super',
  ],
  ADMIN: [
    'companies:view',
    'subCompanies:view',
    'devices:view',
    'hr:create',
    'hr:update',
    'hr:view',
    'employees:create',
    'employees:update',
    'employees:view',
    'shifts:manage',
    'shifts:view',
    'holidays:manage',
    'holidays:view',
    'attendance:view',
    'attendance:manage',
    'requests:view',
    'requests:create',
    'requests:approve',
    'reports:view',
    'reports:generate',
    'configuration:view',
    'configuration:manage',
    'dashboard:admin',
    // Accounts (only usable when the company has the Accounts module)
    'accounts:view',
    'accounts:manage',
    'accounts:viewMargin',
    'accounts:setup',
  ],
  HR: [
    'employees:create',
    'employees:update',
    'employees:view',
    'shifts:manage',
    'shifts:view',
    'holidays:manage',
    'holidays:view',
    'attendance:view',
    'attendance:manage',
    'requests:view',
    'requests:create',
    'reports:view',
    'reports:generate',
    'configuration:view',
    'configuration:manage',
    'dashboard:hr',
  ],
  // Works only in the company's Accounts package (the backend refuses every other API).
  ACCOUNTANT: [
    'accounts:view',
    'accounts:manage',
    'accounts:viewMargin',
    'accounts:setup',
  ],
};

/** Roles that use the platform-level (`/super-admin`) portal. */
export const SUPER_ADMIN_ROLES: UserRole[] = ['SUPER_ADMIN', 'SUPER_ADMIN_VIEWER'];

export function isSuperAdminRole(role?: UserRole | null): boolean {
  return !!role && SUPER_ADMIN_ROLES.includes(role);
}

/** Human-readable role names, shared by badges, the profile page and the top bar. */
export const ROLE_LABELS: Record<UserRole, string> = {
  SUPER_ADMIN: 'Super Admin',
  SUPER_ADMIN_VIEWER: 'Super Admin (Read-only)',
  ADMIN: 'Admin',
  HR: 'HR',
  ACCOUNTANT: 'Accountant',
};

export function hasPermission(role: UserRole, permission: Permission): boolean {
  return ROLE_PERMISSIONS[role]?.includes(permission) ?? false;
}

export function hasRole(userRole: UserRole, requiredRole: UserRole): boolean {
  return userRole === requiredRole;
}

export function hasAnyRole(userRole: UserRole, roles: UserRole[]): boolean {
  return roles.includes(userRole);
}

export function canAccess(role: UserRole, permissions: Permission[]): boolean {
  return permissions.every((p) => hasPermission(role, p));
}

export function canAccessAny(role: UserRole, permissions: Permission[]): boolean {
  return permissions.some((p) => hasPermission(role, p));
}

/**
 * Who may edit or (de)activate whom. Nobody changes their own account here (that is the Profile page),
 * Super Admin accounts are never managed from the Users screen, and Admin manages only the HR and Accountant
 * users of their company.
 */
/**
 * Who may set a new password for someone else: the Super Admin for every user, an Admin for the users they manage.
 * Nobody resets their own here; that is the Profile page's change password, which asks for the current one.
 */
export function canResetPassword(actor: { id: string; role: string; companyId?: string } | null, target: { id: string; role: string; companyId?: string }): boolean {
  if (!actor || actor.id === target.id) return false;
  return actor.role === 'SUPER_ADMIN' || canManageUser(actor, target);
}

export function canManageUser(actor: { id: string; role: string; companyId?: string } | null, target: { id: string; role: string; companyId?: string }): boolean {
  if (!actor || actor.id === target.id || target.role === 'SUPER_ADMIN') return false;
  if (actor.role === 'SUPER_ADMIN') return true;
  return actor.role === 'ADMIN' && (target.role === 'HR' || target.role === 'ACCOUNTANT') && target.companyId === actor.companyId;
}
