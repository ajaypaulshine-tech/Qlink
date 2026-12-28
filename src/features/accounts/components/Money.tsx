import { useEffect, useState } from 'react';
import { formatKwd, formatMoney, formatQty, parseKwd, parseQty, toKwdString, type Fils, type Qty } from '@/lib/money';
import { Badge } from '@/components/ui/Badge';
import { cn } from '@/lib/utils';

/** A KWD amount: always 3 decimals, tabular digits, negatives in red. */
export function Kwd({ value, code = false, className, muted }: { value: Fils; code?: boolean; className?: string; muted?: boolean }) {
  return (
    <span className={cn('tabular-nums whitespace-nowrap', value < 0 && 'text-danger-600', muted && !value && 'text-surface-400', className)}>
      {formatKwd(value, { code })}
    </span>
  );
}

/** Arabic item name: right-to-left, Arabic font (BRD 4: RTL only for this cell). */
/** An amount in a document's currency: KWD looks like `Kwd`; others print with their code ("1,234.500 USD"). */
export function Amount({ value, currency = 'KWD', code = false, className, muted }: { value: Fils; currency?: string; code?: boolean; className?: string; muted?: boolean }) {
  if (currency === 'KWD') return <Kwd value={value} code={code} className={className} muted={muted} />;
  return (
    <span className={cn('tabular-nums whitespace-nowrap', value < 0 && 'text-danger-600', muted && !value && 'text-surface-400', className)}>
      {code ? formatMoney(value, currency) : formatMoney(value, '').trim()}
    </span>
  );
}

export function ArabicText({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <span dir="rtl" lang="ar" className={cn('font-arabic block text-right', className)}>
      {children}
    </span>
  );
}

interface DecimalInputProps extends Omit<React.InputHTMLAttributes<HTMLInputElement>, 'value' | 'onChange'> {
  value: number;
  onValueChange: (value: number) => void;
  /** money: always shows 3 decimals; qty: drops trailing zeros. */
  kind?: 'money' | 'qty';
  invalid?: boolean;
}

/**
 * Text input for KWD amounts and quantities. Keeps the typed text while focused and reformats on
 * blur, so "12.5" becomes "12.500"; the parent only ever sees integer fils / thousandths.
 */
export function DecimalInput({ value, onValueChange, kind = 'money', invalid, className, ...rest }: DecimalInputProps) {
  const format = (v: number) => (kind === 'money' ? toKwdString(v) : formatQty(v));
  const [text, setText] = useState(format(value));
  const [focused, setFocused] = useState(false);

  useEffect(() => {
    if (!focused) setText(format(value));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value, focused]);

  return (
    <input
      {...rest}
      inputMode="decimal"
      value={text}
      onFocus={(e) => {
        setFocused(true);
        e.target.select();
      }}
      onBlur={() => {
        setFocused(false);
        setText(format(value));
      }}
      onChange={(e) => {
        const next = e.target.value.replace(/[^\d.,-]/g, '');
        setText(next);
        onValueChange(kind === 'money' ? parseKwd(next) : parseQty(next));
      }}
      className={cn('form-input text-right tabular-nums', invalid && 'form-input-error', className)}
      aria-invalid={invalid}
    />
  );
}

export function QtyText({ value, uom }: { value: Qty; uom?: string }) {
  return (
    <span className="tabular-nums whitespace-nowrap">
      {formatQty(value)}
      {uom && <span className="ml-1 text-xs text-surface-400">{uom}</span>}
    </span>
  );
}

const STATUS_VARIANT: Record<string, 'success' | 'danger' | 'warning' | 'info' | 'surface' | 'brand'> = {
  DRAFT: 'surface',
  PROFORMA: 'brand',
  POSTED: 'info',
  CANCELLED: 'danger',
  PAID: 'success',
  PARTIAL: 'warning',
  UNPAID: 'info',
  OVERDUE: 'danger',
  SENT: 'info',
  ACCEPTED: 'success',
  REJECTED: 'danger',
  CONVERTED: 'brand',
  OPEN: 'success',
  CLOSED: 'surface',
  ACTIVE: 'success',
  INACTIVE: 'surface',
};

const STATUS_LABEL: Record<string, string> = { PARTIAL: 'Partially paid' };

export function DocStatus({ status }: { status: string }) {
  const label = STATUS_LABEL[status] ?? status.charAt(0) + status.slice(1).toLowerCase();
  return <Badge variant={STATUS_VARIANT[status] ?? 'surface'} dot>{label}</Badge>;
}
