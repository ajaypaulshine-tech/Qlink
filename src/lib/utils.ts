import { type ClassValue, clsx } from 'clsx';
import { twMerge } from 'tailwind-merge';

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

export function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

/** Next sequential id ("prefix-NNN") after the highest existing one, so ids never repeat after deletes or seed gaps. */
export function nextId(prefix: string, items: { id: string }[]): string {
  const max = items.reduce((m, { id }) => {
    const n = id.startsWith(`${prefix}-`) ? Number(id.slice(prefix.length + 1)) : NaN;
    return Number.isFinite(n) && n > m ? n : m;
  }, 0);
  return `${prefix}-${String(max + 1).padStart(3, '0')}`;
}
