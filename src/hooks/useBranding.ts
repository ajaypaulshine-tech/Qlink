import { useEffect, useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { brandingService } from '@/services';
import { useAuthStore } from '@/store/authStore';
import { queryClient } from '@/lib/queryClient';
import { clearSavedLogo, readSavedLogo, saveLogo } from '@/lib/savedLogo';
import { sleep } from '@/lib/utils';
import type { AuthUser, UserRole } from '@/types/auth';

export const BRANDING_KEY = ['branding'];

/** Sign-in waits at most this long for the logo; a slower one finishes loading in the app. */
const SIGN_IN_WAIT_MS = 3000;

const hasBranding = (role?: UserRole) => role === 'ADMIN' || role === 'HR' || role === 'ACCOUNTANT';

/** Loads the logo as part of signing in, so the first page already has it. Never fails the sign-in. */
export async function preloadBranding(user: AuthUser, token: string): Promise<void> {
  if (!hasBranding(user.role)) return;
  const loading = queryClient.prefetchQuery({
    queryKey: BRANDING_KEY,
    queryFn: () => brandingService.getWithToken(token),
    meta: { keepOnMutation: true },
  });
  await Promise.race([loading, sleep(SIGN_IN_WAIT_MS)]);
}

/** The signed-in company's name and logos. Super Admins have none: they see the Strata mark. */
export function useBranding() {
  const role = useAuthStore((s) => s.user?.role);
  return useQuery({
    queryKey: BRANDING_KEY,
    queryFn: () => brandingService.get(),
    enabled: hasBranding(role),
    staleTime: Infinity,
    // The logo changes only through the Branding card, which updates this query itself.
    meta: { keepOnMutation: true },
  });
}

/**
 * The sidebar logo: the sub company's own (HR), else the company's; no `src` shows the Strata mark.
 * Until the server answers, the copy saved in this browser is used; `loading` means there is none yet.
 */
export function useTenantLogo(): { src?: string; loading: boolean } {
  const user = useAuthStore((s) => s.user);
  const userId = user?.id;
  const { data, isPending } = useBranding();
  const saved = useMemo(() => readSavedLogo(userId), [userId]);
  const current = data?.logoUrl ?? data?.companyLogoUrl;

  useEffect(() => {
    if (!userId || !data) return;
    if (!current) {
      clearSavedLogo();
      return;
    }
    let cancelled = false;
    void saveLogo(userId, current, () => cancelled);
    return () => {
      cancelled = true;
    };
  }, [userId, data, current]);

  const src = data ? current : saved;
  return { src, loading: !src && isPending && hasBranding(user?.role) };
}
