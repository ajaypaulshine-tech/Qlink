import { useEffect } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { Dialog } from '@/components/ui/Dialog';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { DataTable, type Column } from '@/components/tables/DataTable';
import { useToast } from '@/components/feedback/ToastContext';
import { requiredText } from '@/lib/validation';
import type { Vehicle } from '@/types/accounts';
import { useSaveVehicle, useVehicles } from '../hooks/useAccounts';
import { useAccountsAccess, useExpenseTagLookups } from '../hooks/useAccountsAccess';
import { DocStatus } from '../components/Money';

const schema = z.object({
  code: requiredText('Plate number', { min: 2, max: 30 }),
  name: requiredText('Vehicle', { min: 2, max: 100 }),
  employeeId: z.string().optional(),
  status: z.enum(['ACTIVE', 'INACTIVE']),
});
type FormData = z.infer<typeof schema>;

/** Company vehicles that fuel, travel and maintenance expenses are tagged to. */
export function VehicleList({ onEdit }: { onEdit: (v: Vehicle) => void }) {
  const { data = [], isLoading, error, refetch } = useVehicles();
  const { employeeName } = useExpenseTagLookups();
  const { canManage } = useAccountsAccess();
  const columns: Column<Vehicle>[] = [
    { key: 'code', header: 'Plate number', sortable: true, sortValue: (r) => r.code, accessor: (r) => <span className="font-medium text-surface-900">{r.code}</span> },
    { key: 'name', header: 'Vehicle', sortable: true, sortValue: (r) => r.name, accessor: (r) => r.name },
    { key: 'driver', header: 'Usual driver', sortable: true, sortValue: (r) => employeeName(r.employeeId), accessor: (r) => employeeName(r.employeeId) || '-' },
    { key: 'status', header: 'Status', accessor: (r) => <DocStatus status={r.status} /> },
  ];
  return <DataTable data={data} columns={columns} keyExtractor={(r) => r.id} loading={isLoading} error={error ? (error as Error).message : null} onRetry={refetch}
    onRowClick={canManage ? onEdit : undefined}
    emptyState={{ title: 'No vehicles yet', description: 'Add company cars so fuel, travel and maintenance paid from bank or cash can be tagged to them and reported per vehicle.' }} />;
}

export function VehicleFormDialog({ open, onClose, vehicle }: { open: boolean; onClose: () => void; vehicle?: Vehicle }) {
  const toast = useToast();
  const save = useSaveVehicle();
  const { employees } = useExpenseTagLookups();
  const { register, handleSubmit, reset, formState: { errors, isSubmitting } } = useForm<FormData>({ resolver: zodResolver(schema), mode: 'onTouched' });

  useEffect(() => {
    if (!open) return;
    reset(vehicle
      ? { code: vehicle.code, name: vehicle.name, employeeId: vehicle.employeeId ?? '', status: vehicle.status }
      : { code: '', name: '', employeeId: '', status: 'ACTIVE' });
  }, [open, vehicle, reset]);

  async function onSubmit(data: FormData) {
    try {
      await save.mutateAsync({ id: vehicle?.id, ...data, employeeId: data.employeeId || undefined });
      toast.success(vehicle ? 'Vehicle updated' : 'Vehicle added', data.code);
      onClose();
    } catch (err) {
      toast.error('Could not save vehicle', err instanceof Error ? err.message : '');
    }
  }

  const drivers = employees.filter((e) => e.status === 'ACTIVE' || e.id === vehicle?.employeeId);
  return (
    <Dialog open={open} onClose={onClose} title={vehicle ? 'Edit vehicle' : 'Add vehicle'} dismissible={!isSubmitting}
      footer={<><Button variant="outline" onClick={onClose} disabled={isSubmitting}>Cancel</Button><Button form="vehicle-form" type="submit" loading={isSubmitting}>Save</Button></>}>
      <form id="vehicle-form" noValidate onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        <Input label="Plate number" required placeholder="e.g. 12-34567" error={errors.code?.message} {...register('code')} />
        <Input label="Vehicle" required placeholder="e.g. Toyota Hilux 2022" error={errors.name?.message} {...register('name')} />
        <Select label="Usual driver" hint="Filled in automatically when this vehicle is picked on an expense"
          options={[{ label: 'No usual driver', value: '' }, ...drivers.map((e) => ({ label: `${e.name} (${e.code})`, value: e.id }))]} {...register('employeeId')} />
        <Select label="Status" hint="Inactive vehicles (sold or off the road) cannot take new expenses"
          options={[{ label: 'Active', value: 'ACTIVE' }, { label: 'Inactive', value: 'INACTIVE' }]} {...register('status')} />
      </form>
    </Dialog>
  );
}
