import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { moduleService } from '@/services';
import { useAuthStore } from '@/store/authStore';
import { isSuperAdminRole } from '@/config/permissions';
import { isFeatureOn, isModuleOn, type CompanyModules, type FeatureKey, type ModuleKey } from '@/config/modules';

export const moduleKeys = {
  all: ['companyModules'] as const,
  company: (companyId: string) => [...moduleKeys.all, companyId] as const,
};

export function useCompanyModules(companyId: string | undefined) {
  return useQuery({
    queryKey: moduleKeys.company(companyId ?? ''),
    queryFn: () => moduleService.getCompanyModules(companyId!),
    enabled: !!companyId,
    // A Super Admin can switch a feature off while someone is using it, so re-check on every
    // page mount and when the tab regains focus. The call is cheap.
    staleTime: 0,
    refetchOnWindowFocus: true,
  });
}

export function useUpdateCompanyModules() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ companyId, modules }: { companyId: string; modules: CompanyModules }) =>
      moduleService.updateCompanyModules(companyId, modules),
    onSuccess: (_data, { companyId }) => {
      qc.invalidateQueries({ queryKey: moduleKeys.company(companyId) });
    },
  });
}

export interface FeatureAccess {
  isLoading: boolean;
  isFeatureEnabled: (feature: FeatureKey) => boolean;
  isModuleEnabled: (module: ModuleKey) => boolean;
}

/** What the signed-in user's company may use. Super Admin roles are never restricted. */
export function useFeatureAccess(): FeatureAccess {
  const { user } = useAuthStore();
  const platform = isSuperAdminRole(user?.role);
  const { data: modules, isLoading } = useCompanyModules(platform ? undefined : user?.companyId);
  return {
    isLoading: !platform && isLoading,
    isFeatureEnabled: (feature) => platform || isFeatureOn(modules, feature),
    isModuleEnabled: (module) => platform || isModuleOn(modules, module),
  };
}
