import { useState } from 'react';
import { Clock, Wallet, type LucideIcon } from 'lucide-react';
import { Card, CardHeader, CardBody } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Switch } from '@/components/ui/Switch';
import { FieldsSkeleton } from '@/components/ui/Skeleton';
import { ConfirmDialog } from '@/components/ui/Dialog';
import { ErrorState } from '@/components/feedback/ErrorState';
import { useToast } from '@/components/feedback/ToastContext';
import { useCompanyModules, useUpdateCompanyModules } from '@/features/modules/hooks/useModules';
import { MODULES, featureSwitchedOn, type CompanyModules, type FeatureKey, type ModuleKey } from '@/config/modules';
import { cn } from '@/lib/utils';

const MODULE_ICONS: Record<ModuleKey, LucideIcon> = { time: Clock, accounts: Wallet };

interface Props {
  companyId: string;
  companyName: string;
  /** Only a full Super Admin can change modules; the read-only one sees the switches disabled. */
  canEdit: boolean;
}

/**
 * Super Admin: which modules and features this company can use.
 * Each switch saves immediately; switching a whole module off asks for confirmation first.
 */
export function CompanyModulesCard({ companyId, companyName, canEdit }: Props) {
  const toast = useToast();
  const { data: modules, isLoading, error, refetch } = useCompanyModules(companyId);
  const update = useUpdateCompanyModules();
  const [confirmOff, setConfirmOff] = useState<ModuleKey | null>(null);

  if (error) return <ErrorState title="Could not load modules" onRetry={refetch} />;
  if (isLoading || !modules) return <Card><CardBody><FieldsSkeleton rows={6} /></CardBody></Card>;

  async function save(next: CompanyModules, message: string) {
    try {
      await update.mutateAsync({ companyId, modules: next });
      toast.success(message, `${companyName}: users see the change on their next page load`);
    } catch (err) {
      toast.error('Could not update modules', err instanceof Error ? err.message : '');
    }
  }

  function setModule(key: ModuleKey, enabled: boolean) {
    if (!modules) return;
    const name = MODULES.find((m) => m.key === key)?.name ?? key;
    void save({ ...modules, [key]: { ...modules[key], enabled } }, `${name} turned ${enabled ? 'on' : 'off'}`);
  }

  function setFeature(module: ModuleKey, feature: FeatureKey, name: string, on: boolean) {
    if (!modules) return;
    void save(
      { ...modules, [module]: { ...modules[module], features: { ...modules[module].features, [feature]: on } } },
      `${name} turned ${on ? 'on' : 'off'}`
    );
  }

  const pendingModule = MODULES.find((m) => m.key === confirmOff);

  return (
    <div className="space-y-4">
      <p className="text-sm text-surface-500">
        Choose what {companyName} can use. Changes save immediately. Turning something off hides it for every Admin and
        HR user of this company, and links to it show a "contact your administrator" message.
      </p>

      {MODULES.map((m) => {
        const Icon = MODULE_ICONS[m.key];
        const moduleOn = !!modules[m.key]?.enabled;
        return (
          <Card key={m.key}>
            <CardHeader
              action={
                <Switch
                  checked={moduleOn}
                  onChange={(on) => (on ? setModule(m.key, true) : setConfirmOff(m.key))}
                  disabled={!canEdit || m.comingSoon || update.isPending}
                  label={moduleOn ? 'On' : 'Off'}
                />
              }
            >
              <div className="flex items-center gap-3">
                <div className={cn('flex h-9 w-9 items-center justify-center rounded-xl', moduleOn ? 'bg-brand-50 text-brand-600' : 'bg-surface-100 text-surface-400')}>
                  <Icon className="h-4 w-4" />
                </div>
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <h3 className="font-semibold text-surface-900">{m.name}</h3>
                    {m.comingSoon && <Badge variant="warning">Coming soon</Badge>}
                  </div>
                  <p className="text-sm text-surface-500">{m.description}</p>
                </div>
              </div>
            </CardHeader>
            {m.features.length > 0 && (
              <CardBody className="divide-y divide-surface-100 py-0">
                {m.features.map((f) => {
                  const on = featureSwitchedOn(modules[m.key], f.key);
                  return (
                    <div key={f.key} className={cn('flex items-center justify-between gap-4 py-3', !moduleOn && 'opacity-50')}>
                      <div className="min-w-0">
                        <p className="text-sm font-medium text-surface-900">{f.name}</p>
                        <p className="text-xs text-surface-500">{f.description}</p>
                      </div>
                      <Switch
                        checked={moduleOn && on}
                        onChange={(next) => setFeature(m.key, f.key, f.name, next)}
                        disabled={!canEdit || !moduleOn || update.isPending}
                        size="sm"
                        label={f.name}
                        hideLabel
                      />
                    </div>
                  );
                })}
              </CardBody>
            )}
          </Card>
        );
      })}

      <ConfirmDialog
        open={!!pendingModule}
        onClose={() => setConfirmOff(null)}
        onConfirm={() => {
          if (pendingModule) setModule(pendingModule.key, false);
          setConfirmOff(null);
        }}
        title={`Turn off ${pendingModule?.name ?? ''}?`}
        description={`Every Admin and HR user of ${companyName} loses access to all of ${pendingModule?.name ?? 'this module'}. You can turn it back on at any time; no data is deleted.`}
        confirmLabel="Turn off"
      />
    </div>
  );
}
