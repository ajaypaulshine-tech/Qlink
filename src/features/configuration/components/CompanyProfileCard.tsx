import { useEffect } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { Card, CardHeader, CardBody } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { FieldsSkeleton } from '@/components/ui/Skeleton';
import { useToast } from '@/components/feedback/ToastContext';
import { useAuthStore } from '@/store/authStore';
import { useCompany, useUpdateCompanyProfile } from '@/features/companies/hooks/useCompanies';
import { emailField, optionalText, phoneField } from '@/lib/validation';

const schema = z.object({
  email: z.union([z.literal(''), emailField]),
  phone: z.union([z.literal(''), phoneField]),
  registrationNumber: optionalText('CR number', 50),
  address: optionalText('Address', 500),
  city: optionalText('City', 100),
  state: optionalText('State / area', 100),
  country: optionalText('Country', 100),
});
type FormData = z.infer<typeof schema>;

/**
 * The company's own contact details: the address, phone, email and CR number printed on quotations, invoices and
 * every other accounts document. The name and code stay with the platform administrator.
 */
export function CompanyProfileCard() {
  const toast = useToast();
  const { user } = useAuthStore();
  const { data: company, isLoading } = useCompany(user?.companyId ?? '');
  const update = useUpdateCompanyProfile();

  const { register, handleSubmit, reset, formState: { errors, isDirty } } = useForm<FormData>({
    resolver: zodResolver(schema),
    mode: 'onTouched',
  });

  useEffect(() => {
    if (company) {
      reset({
        email: company.email ?? '', phone: company.phone ?? '', registrationNumber: company.registrationNumber ?? '',
        address: company.address ?? '', city: company.city ?? '', state: company.state ?? '', country: company.country ?? '',
      });
    }
  }, [company, reset]);

  async function onSubmit(data: FormData) {
    if (!company) return;
    try {
      await update.mutateAsync({ id: company.id, payload: data });
      reset(data);
      toast.success('Company details saved', 'New documents will print with these details.');
    } catch (err) {
      toast.error('Could not save company details', err instanceof Error ? err.message : undefined);
    }
  }

  return (
    <Card className="lg:col-span-2">
      <CardHeader title="Company Details" subtitle="Printed on quotations, invoices, bills and vouchers" />
      <CardBody>
        {isLoading || !company ? (
          <FieldsSkeleton rows={4} />
        ) : (
          <form noValidate onSubmit={handleSubmit(onSubmit)} className="space-y-4">
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <Input label="Company Name" value={company.name} readOnly hint="Managed by your platform administrator" />
              <Input label="CR Number" maxLength={50} placeholder="Commercial registration number" error={errors.registrationNumber?.message} {...register('registrationNumber')} />
              <Input label="Email" type="email" maxLength={120} error={errors.email?.message} {...register('email')} />
              <Input label="Phone" type="tel" maxLength={25} error={errors.phone?.message} {...register('phone')} />
              <div className="md:col-span-2">
                <Input label="Address" maxLength={500} placeholder="Building, block, street" error={errors.address?.message} {...register('address')} />
              </div>
              <Input label="City" maxLength={100} error={errors.city?.message} {...register('city')} />
              <Input label="State / Area" maxLength={100} error={errors.state?.message} {...register('state')} />
              <Input label="Country" maxLength={100} error={errors.country?.message} {...register('country')} />
            </div>
            <div className="flex items-center gap-3 pt-1">
              <Button type="submit" loading={update.isPending} disabled={!isDirty}>Save Changes</Button>
              {isDirty && <Button type="button" variant="ghost" onClick={() => reset()}>Discard</Button>}
            </div>
          </form>
        )}
      </CardBody>
    </Card>
  );
}
