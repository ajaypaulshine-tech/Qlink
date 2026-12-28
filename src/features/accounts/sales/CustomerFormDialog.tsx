import { useEffect, useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { Dialog } from '@/components/ui/Dialog';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { useToast } from '@/components/feedback/ToastContext';
import { codeField, intInRange, optionalText, requiredText, LIMITS } from '@/lib/validation';
import type { Customer, Vendor } from '@/types/accounts';
import type { Fils } from '@/lib/money';
import { DecimalInput } from '../components/Money';
import { useCurrencies, useMultiCurrency } from '../hooks/useFx';
import { useSaveCustomer } from '../hooks/useAccounts';

const schema = z.object({
  code: codeField('Code'),
  name: requiredText('Name', { min: 2, max: LIMITS.title }),
  contactPerson: optionalText('Contact person', LIMITS.name),
  phone: z.string().trim().max(20, 'Phone must be 20 characters or fewer').regex(/^[+0-9\s\-()]*$/, 'Digits, spaces, + - ( ) only').optional(),
  email: z.union([z.literal(''), z.string().trim().email('Enter a valid email address')]).optional(),
  address: optionalText('Address', 200),
  registrationNo: optionalText('Civil ID / CR number', 30),
  paymentTermsDays: intInRange('Payment terms', 0, 365),
  status: z.enum(['ACTIVE', 'INACTIVE']),
});
type FormData = z.infer<typeof schema>;

const EMPTY: FormData = { code: '', name: '', contactPerson: '', phone: '', email: '', address: '', registrationNo: '', paymentTermsDays: 30, status: 'ACTIVE' };

interface Props {
  open: boolean;
  onClose: () => void;
  customer?: Customer;
  /** Reused for vendors: pass the vendor and a save function. */
  vendor?: Vendor;
  kind?: 'customer' | 'vendor';
  onSaveVendor?: (args: { id?: string; input: FormData & { openingBalance: Fils } }) => Promise<unknown>;
}

/** Customer (or vendor) master: contact details, civil/commercial registration, terms and opening balance. */
export function CustomerFormDialog({ open, onClose, customer, vendor, kind = 'customer', onSaveVendor }: Props) {
  const toast = useToast();
  const save = useSaveCustomer();
  const record = kind === 'customer' ? customer : vendor;
  const label = kind === 'customer' ? 'Customer' : 'Vendor';
  const [opening, setOpening] = useState<Fils>(0);
  const fxOn = useMultiCurrency();
  const { data: currencies = [] } = useCurrencies();
  const [currency, setCurrency] = useState('KWD');
  const { register, handleSubmit, reset, formState: { errors, isSubmitting } } = useForm<FormData>({
    resolver: zodResolver(schema),
    mode: 'onTouched',
    defaultValues: EMPTY,
  });

  useEffect(() => {
    if (!open) return;
    reset(record ? { ...EMPTY, ...record } : EMPTY);
    setOpening(record?.openingBalance ?? 0);
    setCurrency(record?.currencyCode ?? 'KWD');
  }, [open, record, reset]);

  async function onSubmit(data: FormData) {
    try {
      const input = { ...data, openingBalance: opening, ...(fxOn ? { currencyCode: currency } : {}) };
      if (kind === 'vendor' && onSaveVendor) await onSaveVendor({ id: record?.id, input });
      else await save.mutateAsync({ id: record?.id, input });
      toast.success(record ? `${label} updated` : `${label} created`, data.name);
      onClose();
    } catch (err) {
      toast.error(`Could not save ${label.toLowerCase()}`, err instanceof Error ? err.message : '');
    }
  }

  return (
    <Dialog open={open} onClose={onClose} title={record ? `Edit ${label.toLowerCase()}` : `New ${label.toLowerCase()}`} size="lg" dismissible={!isSubmitting}
      footer={<><Button variant="outline" onClick={onClose} disabled={isSubmitting}>Cancel</Button><Button form="party-form" type="submit" loading={isSubmitting}>Save</Button></>}>
      <form id="party-form" noValidate onSubmit={handleSubmit(onSubmit)} className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Input label="Code" required error={errors.code?.message} {...register('code')} placeholder={kind === 'customer' ? 'C-0005' : 'V-0004'} />
        <Input label="Name" required error={errors.name?.message} {...register('name')} />
        <Input label="Contact person" error={errors.contactPerson?.message} {...register('contactPerson')} />
        <Input label="Phone" error={errors.phone?.message} {...register('phone')} />
        <Input label="Email" type="email" error={errors.email?.message} {...register('email')} />
        <Input label="Civil ID / CR number" error={errors.registrationNo?.message} {...register('registrationNo')} />
        <Input label="Address" error={errors.address?.message} {...register('address')} className="sm:col-span-2" />
        <Input label="Payment terms (days)" type="number" required error={errors.paymentTermsDays?.message} {...register('paymentTermsDays', { valueAsNumber: true })} />
        <div>
          <label htmlFor="party-opening" className="form-label">Opening balance (KWD)</label>
          <DecimalInput id="party-opening" value={opening} onValueChange={setOpening} />
          <p className="mt-1 text-xs text-surface-400">{kind === 'customer' ? 'What they owed at cut-over.' : 'What you owed them at cut-over.'}</p>
        </div>
        {fxOn && (
          <Select label="Currency" hint="New documents for them start in this currency" value={currency} onChange={(e) => setCurrency(e.target.value)}
            options={[{ label: 'KWD (Kuwaiti Dinar)', value: 'KWD' }, ...currencies.filter((c) => c.status === 'ACTIVE' || c.code === currency).map((c) => ({ label: `${c.code} (${c.name})`, value: c.code }))]} />
        )}
        {record && <Select label="Status" options={[{ label: 'Active', value: 'ACTIVE' }, { label: 'Inactive', value: 'INACTIVE' }]} {...register('status')} />}
      </form>
    </Dialog>
  );
}
