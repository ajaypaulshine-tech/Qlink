import { ChevronUp, ChevronDown, ChevronsUpDown } from 'lucide-react';
import { cn } from '@/lib/utils';
import type { SortDir } from '@/lib/sort';
import { ALIGN_CLASS, alignOf, type Align } from '@/components/tables/align';

interface SortableThProps {
  label: string;
  sortKey: string;
  activeKey: string | null;
  dir: SortDir | null;
  onSort: (key: string) => void;
  className?: string;
  width?: string;
  /** Defaults to what `className` says (`text-right` / `text-center`), so header and cells line up. */
  align?: Align;
}

/** A `<th>` with the same click-to-sort look everywhere: chevron-up/down when active, an idle double-chevron otherwise. */
export function SortableTh({ label, sortKey, activeKey, dir, onSort, className, width, align }: SortableThProps) {
  const active = activeKey === sortKey;
  const side = align ?? alignOf(className);
  return (
    <th
      className={cn('table-th select-none hover:bg-surface-100', ALIGN_CLASS[side], className)}
      style={width ? { width } : undefined}
      aria-sort={active ? (dir === 'asc' ? 'ascending' : 'descending') : 'none'}
    >
      {/* A real button, so the column can be sorted from the keyboard too. */}
      <button
        type="button"
        onClick={() => onSort(sortKey)}
        className={cn(
          'flex w-full items-center gap-1 uppercase tracking-wider font-semibold rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500',
          side === 'right' ? 'justify-end text-right' : side === 'center' ? 'justify-center text-center' : 'text-left'
        )}
      >
        {label}
        <span className="text-surface-400">
          {active ? (
            dir === 'asc' ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />
          ) : (
            <ChevronsUpDown className="h-3 w-3" />
          )}
        </span>
      </button>
    </th>
  );
}
