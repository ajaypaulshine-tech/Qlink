import { useEffect, useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { Dialog } from '@/components/ui/Dialog';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { useToast } from '@/components/feedback/ToastContext';
import { useCreateDevice, useUpdateDevice } from '../hooks/useDevices';
import type { Device } from '@/types/device';
import { requiredText, codeField, macField, ipv4Field } from '@/lib/validation';

const schema = z.object({
  deviceId: codeField('Device ID', 3, 30),
  name: requiredText('Device name', { min: 2, max: 60 }),
  modelNumber: requiredText('Model number', { max: 50 }),
  serialNumber: codeField('Serial number', 3, 50),
  macAddress: macField,
  firmwareVersion: requiredText('Firmware version', { max: 20 }).regex(/^\d+(\.\d+){1,3}([-+][\w.]+)?$/, 'Use a version like 3.4.2'),
  ipAddress: ipv4Field,
});

type FormData = z.infer<typeof schema>;

export function DeviceFormDialog({ open, onClose, device }: { open: boolean; onClose: () => void; device?: Device | null }) {
  const toast = useToast();
  // The backend returns a device's secret once, at registration. Show it before the dialog closes.
  const [issued, setIssued] = useState<{ deviceId: string; secret: string } | null>(null);
  const create = useCreateDevice();
  const update = useUpdateDevice();
  const isEdit = !!device;
  const { register, handleSubmit, reset, formState: { errors, isSubmitting } } = useForm<FormData>({ resolver: zodResolver(schema), mode: 'onTouched' });

  useEffect(() => {
    if (!open) return;
    if (device) {
      reset({
        deviceId: device.deviceId,
        name: device.name,
        modelNumber: device.modelNumber,
        serialNumber: device.serialNumber,
        macAddress: device.macAddress,
        firmwareVersion: device.firmwareVersion,
        ipAddress: device.ipAddress,
      });
    } else {
      reset({ deviceId: '', name: '', modelNumber: '', serialNumber: '', macAddress: '', firmwareVersion: '', ipAddress: '' });
    }
  }, [device, open, reset]);

  async function onSubmit(data: FormData) {
    try {
      if (isEdit && device) {
        await update.mutateAsync({ id: device.id, payload: data });
        toast.success('Device updated', data.deviceId);
      } else {
        const created = await create.mutateAsync(data);
        toast.success('Device added', data.deviceId);
        const secret = (created as { secret?: string }).secret;
        if (secret) {
          setIssued({ deviceId: data.deviceId, secret });
          return;
        }
      }
      onClose();
    } catch (err) { toast.error(isEdit ? 'Failed to update device' : 'Failed to add device', err instanceof Error ? err.message : ''); }
  }

  function closeSecret() {
    setIssued(null);
    onClose();
  }

  if (issued) {
    return (
      <Dialog open={open} onClose={closeSecret} title="Device secret" size="md"
        footer={<Button onClick={closeSecret}>I have saved it</Button>}
      >
        <p className="text-sm text-muted-foreground mb-3">
          Configure this secret on device <strong>{issued.deviceId}</strong> together with its serial number. It is shown only
          once and cannot be retrieved later.
        </p>
        <code className="block break-all rounded-md border bg-muted px-3 py-2 text-sm select-all">{issued.secret}</code>
      </Dialog>
    );
  }

  return (
    <Dialog open={open} onClose={onClose} title={isEdit ? 'Edit Device' : 'Add New Device'} size="lg"
      footer={<><Button variant="outline" onClick={onClose}>Cancel</Button><Button form="device-form" type="submit" loading={isSubmitting}>{isEdit ? 'Save' : 'Add Device'}</Button></>}
    >
      <form noValidate id="device-form" onSubmit={handleSubmit(onSubmit)} className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <Input label="Device ID" required error={errors.deviceId?.message} {...register('deviceId')} placeholder="DEV-XXX-001" />
        <Input label="Device Name" required error={errors.name?.message} {...register('name')} placeholder="Main Entrance" />
        <Input label="Model Number" required error={errors.modelNumber?.message} {...register('modelNumber')} />
        <Input label="Serial Number" required error={errors.serialNumber?.message} {...register('serialNumber')} />
        <Input label="MAC Address" required error={errors.macAddress?.message} {...register('macAddress')} placeholder="00:1A:2B:3C:4D:5E" />
        <Input label="Firmware Version" required error={errors.firmwareVersion?.message} {...register('firmwareVersion')} />
        <Input label="IP Address" required error={errors.ipAddress?.message} {...register('ipAddress')} placeholder="192.168.1.100" />
      </form>
    </Dialog>
  );
}
