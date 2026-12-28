import { useMutation, useQuery } from '@tanstack/react-query';
import { reminderService } from '@/services/api/accounts';
import type { ReminderChannel, ReminderSettings } from '@/types/accounts';

/** Payment reminder queries. Mutations refresh every query when they succeed (lib/queryClient). */

const keys = {
  all: ['accounts', 'reminders'] as const,
  list: (asOf?: string) => [...keys.all, 'list', asOf] as const,
  settings: () => [...keys.all, 'settings'] as const,
};
const fresh = { staleTime: 0, refetchOnWindowFocus: true };

export const useDueReminders = (asOf?: string) => useQuery({ queryKey: keys.list(asOf), queryFn: () => reminderService.list(asOf), ...fresh });
export const useReminderSettings = () => useQuery({ queryKey: keys.settings(), queryFn: () => reminderService.settings(), ...fresh });
export const useSaveReminderSettings = () =>
  useMutation({ mutationFn: (input: Pick<ReminderSettings, 'daysBefore' | 'repeatDays' | 'message'>) => reminderService.saveSettings(input) });
export const useRecordReminder = () =>
  useMutation({ mutationFn: ({ customerId, channel, note }: { customerId: string; channel: ReminderChannel; note?: string }) => reminderService.record(customerId, channel, note) });
