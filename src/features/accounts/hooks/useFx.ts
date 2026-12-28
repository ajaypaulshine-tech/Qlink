import { useMutation, useQuery } from '@tanstack/react-query';
import { fxService } from '@/services/api/accounts';
import { useFeatureAccess } from '@/features/modules/hooks/useModules';

/** Multi-currency queries. Mutations refresh every query when they succeed (lib/queryClient). */

const keys = {
  all: ['accounts', 'fx'] as const,
  currencies: () => [...keys.all, 'currencies'] as const,
  rates: (code: string) => [...keys.all, 'rates', code] as const,
  revaluations: () => [...keys.all, 'revaluations'] as const,
};
const fresh = { staleTime: 0, refetchOnWindowFocus: true };

/** Whether the company has the multi-currency add-on. */
export const useMultiCurrency = () => useFeatureAccess().isFeatureEnabled('accounts.multicurrency');

export function useCurrencies() {
  const on = useMultiCurrency();
  return useQuery({ queryKey: keys.currencies(), queryFn: () => fxService.currencies(), enabled: on, ...fresh });
}
export const useSaveCurrency = () => useMutation({ mutationFn: fxService.saveCurrency });
export const useRates = (code: string) => useQuery({ queryKey: keys.rates(code), queryFn: () => fxService.rates(code), enabled: !!code, ...fresh });
export const useSaveRate = () => useMutation({ mutationFn: ({ code, date, rate }: { code: string; date: string; rate: number }) => fxService.saveRate(code, date, rate) });
export const useRevaluations = () => useQuery({ queryKey: keys.revaluations(), queryFn: () => fxService.revaluations(), ...fresh });
export const usePreviewRevaluation = () =>
  useMutation({ mutationFn: ({ periodEnd, rates }: { periodEnd: string; rates: Record<string, number> }) => fxService.previewRevaluation(periodEnd, rates), meta: { keepOnMutation: true } });
export const usePostRevaluation = () =>
  useMutation({ mutationFn: ({ periodEnd, rates }: { periodEnd: string; rates: Record<string, number> }) => fxService.postRevaluation(periodEnd, rates) });
export const useCancelRevaluation = () => useMutation({ mutationFn: ({ id, reason }: { id: string; reason: string }) => fxService.cancelRevaluation(id, reason) });
