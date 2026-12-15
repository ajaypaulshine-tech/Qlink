import { useEffect, useState } from 'react';
import { cn } from '@/lib/utils';

/**
 * The app's loader: the Strata mark drawing itself. The ledger lines grow out of the margin from the
 * bottom up, then the sky-blue "now" dot pops in, and it repeats. `size` is the mark's width in px.
 */
export function AppLoader({ size = 48, className }: { size?: number; className?: string }) {
  return (
    <svg viewBox="0 0 48 48" width={size} height={size} className={cn('strata-loader', className)} aria-hidden="true">
      <rect className="sl-stem" x="7" y="8" width="5" height="32" rx="2.5" />
      <rect className="sl-line sl-1" x="16" y="31" width="11" height="5" rx="2.5" />
      <rect className="sl-line sl-2" x="16" y="22" width="16" height="5" rx="2.5" />
      <rect className="sl-line sl-3" x="16" y="13" width="21" height="5" rx="2.5" />
      <circle className="sl-dot" cx="42" cy="15.5" r="3.6" />
    </svg>
  );
}

/** Waits shorter than this show nothing, so quick loads don't flash the loader. */
const SHOW_DELAY_MS = 150;

/** A page that is still loading: the loader centred in the content area. */
export function PageLoader({ label = 'Loading...', className }: { label?: string; className?: string }) {
  const [visible, setVisible] = useState(false);
  useEffect(() => {
    const timer = window.setTimeout(() => setVisible(true), SHOW_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, []);

  return (
    <div className={cn('grid min-h-[60vh] place-items-center p-6', className)} role="status" aria-live="polite" aria-label={label}>
      {visible && (
        <div className="flex flex-col items-center gap-4 animate-fade-in">
          <AppLoader />
          <p className="text-sm font-medium text-surface-500">{label}</p>
        </div>
      )}
    </div>
  );
}
