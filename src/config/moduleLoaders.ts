import { Wallet } from 'lucide-react';

/** The branded loading screen shown when the user enters a product module. */
export interface ModuleLoaderInfo {
  key: string;
  /** Paths inside the module start with this. */
  prefix: string;
  name: string;
  tagline: string;
  icon: React.ElementType;
  /** Lines shown one after another while it loads. */
  steps: string[];
}

export const MODULE_LOADERS: ModuleLoaderInfo[] = [
  {
    key: 'accounts',
    prefix: '/admin/accounts',
    name: 'Accounts',
    tagline: 'Sales · Purchases · Banking · Inventory · Reports',
    icon: Wallet,
    steps: ['Opening your books', 'Balancing the ledgers', 'Almost ready'],
  },
];

export function moduleLoaderFor(pathname: string): ModuleLoaderInfo | null {
  return MODULE_LOADERS.find((m) => pathname.startsWith(m.prefix)) ?? null;
}
