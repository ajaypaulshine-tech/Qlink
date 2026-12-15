/** One alignment per table column, used by both its header and its cells. */
export type Align = 'left' | 'center' | 'right';

export const ALIGN_CLASS: Record<Align, string> = { left: 'text-left', center: 'text-center', right: 'text-right' };

/** The alignment a class list asks for (`text-right` / `text-center`), else left. */
export function alignOf(...classNames: (string | undefined)[]): Align {
  const classes = classNames.join(' ').split(/\s+/);
  if (classes.includes('text-right')) return 'right';
  if (classes.includes('text-center')) return 'center';
  return 'left';
}

/** A column's alignment: set explicitly, or taken from its cell or header classes. */
export function columnAlign(col: { align?: Align; className?: string; headerClassName?: string }): Align {
  return col.align ?? alignOf(col.className, col.headerClassName);
}
