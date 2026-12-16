import { useState } from 'react';
import { WifiOff } from 'lucide-react';
import { probe, useOffline } from '@/lib/connectivity';
import { Button } from '@/components/ui/Button';

/**
 * Covers the app while there is no connection. It sits over the page instead of replacing it, so whatever the
 * user was typing is still there when the connection returns. Reconnects on its own; "Try again" checks now.
 */
export function OfflineScreen() {
  const offline = useOffline();
  const [checking, setChecking] = useState(false);
  if (!offline) return null;

  async function retry() {
    setChecking(true);
    await probe();
    setChecking(false);
  }

  return (
    <div role="alertdialog" aria-modal="true" aria-labelledby="offline-title" aria-describedby="offline-text"
      className="fixed inset-0 z-[100] grid place-items-center bg-surface-50/95 p-6 backdrop-blur-sm animate-fade-in">
      <div className="flex max-w-sm flex-col items-center text-center">
        <div className="grid h-16 w-16 place-items-center rounded-full bg-surface-100 text-surface-500 ring-8 ring-surface-100/50">
          <WifiOff className="h-7 w-7" strokeWidth={1.75} />
        </div>
        <h2 id="offline-title" className="mt-6 text-lg font-semibold text-surface-900">You're offline</h2>
        <p id="offline-text" className="mt-1.5 text-sm text-surface-500">
          Check your internet connection. We'll reconnect automatically, and anything you were typing is kept.
        </p>
        <Button className="mt-6" variant="outline" onClick={retry} loading={checking}>Try again</Button>
        <p className="mt-4 flex items-center gap-2 text-xs text-surface-400">
          <span className="relative flex h-2 w-2">
            <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-surface-400 opacity-60" />
            <span className="relative inline-flex h-2 w-2 rounded-full bg-surface-400" />
          </span>
          Waiting for connection
        </p>
      </div>
    </div>
  );
}
