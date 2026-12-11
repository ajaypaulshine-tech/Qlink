/**
 * Product modules a company can be subscribed to, and the features inside each one.
 * A Super Admin turns modules and features on or off per company (Companies → company → Modules).
 * A feature is usable only when its module AND the feature itself are on.
 *
 * To add a module (e.g. Accounts): add its features here, drop `comingSoon`, then guard its routes
 * with <FeatureRoute> and tag its nav items with `feature` / `module` in config/navigation.ts.
 */

export type ModuleKey = 'time' | 'accounts';

export type FeatureKey =
  | 'time.attendance'
  | 'time.requests'
  | 'time.leaves'
  | 'time.reports'
  | 'time.devices'
  | 'accounts.sales'
  | 'accounts.purchases'
  | 'accounts.banking'
  | 'accounts.accounting'
  | 'accounts.inventory'
  | 'accounts.reports';

export interface FeatureDefinition {
  key: FeatureKey;
  name: string;
  description: string;
}

export interface ModuleDefinition {
  key: ModuleKey;
  name: string;
  description: string;
  /** Listed so Super Admins can see it, but it cannot be switched on yet. */
  comingSoon?: boolean;
  features: FeatureDefinition[];
}

export const MODULES: ModuleDefinition[] = [
  {
    key: 'time',
    name: 'Time Management',
    description: 'Punch devices, attendance, shifts, holidays, requests and leave.',
    features: [
      { key: 'time.attendance', name: 'Attendance', description: 'Daily and monthly attendance, manual entries and attendance details.' },
      { key: 'time.requests', name: 'Requests', description: 'Regularization and missing-punch requests with Admin approval.' },
      { key: 'time.leaves', name: 'Leaves', description: 'Leave applications, leave balances and marking absent days as leave.' },
      { key: 'time.reports', name: 'Reports', description: 'Daily, monthly, employee and multi-employee reports and exports.' },
      { key: 'time.devices', name: 'Devices', description: "The company's view of its punch devices and their punch logs." },
    ],
  },
  {
    key: 'accounts',
    name: 'Accounts',
    description: 'KWD accounting: sales, purchases, banking, general ledger, inventory and financial reports.',
    features: [
      { key: 'accounts.sales', name: 'Sales', description: 'Customers, quotations, invoices, delivery notes, credit notes and receipts.' },
      { key: 'accounts.purchases', name: 'Purchases', description: 'Vendors, purchase bills, purchase returns and vendor payments.' },
      { key: 'accounts.banking', name: 'Banking', description: 'Bank accounts, bank receipts and payments, and bank reconciliation.' },
      { key: 'accounts.accounting', name: 'Accounting', description: 'Chart of accounts, journal and contra vouchers, number series and settings.' },
      { key: 'accounts.inventory', name: 'Inventory', description: 'Item master, stock report, stock adjustments and item ledger.' },
      { key: 'accounts.reports', name: 'Reports', description: 'Financial statements, ageing, analysis, debtors/creditors and job costing.' },
    ],
  },
];

export interface ModuleSetting {
  enabled: boolean;
  /** Missing entries count as on, so a newly added feature is available to existing subscribers. */
  features: Partial<Record<FeatureKey, boolean>>;
}

export type CompanyModules = Record<ModuleKey, ModuleSetting>;

export function moduleOf(feature: FeatureKey): ModuleKey {
  return feature.split('.')[0] as ModuleKey;
}

export function featureName(feature: FeatureKey): string {
  return MODULES.flatMap((m) => m.features).find((f) => f.key === feature)?.name ?? feature;
}

export function moduleName(module: ModuleKey): string {
  return MODULES.find((m) => m.key === module)?.name ?? module;
}

/** New companies get Time Management with every feature; Accounts stays off until it ships. */
export function defaultCompanyModules(): CompanyModules {
  return {
    time: { enabled: true, features: {} },
    accounts: { enabled: false, features: {} },
  };
}

export function isModuleOn(modules: CompanyModules | undefined, module: ModuleKey): boolean {
  return !!modules?.[module]?.enabled;
}

export function isFeatureOn(modules: CompanyModules | undefined, feature: FeatureKey): boolean {
  const setting = modules?.[moduleOf(feature)];
  return !!setting?.enabled && setting.features[feature] !== false;
}
