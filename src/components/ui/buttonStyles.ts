import { cn } from '@/lib/utils';

export type ButtonVariant = 'primary' | 'secondary' | 'outline' | 'ghost' | 'danger' | 'success';
export type ButtonSize = 'xs' | 'sm' | 'md' | 'lg';

const variantClasses: Record<ButtonVariant, string> = {
  primary: 'bg-brand-600 hover:bg-brand-700 text-white border-transparent shadow-sm shadow-brand-600/25 hover:shadow-md hover:shadow-brand-600/30',
  secondary: 'bg-surface-100 hover:bg-surface-200 text-surface-700 border-transparent',
  outline: 'bg-card hover:bg-surface-100 text-surface-700 border-surface-300 hover:border-surface-400',
  ghost: 'bg-transparent hover:bg-surface-100 text-surface-600 border-transparent',
  danger: 'bg-danger-600 hover:bg-danger-700 text-white border-transparent shadow-sm shadow-danger-600/25',
  success: 'bg-success-600 hover:bg-success-700 text-white border-transparent shadow-sm shadow-success-600/25',
};

const sizeClasses: Record<ButtonSize, string> = {
  xs: 'h-7 px-2.5 text-xs gap-1.5 rounded-md',
  sm: 'h-8 px-3 text-sm gap-2 rounded-lg',
  md: 'h-9 px-4 text-sm gap-2 rounded-lg',
  lg: 'h-11 px-5 text-base gap-2.5 rounded-xl',
};

/** The button look, for a link that should look like one (e.g. a Print link opening a new tab). */
export function buttonClass(variant: ButtonVariant = 'primary', size: ButtonSize = 'md', className?: string) {
  return cn(
    'inline-flex items-center justify-center font-medium whitespace-nowrap border transition-all duration-200 ease-out',
    'focus:outline-none focus-visible:ring-4 focus-visible:ring-brand-500/25',
    'disabled:opacity-50 disabled:cursor-not-allowed',
    variantClasses[variant],
    sizeClasses[size],
    className
  );
}
