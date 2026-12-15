import { cn } from '@/lib/utils';
import { AppLoader } from '@/components/feedback/PageLoader';

interface SkeletonProps {
  className?: string;
  style?: React.CSSProperties;
}

export function Skeleton({ className, style }: SkeletonProps) {
  return <div className={cn('skeleton rounded-md', className)} style={style} aria-hidden="true" />;
}

/** Widths cycled across cells, so placeholder rows look like real text instead of equal bars. */
const CELL_WIDTHS = ['w-3/4', 'w-1/2', 'w-2/3', 'w-2/5', 'w-5/6', 'w-1/3'];

/** A table that is still loading: the loader, roughly as tall as the rows it stands in for. */
export function TableSkeleton({ rows = 5 }: { rows?: number; columns?: number }) {
  return (
    <div className="grid place-items-center" style={{ minHeight: Math.min(Math.max(rows * 44, 160), 360) }} role="status" aria-label="Loading">
      <AppLoader size={40} />
    </div>
  );
}

/** Rows for a plain <tbody> that is still loading: one cell per column, uneven widths. */
export function TableRowsSkeleton({ rows = 4, columns }: { rows?: number; columns: number }) {
  return (
    <>
      {Array.from({ length: rows }).map((_, i) => (
        <tr key={i} className="border-b border-surface-100 last:border-0" aria-hidden="true">
          {Array.from({ length: columns }).map((_, j) => (
            <td key={j} className="px-4 py-3.5">
              <Skeleton className={cn('h-3', CELL_WIDTHS[(i + j) % CELL_WIDTHS.length])} />
            </td>
          ))}
        </tr>
      ))}
    </>
  );
}

/** Same layout as StatCard: label, big number, sub-line, icon tile. */
export function CardSkeleton() {
  return (
    <div className="card p-5" role="status" aria-label="Loading">
      <div className="flex items-start justify-between">
        <div className="flex-1 space-y-2.5">
          <Skeleton className="h-3 w-1/2" />
          <Skeleton className="h-7 w-1/3" />
          <Skeleton className="h-2.5 w-2/3" />
        </div>
        <Skeleton className="h-10 w-10 rounded-xl" />
      </div>
    </div>
  );
}

const FIELD_WIDTHS = ['w-32', 'w-24', 'w-40', 'w-20', 'w-36'];

/** Label/value pairs, as on detail cards and settings forms. */
export function FieldsSkeleton({ rows = 5, className }: { rows?: number; className?: string }) {
  return (
    <div className={cn('space-y-4', className)} role="status" aria-label="Loading">
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="flex items-center justify-between gap-6">
          <Skeleton className="h-3 w-28" />
          <Skeleton className={cn('h-3', FIELD_WIDTHS[i % FIELD_WIDTHS.length])} />
        </div>
      ))}
    </div>
  );
}

/** A chart area: a y-axis and bars of varied height on a baseline. */
export function ChartSkeleton({ className }: { className?: string }) {
  const bars = [45, 70, 55, 85, 60, 75, 40, 65, 90, 50, 72, 58];
  return (
    <div className={cn('flex h-56 items-end gap-2 sm:gap-3 border-b border-surface-100 pb-px', className)} role="status" aria-label="Loading">
      {bars.map((h, i) => (
        <Skeleton key={i} className={cn('flex-1 rounded-b-none rounded-t-md', i > 7 && 'hidden sm:block')} style={{ height: `${h}%` }} />
      ))}
    </div>
  );
}
