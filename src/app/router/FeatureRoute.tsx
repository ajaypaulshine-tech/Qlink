import { Navigate, Outlet } from 'react-router-dom';
import { useAuthStore } from '@/store/authStore';
import { getNavForRole, visibleNav } from '@/config/navigation';
import { Skeleton } from '@/components/ui/Skeleton';
import { FeatureDisabled } from '@/features/modules/components/FeatureDisabled';
import { useFeatureAccess } from '@/features/modules/hooks/useModules';
import { featureName, moduleName, type FeatureKey, type ModuleKey } from '@/config/modules';

interface FeatureRouteProps {
  /** Any one of these features unlocks the routes. */
  features?: FeatureKey[];
  /** The whole module must be on. */
  module?: ModuleKey;
  /** Landing pages: instead of the "not enabled" message, go to the first area the company has. */
  redirectToFirstAvailable?: boolean;
}

/**
 * Guards routes by what the company is subscribed to. A turned-off feature shows the
 * "contact your administrator" page, including when the user follows an old link to it.
 */
export function FeatureRoute({ features, module, redirectToFirstAvailable }: FeatureRouteProps) {
  const access = useFeatureAccess();
  const { user } = useAuthStore();
  if (access.isLoading) {
    return (
      <div className="page-container space-y-4">
        <Skeleton className="h-8 w-48" />
        <Skeleton className="h-48" />
      </div>
    );
  }
  const allowed =
    (!module || access.isModuleEnabled(module)) &&
    (!features || features.some((f) => access.isFeatureEnabled(f)));
  if (!allowed && redirectToFirstAvailable && user) {
    // Prefer a subscribed product area (Time Management, Accounts) over core pages like Employees.
    const items = visibleNav(getNavForRole(user.role), access);
    const first = items.find((i) => i.module || i.features) ?? items[0];
    const target = first?.children?.[0] ?? first;
    if (target) return <Navigate to={target.path} replace />;
  }
  if (!allowed) {
    const name = features?.length ? featureName(features[0]!) : moduleName(module!);
    return <FeatureDisabled name={name} />;
  }
  return <Outlet />;
}
