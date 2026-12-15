import type { SortOrder } from '@/types/common';

export type SortDir = SortOrder;

/**
 * Compares two sort values consistently across every table in the app: numbers compare
 * numerically, everything else compares as a locale-aware, numeric-aware string (so "2" sorts
 * before "10", and ISO date/datetime strings sort chronologically without parsing). Nullish
 * values always sort to the end, regardless of direction, so unset fields don't jump around
 * when the direction is flipped.
 */
export function compareForSort(a: unknown, b: unknown, dir: SortDir): number {
  const av = a ?? null;
  const bv = b ?? null;
  if (av == null && bv == null) return 0;
  if (av == null) return 1;
  if (bv == null) return -1;
  const cmp =
    typeof av === 'number' && typeof bv === 'number'
      ? av - bv
      : String(av).localeCompare(String(bv), undefined, { numeric: true, sensitivity: 'base' });
  return dir === 'asc' ? cmp : -cmp;
}
