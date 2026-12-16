import { useSyncExternalStore } from 'react';
import { onlineManager } from '@tanstack/react-query';
import { env } from '@/config/environment';

/** While offline, how often to check whether the connection is back. */
const PROBE_EVERY_MS = 5000;
const PROBE_TIMEOUT_MS = 4000;

let offline = typeof navigator !== 'undefined' && !navigator.onLine;
let timer: number | undefined;
const listeners = new Set<() => void>();

function set(next: boolean) {
  if (next === offline) return;
  offline = next;
  // React Query pauses queries while offline and refetches them when this flips back.
  onlineManager.setOnline(!next);
  if (next) timer ??= window.setInterval(() => void probe(), PROBE_EVERY_MS);
  else if (timer !== undefined) {
    window.clearInterval(timer);
    timer = undefined;
  }
  listeners.forEach((l) => l());
}

/** Any HTTP answer from the API (even 404) means we are connected; only a failed fetch means we are not. */
export async function probe(): Promise<boolean> {
  try {
    await fetch(`${env.apiBaseUrl}/health`, { method: 'GET', cache: 'no-store', signal: AbortSignal.timeout(PROBE_TIMEOUT_MS) });
    set(false);
    return true;
  } catch {
    set(true);
    return false;
  }
}

/** Called by the API client when a request got no response at all: check before showing the offline screen. */
export function reportNetworkFailure() {
  if (!navigator.onLine) set(true);
  else void probe();
}

if (typeof window !== 'undefined') {
  window.addEventListener('offline', () => set(true));
  window.addEventListener('online', () => void probe());
  if (offline) {
    onlineManager.setOnline(false);
    timer = window.setInterval(() => void probe(), PROBE_EVERY_MS);
  }
}

export function useOffline(): boolean {
  return useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    () => offline,
  );
}
