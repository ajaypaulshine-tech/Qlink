import { useEffect } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { Dialog } from '@/components/ui/Dialog';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { useToast } from '@/components/feedback/ToastContext';
import { codeField, requiredText } from '@/lib/validation';
import type { Job } from '@/types/accounts';
import { useCustomers, useSaveJob } from '../hooks/useAccounts';

const schema = z.object({
  code: codeField('Job code', 2, 30),
  name: requiredText('Job name', { min: 3, max: 100 }),
  customerId: z.string().optional(),
  status: z.enum(['OPEN', 'CLOSED']),
});
type FormData = z.infer<typeof schema>;

/** Job / project reference used to tag quotations, invoices, bills and expenses (BR-REP-06). */
export function JobFormDialog({ open, onClose, job }: { open: boolean; onClose: () => void; job?: Job }) {
  const toast = useToast();
  const save = useSaveJob();
  const { data: customers = [] } = useCustomers();
  const { register, handleSubmit, reset, formState: { errors, isSubmitting } } = useForm<FormData>({
    resolver: zodResolver(schema),
    mode: 'onTouched',
  });

  useEffect(() => {
    if (!open) return;
    reset(job ? { code: job.code, name: job.name, customerId: job.customerId ?? '', status: job.status } : { code: `JOB-${new Date().getFullYear()}-`, name: '', customerId: '', status: 'OPEN' });
  }, [open, job, reset]);

  async function onSubmit(data: FormData) {
    try {
      await save.mutateAsync({ id: job?.id, ...data });
      toast.success(job ? 'Job updated' : 'Job created', data.code);
      onClose();
    } catch (err) {
      toast.error('Could not save job', err instanceof Error ? err.message : '');
    }
  }

  return (
    <Dialog open={open} onClose={onClose} title={job ? 'Edit job' : 'New job'} dismissible={!isSubmitting}
      footer={<><Button variant="outline" onClick={onClose} disabled={isSubmitting}>Cancel</Button><Button form="job-form" type="submit" loading={isSubmitting}>Save</Button></>}>
      <form id="job-form" noValidate onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        <Input label="Job code" required error={errors.code?.message} {...register('code')} />
        <Input label="Job name" required error={errors.name?.message} {...register('name')} />
        <Select label="Customer" options={[{ label: 'No customer', value: '' }, ...customers.map((c) => ({ label: `${c.party.code} · ${c.party.name}`, value: c.party.id }))]} {...register('customerId')} />
        <Select label="Status" options={[{ label: 'Open', value: 'OPEN' }, { label: 'Closed', value: 'CLOSED' }]} {...register('status')} />
      </form>
    </Dialog>
  );
}
