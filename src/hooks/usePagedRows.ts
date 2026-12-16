import { useEffect, useState } from 'react';

/** Rows per page offered by the pager; the first is the default. */
export const PAGE_SIZES = [25, 50, 100] as const;

/**
 * Client-side paging for a list that is already fetched in full. Goes back to page 1 when the number of rows
 * changes (a new filter or search), and never points past the last page.
 */
export function usePagedRows<T>(rows: T[], initialSize: number = PAGE_SIZES[0]) {
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(initialSize);
  const total = rows.length;
  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  useEffect(() => setPage(1), [total, pageSize]);
  const current = Math.min(page, totalPages);
  const start = (current - 1) * pageSize;

  return {
    pageRows: rows.slice(start, start + pageSize),
    /** Index of the first row on this page within the full list. */
    start,
    /**
     * For a table that must still print in full (reports): render every row and give each this class, so rows
     * off the current page are hidden on screen only.
     */
    rowClass: (index: number) => (index >= start && index < start + pageSize ? '' : 'hidden print:table-row'),
    pagination: { page: current, totalPages, total, pageSize, onPageChange: setPage, onPageSizeChange: setPageSize },
  };
}
