import { ChevronDown, ChevronLeft, ChevronRight } from 'lucide-react';
import { cn } from '@/lib/utils';

interface PaginationProps {
  page: number;
  totalPages: number;
  total: number;
  pageSize: number;
  onPageChange: (page: number) => void;
  /** When given, a rows-per-page choice is shown. */
  onPageSizeChange?: (size: number) => void;
  pageSizes?: readonly number[];
  className?: string;
}

export function Pagination({
  page,
  totalPages,
  total,
  pageSize,
  onPageChange,
  onPageSizeChange,
  pageSizes = [25, 50, 100],
  className,
}: PaginationProps) {
  const start = Math.min((page - 1) * pageSize + 1, total);
  const end = Math.min(page * pageSize, total);

  const pages = getPageNumbers(page, Math.max(totalPages, 1));

  // Every list with rows shows the same footer, even when everything fits on one page, so tables look alike.
  if (total <= 0) return null;

  return (
    <div
      className={cn(
        'flex flex-col sm:flex-row items-center justify-between gap-3 px-4 py-3 border-t border-surface-100 print:hidden',
        className
      )}
    >
      <div className="flex items-center gap-4">
        <p className="text-sm text-surface-500">
          Showing{' '}
          <span className="font-medium text-surface-700">{start}–{end}</span> of{' '}
          <span className="font-medium text-surface-700">{total}</span> results
        </p>
        {onPageSizeChange && (
          <label className="flex items-center gap-2 text-sm text-surface-500">
            Rows
            {/* Same look as the app's Select (border, chevron, focus ring), sized to sit beside the pager. */}
            <span className="relative">
              <select
                value={pageSize}
                onChange={(e) => onPageSizeChange(Number(e.target.value))}
                className="form-input h-8 w-auto appearance-none py-0 pl-2.5 pr-7"
                aria-label="Rows per page"
              >
                {pageSizes.map((s) => <option key={s} value={s}>{s}</option>)}
              </select>
              <ChevronDown className="pointer-events-none absolute right-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-surface-400" />
            </span>
          </label>
        )}
      </div>
      <nav className="flex items-center gap-1" aria-label="Pagination">
        <button
          onClick={() => onPageChange(page - 1)}
          disabled={page === 1}
          className="flex items-center justify-center h-8 w-8 rounded-lg border border-surface-200 text-surface-500 hover:bg-surface-50 hover:text-surface-700 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
          aria-label="Previous page"
        >
          <ChevronLeft className="h-4 w-4" />
        </button>
        {pages.map((p, i) =>
          p === '...' ? (
            <span key={`ellipsis-${i}`} className="h-8 w-8 flex items-center justify-center text-sm text-surface-400">
              …
            </span>
          ) : (
            <button
              key={p}
              onClick={() => onPageChange(Number(p))}
              className={cn(
                'h-8 w-8 flex items-center justify-center rounded-lg text-sm font-medium transition-colors',
                Number(p) === page
                  ? 'bg-brand-600 text-white'
                  : 'border border-surface-200 text-surface-600 hover:bg-surface-50'
              )}
              aria-current={Number(p) === page ? 'page' : undefined}
            >
              {p}
            </button>
          )
        )}
        <button
          onClick={() => onPageChange(page + 1)}
          disabled={page >= totalPages}
          className="flex items-center justify-center h-8 w-8 rounded-lg border border-surface-200 text-surface-500 hover:bg-surface-50 hover:text-surface-700 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
          aria-label="Next page"
        >
          <ChevronRight className="h-4 w-4" />
        </button>
      </nav>
    </div>
  );
}

function getPageNumbers(current: number, total: number): (number | '...')[] {
  if (total <= 7) return Array.from({ length: total }, (_, i) => i + 1);

  if (current <= 4) return [1, 2, 3, 4, 5, '...', total];
  if (current >= total - 3) return [1, '...', total - 4, total - 3, total - 2, total - 1, total];
  return [1, '...', current - 1, current, current + 1, '...', total];
}
