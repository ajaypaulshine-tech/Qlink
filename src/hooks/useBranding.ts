import { useQuery } from '@tanstack/react-query';
import { brandingService } from '@/services';
import { useAuthStore } from '@/store/authStore';

export const BRANDING_KEY = ['branding'];

/** The signed-in company's name and logos. Super Admins have none: they see the Strata mark. */
export function useBranding() {
  const role = useAuthStore((s) => s.user?.role);
  const tenant = role === 'ADMIN' || role === 'HR' || role === 'ACCOUNTANT';
  return useQuery({
    queryKey: BRANDING_KEY,
    queryFn: () => brandingService.get(),
    enabled: tenant,
    staleTime: Infinity,
    // The logo changes only through the Branding card, which updates this query itself.
    meta: { keepOnMutation: true },
  });
}

/** The sidebar logo: the sub company's own (HR), else the company's; undefined shows the Strata mark. */
export function useTenantLogo(): string | undefined {
  const { data } = useBranding();
  return data?.logoUrl ?? data?.companyLogoUrl;
}
