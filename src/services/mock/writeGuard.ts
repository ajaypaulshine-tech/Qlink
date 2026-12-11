import { getActivityActor, getActivityActorRole } from './activityLog.service';

/**
 * Mock-layer stand-in for the server rule: a SUPER_ADMIN_VIEWER may read but never write.
 * The real API returns `403 READ_ONLY_ACCOUNT` for every non-GET request from that role.
 */
export function assertWritable(): void {
  if (getActivityActorRole() === 'SUPER_ADMIN_VIEWER') {
    throw new Error('Your account is read-only. You cannot make changes.');
  }
}

/**
 * Mock-layer stand-in for server-side tenancy: Admin may only touch records of their own company,
 * HR only those of their own sub-company. Super Admin roles are platform-wide.
 * Reports "not found" rather than "forbidden" so ids from other tenants reveal nothing.
 */
export function assertInScope(target: { companyId?: string; subCompanyId?: string }, label = 'Record'): void {
  const actor = getActivityActor();
  if (!actor) return;
  const outside =
    (actor.role === 'ADMIN' && target.companyId !== actor.companyId) ||
    (actor.role === 'HR' && target.subCompanyId !== actor.subCompanyId);
  if (outside) throw new Error(`${label} not found`);
}
