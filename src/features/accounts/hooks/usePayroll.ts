import { useMutation, useQuery } from '@tanstack/react-query';
import { payrollService } from '@/services/api/accounts';
import type { PayProfileInput, PayrollSettings } from '@/types/accounts';

/** Payroll queries. Mutations refresh every query when they succeed (lib/queryClient). */

const keys = {
  all: ['accounts', 'payroll'] as const,
  settings: () => [...keys.all, 'settings'] as const,
  profiles: () => [...keys.all, 'profiles'] as const,
  runs: () => [...keys.all, 'runs'] as const,
  run: (id: string) => [...keys.all, 'run', id] as const,
};
const fresh = { staleTime: 0, refetchOnWindowFocus: true };

export const usePayrollSettings = () => useQuery({ queryKey: keys.settings(), queryFn: () => payrollService.settings(), ...fresh });
export const useSavePayrollSettings = () => useMutation({ mutationFn: (input: PayrollSettings) => payrollService.saveSettings(input) });
export const usePayProfiles = () => useQuery({ queryKey: keys.profiles(), queryFn: () => payrollService.profiles(), ...fresh });
export const useSavePayProfile = () =>
  useMutation({ mutationFn: ({ employeeId, input }: { employeeId: string; input: PayProfileInput }) => payrollService.saveProfile(employeeId, input) });
export const usePayrollRuns = () => useQuery({ queryKey: keys.runs(), queryFn: () => payrollService.runs(), ...fresh });
export const usePayrollRun = (id: string) => useQuery({ queryKey: keys.run(id), queryFn: () => payrollService.run(id), enabled: !!id, ...fresh });
export const useCreatePayrollRun = () => useMutation({ mutationFn: payrollService.create });
export const useRecalculatePayroll = () => useMutation({ mutationFn: payrollService.recalculate });
export const useUpdatePayrollLine = () =>
  useMutation({
    mutationFn: ({ id, lineId, input }: { id: string; lineId: string; input: Parameters<typeof payrollService.updateLine>[2] }) =>
      payrollService.updateLine(id, lineId, input),
  });
export const usePostPayroll = () => useMutation({ mutationFn: ({ id, postingDate }: { id: string; postingDate?: string }) => payrollService.post(id, postingDate) });
export const usePayPayroll = () =>
  useMutation({ mutationFn: ({ id, accountId, date }: { id: string; accountId: string; date: string }) => payrollService.pay(id, accountId, date) });
export const useCancelPayroll = () => useMutation({ mutationFn: ({ id, reason }: { id: string; reason: string }) => payrollService.cancel(id, reason) });
export const useDeletePayroll = () => useMutation({ mutationFn: (id: string) => payrollService.remove(id) });
