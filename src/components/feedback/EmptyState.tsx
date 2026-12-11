import { cn } from '@/lib/utils';
import { Inbox } from 'lucide-react';
import { Button } from '@/components/ui/Button';

interface EmptyStateProps {
  icon?: React.ReactNode;
  title: string;
  description?: string;
  action?: {
    label: string;
    onClick: () => void;
    icon?: React.ReactNode;
  };
  className?: string;
}

export function EmptyState({ icon, title, description, action, className }: EmptyStateProps) {
  return (
    <div className={cn('flex flex-col items-center justify-center py-16 px-6 text-center animate-fade-up', className)}>
      {/* The icon sits on soft accent rings, so an empty list still looks intentional. */}
      <div className="relative mb-5 grid place-items-center">
        <span className="absolute h-24 w-24 rounded-full bg-brand-500/5" aria-hidden="true" />
        <span className="absolute h-16 w-16 rounded-full bg-brand-500/10" aria-hidden="true" />
        <div className="relative grid h-12 w-12 place-items-center rounded-2xl bg-card text-brand-600 shadow-soft ring-1 ring-surface-200 [&>svg]:h-5 [&>svg]:w-5">
          {icon ?? <Inbox />}
        </div>
      </div>
      <h3 className="text-base font-semibold text-surface-900 mb-1">{title}</h3>
      {description && (
        <p className="text-sm text-surface-500 max-w-sm">{description}</p>
      )}
      {action && (
        <div className="mt-5">
          <Button onClick={action.onClick} leftIcon={action.icon}>
            {action.label}
          </Button>
        </div>
      )}
    </div>
  );
}
