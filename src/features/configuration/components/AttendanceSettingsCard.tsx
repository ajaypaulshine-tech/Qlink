import { useEffect } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { Card, CardHeader, CardBody } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Switch } from '@/components/ui/Switch';
import { useToast } from '@/components/feedback/ToastContext';
import { useAuthStore } from '@/store/authStore';
import { useAttendanceSettings, useUpdateAttendanceSettings } from '../hooks/useAttendanceSettings';
import { intInRange } from '@/lib/validation';
import type { AttendanceSettings } from '@/types/settings';

/** Shown until the company's saved settings load. */
const DEFAULT_ATTENDANCE_SETTINGS: AttendanceSettings = {
  lateGracePeriodMinutes: 15,
  earlyOutThresholdMinutes: 15,
  minimumWorkingHoursEnabled: false,
  overtimeThresholdMinutes: 30,
  overtimeEnabled: true,
  autoAbsent: false,
  casualLeaveDays: 12,
  sickLeaveDays: 10,
  earnedLeaveDays: 15,
};

const LEAVE_FIELDS = [
  { name: 'casualLeaveDays', label: 'Casual leave (days)' },
  { name: 'sickLeaveDays', label: 'Sick leave (days)' },
  { name: 'earnedLeaveDays', label: 'Earned leave (days)' },
] as const;

const schema = z.object({
  lateGracePeriodMinutes: intInRange('Late grace period', 0, 120),
  earlyOutThresholdMinutes: intInRange('Early-out threshold', 0, 120),
  minimumWorkingHoursEnabled: z.boolean(),
  overtimeThresholdMinutes: intInRange('Overtime threshold', 0, 240),
  overtimeEnabled: z.boolean(),
  autoAbsent: z.boolean(),
  casualLeaveDays: intInRange('Casual leave', 0, 366),
  sickLeaveDays: intInRange('Sick leave', 0, 366),
  earnedLeaveDays: intInRange('Earned leave', 0, 366),
});
type FormData = z.infer<typeof schema>;

export function AttendanceSettingsCard() {
  const toast = useToast();
  const { user } = useAuthStore();
  const { data, isLoading } = useAttendanceSettings(user?.companyId);
  const update = useUpdateAttendanceSettings(user?.companyId);

  const {
    register, handleSubmit, reset, watch, setValue,
    formState: { errors, isDirty },
  } = useForm<FormData>({
    resolver: zodResolver(schema),
    mode: 'onTouched',
    defaultValues: DEFAULT_ATTENDANCE_SETTINGS,
  });
  const overtimeEnabled = watch('overtimeEnabled');
  const autoAbsent = watch('autoAbsent');
  const minimumWorkingHoursEnabled = watch('minimumWorkingHoursEnabled');

  useEffect(() => {
    if (data) reset(data);
  }, [data, reset]);

  async function onSubmit(values: FormData) {
    try {
      await update.mutateAsync(values);
      reset(values);
      toast.success(
        'Attendance settings saved',
        values.minimumWorkingHoursEnabled
          ? 'Flexible timing is on — status now follows hours completed, not arrival/departure time'
          : 'Late, early-out and overtime are recalculated'
      );
    } catch {
      toast.error('Failed to save settings');
    }
  }

  return (
    <Card>
      <CardHeader title="Attendance Policy Settings" subtitle="Applies to every sub company under this company" />
      <CardBody>
        <form noValidate onSubmit={handleSubmit(onSubmit)} className="space-y-6 max-w-xl">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <Input
              label="Late Grace Period (minutes)"
              type="number"
              inputMode="numeric"
              min={0}
              max={120}
              step={1}
              required
              readOnly={isLoading}
              hint="Default grace for new shifts; each shift keeps its own"
              error={errors.lateGracePeriodMinutes?.message}
              {...register('lateGracePeriodMinutes', { valueAsNumber: true })}
            />
            <Input
              label="Early Out Threshold (minutes)"
              type="number"
              inputMode="numeric"
              min={0}
              max={120}
              step={1}
              required
              readOnly={isLoading}
              hint="Buffer before shift end"
              error={errors.earlyOutThresholdMinutes?.message}
              {...register('earlyOutThresholdMinutes', { valueAsNumber: true })}
            />
            <Input
              label="Overtime Threshold (minutes)"
              type="number"
              inputMode="numeric"
              min={0}
              max={240}
              step={1}
              required
              // readOnly (not disabled): a disabled field is dropped from the form values and would fail validation.
              readOnly={isLoading || !overtimeEnabled}
              className={!overtimeEnabled ? 'bg-surface-50 text-surface-400' : undefined}
              hint="Minutes after shift end before overtime counts"
              error={errors.overtimeThresholdMinutes?.message}
              {...register('overtimeThresholdMinutes', { valueAsNumber: true })}
            />
          </div>

          <div className="pt-4 border-t border-surface-100">
            <p className="text-sm font-semibold text-surface-900">Leave allowance per year</p>
            <p className="mt-0.5 text-xs text-surface-500">
              Days every employee gets each calendar year. Leave requests beyond what is left are refused. Unpaid leave has no limit.
            </p>
            <div className="mt-3 grid grid-cols-1 gap-4 sm:grid-cols-3">
              {LEAVE_FIELDS.map((f) => (
                <Input
                  key={f.name}
                  label={f.label}
                  type="number"
                  inputMode="numeric"
                  min={0}
                  max={366}
                  step={1}
                  required
                  readOnly={isLoading}
                  error={errors[f.name]?.message}
                  {...register(f.name, { valueAsNumber: true })}
                />
              ))}
            </div>
          </div>

          <div className="pt-4 border-t border-surface-100">
            <Switch
              checked={minimumWorkingHoursEnabled}
              onChange={(v) => setValue('minimumWorkingHoursEnabled', v, { shouldDirty: true })}
              label="Enable Flexible Timing (Minimum Working Hours)"
            />
            <p className="mt-1.5 text-xs text-surface-500 max-w-lg">
              Optional. When on, arrival and departure time no longer decide Late / Early Out for any shift
              with a minimum working hours value — an employee is marked Present as soon as they complete
              that many hours that day, whenever they punch in and out. Set the minimum hours per shift
              under Configuration → Shifts; shifts left blank keep the usual start/end-time rules.
            </p>
          </div>

          <div className="flex flex-col items-start gap-4 pt-4 border-t border-surface-100">
            <Switch checked={overtimeEnabled} onChange={(v) => setValue('overtimeEnabled', v, { shouldDirty: true })} label="Enable Overtime Tracking" />
            <Switch checked={autoAbsent} onChange={(v) => setValue('autoAbsent', v, { shouldDirty: true })} label="Auto-mark absent after midnight" />
          </div>
          <div className="flex items-center gap-3">
            <Button type="submit" loading={update.isPending} disabled={isLoading || !isDirty}>Save Attendance Settings</Button>
            {isDirty && <Button type="button" variant="ghost" onClick={() => reset()}>Discard</Button>}
          </div>
        </form>
      </CardBody>
    </Card>
  );
}
