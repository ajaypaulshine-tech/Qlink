import {
  MODULES,
  defaultCompanyModules,
  featureName,
  isFeatureOn,
  isModuleOn,
  moduleName,
  type CompanyModules,
  type FeatureKey,
  type ModuleKey,
} from '@/config/modules';
import { sleep } from '@/lib/utils';
import { getActivityActor, getActivityActorRole, logActivity } from './activityLog.service';
import { getCompaniesSnapshot } from './company.service';
import { assertWritable } from './writeGuard';

/**
 * Which modules and features each company may use. Companies without an entry use the defaults.
 * Phase 2: a `company_modules` table; the API checks it on every request, exactly like
 * `assertFeatureEnabled` below.
 */
export const MODULES_STORAGE_KEY = 'attendanceiq-company-modules';

// Kept in localStorage (mock only) so a Super Admin's switches survive a page reload while testing.
/** What another tab last saved, or null when storage is empty or unavailable. */
function loadSaved(): Map<string, CompanyModules> | null {
  try {
    const raw = localStorage.getItem(MODULES_STORAGE_KEY);
    return raw ? new Map(Object.entries(JSON.parse(raw)) as Array<[string, CompanyModules]>) : null;
  } catch {
    return null;
  }
}

function persist(): void {
  try {
    localStorage.setItem(MODULES_STORAGE_KEY, JSON.stringify(Object.fromEntries(modulesByCompany)));
  } catch {
    /* storage blocked: settings still apply until the page reloads */
  }
}

/** Demo subscriptions: Qlink uses Accounts only. Everyone else gets the defaults. */
const SEEDED_MODULES: Record<string, CompanyModules> = {
  'company-006': { time: { enabled: false, features: {} }, accounts: { enabled: true, features: {} } },
};

let modulesByCompany = loadSaved() ?? new Map<string, CompanyModules>();

export const FEATURE_DISABLED_MESSAGE = 'is not enabled for your organisation. Contact your administrator.';

export function getCompanyModulesSync(companyId: string): CompanyModules {
  // Re-read storage so a change made in another tab (e.g. Super Admin there, HR here) applies at once.
  // If storage is empty or blocked, keep what this tab already knows.
  modulesByCompany = loadSaved() ?? modulesByCompany;
  return modulesByCompany.get(companyId) ?? SEEDED_MODULES[companyId] ?? defaultCompanyModules();
}

/** The acting user's company, or undefined for platform roles (Super Admins are never restricted). */
function actorCompanyId(): string | undefined {
  const actor = getActivityActor();
  if (!actor || actor.role === 'SUPER_ADMIN' || actor.role === 'SUPER_ADMIN_VIEWER') return undefined;
  return actor.companyId;
}

export function isFeatureEnabledForActor(feature: FeatureKey): boolean {
  const companyId = actorCompanyId();
  return !companyId || isFeatureOn(getCompanyModulesSync(companyId), feature);
}

/** Server-side gate: rejects the call when the user's company does not have this feature switched on. */
export function assertFeatureEnabled(feature: FeatureKey): void {
  const companyId = actorCompanyId();
  if (companyId && !isFeatureOn(getCompanyModulesSync(companyId), feature)) {
    throw new Error(`${featureName(feature)} ${FEATURE_DISABLED_MESSAGE}`);
  }
}

export function assertModuleEnabled(module: ModuleKey): void {
  const companyId = actorCompanyId();
  if (companyId && !isModuleOn(getCompanyModulesSync(companyId), module)) {
    throw new Error(`${moduleName(module)} ${FEATURE_DISABLED_MESSAGE}`);
  }
}

/** Readable summary of what changed, for the audit log. */
function describeChanges(before: CompanyModules, after: CompanyModules): string {
  const changes: string[] = [];
  for (const m of MODULES) {
    if (isModuleOn(before, m.key) !== isModuleOn(after, m.key)) {
      changes.push(`${m.name} ${isModuleOn(after, m.key) ? 'on' : 'off'}`);
    }
    for (const f of m.features) {
      const was = before[m.key]?.features[f.key] !== false;
      const now = after[m.key]?.features[f.key] !== false;
      if (was !== now) changes.push(`${f.name} ${now ? 'on' : 'off'}`);
    }
  }
  return changes.join(' · ') || 'No changes';
}

export const moduleService = {
  async getCompanyModules(companyId: string): Promise<CompanyModules> {
    await sleep(150);
    const own = actorCompanyId();
    if (own && own !== companyId) throw new Error('Company not found');
    return getCompanyModulesSync(companyId);
  },

  async updateCompanyModules(companyId: string, modules: CompanyModules): Promise<CompanyModules> {
    assertWritable();
    await sleep(400);
    if (getActivityActorRole() !== 'SUPER_ADMIN') throw new Error('Only a Super Admin can change modules');
    const company = getCompaniesSnapshot().find((c) => c.id === companyId);
    if (!company) throw new Error('Company not found');
    for (const m of MODULES) {
      if (m.comingSoon && modules[m.key]?.enabled) throw new Error(`${m.name} is not available yet`);
    }

    const before = getCompanyModulesSync(companyId);
    const next: CompanyModules = structuredClone(modules);
    modulesByCompany.set(companyId, next);
    persist();
    logActivity({
      action: 'UPDATED',
      module: 'Companies',
      target: `${company.name}: modules`,
      targetId: companyId,
      details: describeChanges(before, next),
      companyId,
    });
    return next;
  },
};
