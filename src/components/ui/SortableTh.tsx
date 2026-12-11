import { ChevronUp, ChevronDown, ChevronsUpDown } from 'lucide-react';
import { cn } from '@/lib/utils';
import type { SortDir } from '@/lib/sort';

interface SortableThProps {
  label: string;
  sortKey: string;
  activeKey: string | null;
  dir: SortDir | null;
  onSort: (key: string) => void;
  className?: string;
  width?: string;
}

/** A `<th>` with the same click-to-sort look everywhere: chevron-up/down when active, an idle double-chevron otherwise. */
export function SortableTh({ label, sortKey, activeKey, dir, onSort, className, width }: SortableThProps) {
  const active = activeKey === sortKey;
  return (
    <th
      className={cn('table-th select-none hover:bg-surface-100', className)}
      style={width ? { width } : undefined}
      aria-sort={active ? (dir === 'asc' ? 'ascending' : 'descending') : 'none'}
    >
      {/* A real button, so the column can be sorted from the keyboard too. */}
      <button
        type="button"
        onClick={() => onSort(sortKey)}
        className="flex w-full items-center gap-1 text-left uppercase tracking-wider font-semibold rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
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
