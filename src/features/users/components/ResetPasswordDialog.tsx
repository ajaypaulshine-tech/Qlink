import { useEffect, useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { Copy, Eye, EyeOff, KeyRound, Wand2 } from 'lucide-react';
import { Dialog } from '@/components/ui/Dialog';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { useToast } from '@/components/feedback/ToastContext';
import { newPasswordField } from '@/lib/validation';
import type { AppUser } from '@/types/user';
import { useUpdateUser } from '../hooks/useUsers';

const schema = z
  .object({ password: newPasswordField, confirm: z.string() })
  .refine((d) => d.password === d.confirm, { path: ['confirm'], message: 'The passwords do not match' });
type FormData = z.infer<typeof schema>;

/** Letters and digits without look-alikes (0/O, 1/l/I), so a password read out or typed from a note works first time. */
const LETTERS = 'abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ';
const DIGITS = '23456789';

function generatePassword(length = 12): string {
  const pool = LETTERS + DIGITS;
  const random = crypto.getRandomValues(new Uint32Array(length));
  const chars = Array.from(random, (n) => pool[n % pool.length]);
  // At least one letter and one digit, as the password rules require.
  chars[0] = LETTERS[random[0] % LETTERS.length];
  chars[length - 1] = DIGITS[random[length - 1] % DIGITS.length];
  return chars.join('');
}

/**
 * Sets a new password for another user (an Admin for their company's HR and Accountants, the Super Admin for anyone).
 * The new password can be typed or generated, then copied to hand over; the user signs in with it from now on.
 */
export function ResetPasswordDialog({ user, onClose }: { user: AppUser | null; onClose: () => void }) {
  const toast = useToast();
  const update = useUpdateUser();
  const [show, setShow] = useState(false);
  const { register, handleSubmit, reset, setValue, watch, formState: { errors } } = useForm<FormData>({
    resolver: zodResolver(schema),
    mode: 'onTouched',
  });

  useEffect(() => {
    if (user) {
      reset({ password: '', confirm: '' });
      setShow(false);
    }
  }, [user, reset]);

  const password = watch('password');

  function generate() {
    const value = generatePassword();
    setValue('password', value, { shouldValidate: true, shouldDirty: true });
    setValue('confirm', value, { shouldValidate: true });
    setShow(true);
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(password);
      toast.success('Password copied');
    } catch {
      toast.error('Could not copy', 'Select the password and copy it instead.');
    }
  }

  async function onSubmit(data: FormData) {
    if (!user) return;
    try {
      await update.mutateAsync({ id: user.id, payload: { password: data.password } });
      toast.success('Password reset', `${user.fullName} can now sign in with the new password.`);
      onClose();
    } catch (err) {
      toast.error('Could not reset the password', err instanceof Error ? err.message : undefined);
    }
  }

  return (
    <Dialog open={!!user} onClose={onClose} title="Reset password" size="md"
      description={user ? `Set a new password for ${user.fullName} (${user.email}).` : undefined}
      footer={
        <>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button form="reset-password-form" type="submit" loading={update.isPending} leftIcon={<KeyRound className="h-4 w-4" />}>Reset password</Button>
        </>
      }>
      <form id="reset-password-form" noValidate onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        <div>
          <div className="flex items-end gap-2">
            <div className="min-w-0 flex-1">
              <Input label="New password" type={show ? 'text' : 'password'} required autoComplete="new-password"
                error={errors.password?.message} {...register('password')} />
            </div>
            <Button type="button" variant="outline" className="mb-px" onClick={() => setShow((v) => !v)}
              aria-label={show ? 'Hide password' : 'Show password'}>{show ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}</Button>
            <Button type="button" variant="outline" className="mb-px" onClick={() => void copy()} disabled={!password}
              aria-label="Copy password"><Copy className="h-4 w-4" /></Button>
          </div>
          <p className="mt-1.5 text-xs text-surface-500">At least 8 characters, with a letter and a number.</p>
        </div>
        <Input label="Confirm new password" type={show ? 'text' : 'password'} required autoComplete="new-password"
          error={errors.confirm?.message} {...register('confirm')} />
        <Button type="button" variant="ghost" size="sm" leftIcon={<Wand2 className="h-4 w-4" />} onClick={generate}>Generate a strong password</Button>
        <p className="rounded-lg bg-surface-50 px-3 py-2.5 text-xs text-surface-600">
          Share the new password with the user in person or another private channel. They can change it themselves
          from their profile after signing in.
        </p>
      </form>
    </Dialog>
  );
}
