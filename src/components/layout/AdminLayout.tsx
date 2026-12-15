import { useEffect } from 'react';
import { Building2 } from 'lucide-react';
import { AppLayout } from './AppLayout';
import { ADMIN_NAV, getNavForRole } from '@/config/navigation';
import { ROLE_LABELS } from '@/config/permissions';
import { useAuthStore } from '@/store/authStore';
import { useUIStore } from '@/store/uiStore';
import { SubCompanySelector } from './SubCompanySelector';

/** The company portal (`/admin`): Admins get everything, Accountants only the Accounts package. */
export function AdminLayout() {
  const { user } = useAuthStore();
  const { setSelectedSubCompany } = useUIStore();
  const isAccountant = user?.role === 'ACCOUNTANT';

  // Reset selection when Admin mounts (e.g. fresh login)
  useEffect(() => {
    setSelectedSubCompany('');
  }, [setSelectedSubCompany]);

  // Accounts are kept per company, so an Accountant has no sub company to pick.
  const contextLabel = !user?.companyId ? null : isAccountant ? (
    <div className="hidden sm:flex items-center gap-1.5 text-sm pl-2 border-l border-surface-200">
      <Building2 className="h-3.5 w-3.5 text-surface-400" />
      <span className="font-medium text-surface-700">{user.companyName ?? 'Company'}</span>
    </div>
  ) : (
    <SubCompanySelector
      companyId={user.companyId}
      companyName={user.companyName ?? 'Company'}
    />
  );

  return (
    <AppLayout
      navItems={user ? getNavForRole(user.role) : ADMIN_NAV}
      roleName={user ? ROLE_LABELS[user.role] : 'Admin'}
      contextLabel={contextLabel}
    />
  );
}
