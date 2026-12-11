import { useEffect, useId, useRef, useState } from 'react';
import { X } from 'lucide-react';
import { cn } from '@/lib/utils';
import { Button } from './Button';

interface DialogProps {
  open: boolean;
  onClose: () => void;
  title?: string;
  description?: string;
  size?: 'sm' | 'md' | 'lg' | 'xl' | '2xl';
  children: React.ReactNode;
  footer?: React.ReactNode;
  className?: string;
  /** False while an action is running: Escape, the backdrop and the close button are ignored. */
  dismissible?: boolean;
}

const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

// Open dialogs, innermost last: only the top one reacts to Escape and Tab, and the page
// unlocks scrolling only when the last one closes.
const openStack: string[] = [];

const sizeClasses = {
  sm: 'max-w-sm',
  md: 'max-w-md',
  lg: 'max-w-lg',
  xl: 'max-w-xl',
  '2xl': 'max-w-2xl',
};

export function Dialog({
  open,
  onClose,
  title,
  description,
  size = 'md',
  children,
  footer,
  className,
  dismissible = true,
}: DialogProps) {
  const dialogRef = useRef<HTMLDivElement>(null);
  const id = useId();
  const titleId = `${id}-title`;
  const descriptionId = `${id}-description`;
  // Read through refs so a new onClose / dismissible each render does not re-run the open effect.
  const closeRef = useRef(onClose);
  const dismissibleRef = useRef(dismissible);
  closeRef.current = onClose;
  dismissibleRef.current = dismissible;

  const requestClose = () => {
    if (dismissibleRef.current) closeRef.current();
  };

  useEffect(() => {
    if (!open) return;
    const previouslyFocused = document.activeElement as HTMLElement | null;
    openStack.push(id);
    document.body.style.overflow = 'hidden';

    // Focus the first field (or the dialog itself) so keyboard users start inside it.
    const panel = dialogRef.current;
    const first = panel?.querySelector<HTMLElement>(`form ${FOCUSABLE}`) ?? panel;
    first?.focus();

    const handleKey = (e: KeyboardEvent) => {
      if (openStack[openStack.length - 1] !== id || !panel) return;
      if (e.key === 'Escape') {
        e.stopPropagation();
        if (dismissibleRef.current) closeRef.current();
        return;
      }
      if (e.key !== 'Tab') return;
      // Keep Tab cycling inside the dialog.
      const items = [...panel.querySelectorAll<HTMLElement>(FOCUSABLE)].filter((el) => el.offsetParent !== null);
      if (items.length === 0) {
        e.preventDefault();
        return;
      }
      const firstItem = items[0];
      const lastItem = items[items.length - 1];
      if (e.shiftKey && (document.activeElement === firstItem || document.activeElement === panel)) {
        e.preventDefault();
        lastItem.focus();
      } else if (!e.shiftKey && document.activeElement === lastItem) {
        e.preventDefault();
        firstItem.focus();
      }
    };
    document.addEventListener('keydown', handleKey);

    return () => {
      document.removeEventListener('keydown', handleKey);
      openStack.splice(openStack.indexOf(id), 1);
      if (openStack.length === 0) document.body.style.overflow = '';
      previouslyFocused?.focus?.();
    };
  }, [open, id]);

  // Stay on screen briefly after closing so the dialog can animate out. While closing, the last
  // open content is shown, because parents often clear the data a dialog was showing on close.
  const [present, setPresent] = useState(open);
  if (open && !present) setPresent(true);
  useEffect(() => {
    if (open || !present) return;
    const timer = window.setTimeout(() => setPresent(false), 170);
    return () => window.clearTimeout(timer);
  }, [open, present]);
  const shown = useRef({ title, description, children, footer });
  if (open) shown.current = { title, description, children, footer };

  if (!present) return null;
  const closing = !open;
  ({ title, description, children, footer } = shown.current);

  return (
    <div
      // `!m-0`: dialogs render inside `.page-container`, whose `space-y-6` would otherwise
      // add a 24px top margin to this fixed overlay and leave a gap at the top of the screen.
      className={cn('fixed inset-0 z-50 flex items-center justify-center p-4 !m-0', closing && 'pointer-events-none')}
      role="dialog"
      aria-modal="true"
      aria-labelledby={title ? titleId : undefined}
      aria-describedby={description ? descriptionId : undefined}
    >
      <div
        className={cn('absolute inset-0 bg-slate-950/50 backdrop-blur-sm', closing ? 'animate-fade-out' : 'animate-fade-in')}
        onClick={requestClose}
        aria-hidden="true"
      />
      <div
        ref={dialogRef}
        tabIndex={-1}
        className={cn(
          'outline-none',
          'relative w-full bg-card rounded-2xl shadow-soft-xl border border-surface-200/60',
          closing ? 'animate-scale-out' : 'animate-scale-in',
          'flex flex-col max-h-[90vh]',
          sizeClasses[size],
          className
        )}
      >
        {/* Header */}
        {(title || description) && (
          <div className="flex items-start justify-between gap-4 px-6 py-5 border-b border-surface-100 flex-shrink-0">
            <div>
              {title && (
                <h2 id={titleId} className="text-lg font-semibold text-surface-900">
                  {title}
                </h2>
              )}
              {description && (
                <p id={descriptionId} className="mt-1 text-sm text-surface-500">{description}</p>
              )}
            </div>
            <button
              onClick={requestClose}
              disabled={!dismissible}
              className="flex-shrink-0 p-1.5 rounded-lg text-surface-400 hover:text-surface-600 hover:bg-surface-100 transition-colors"
              aria-label="Close dialog"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        )}

        {/* Body */}
        {children && (
          <div className="flex-1 overflow-y-auto scrollbar-thin px-6 py-5">
            {children}
          </div>
        )}

        {/* Footer */}
        {footer && (
          <div className="flex items-center justify-end gap-3 px-6 py-4 border-t border-surface-100 flex-shrink-0">
            {footer}
          </div>
        )}
      </div>
    </div>
  );
}

interface ConfirmDialogProps {
  open: boolean;
  onClose: () => void;
  onConfirm: () => void;
  title: string;
  description: string;
  confirmLabel?: string;
  cancelLabel?: string;
  variant?: 'danger' | 'primary';
  loading?: boolean;
}

export function ConfirmDialog({
  open,
  onClose,
  onConfirm,
  title,
  description,
  confirmLabel = 'Confirm',
  cancelLabel = 'Cancel',
  variant = 'danger',
  loading = false,
}: ConfirmDialogProps) {
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={title}
      description={description}
      size="sm"
      dismissible={!loading}
      footer={
        <>
          <Button variant="outline" onClick={onClose} disabled={loading}>
            {cancelLabel}
          </Button>
          <Button variant={variant} onClick={onConfirm} loading={loading}>
            {confirmLabel}
          </Button>
        </>
      }
    >
      {null}
    </Dialog>
  );
}
