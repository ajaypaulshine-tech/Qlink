/**
 * Kuwaiti Dinar arithmetic. Money is held as integer fils (1 KWD = 1000 fils) and quantities as
 * integer thousandths, so sums never pick up floating-point error. The API sends both as decimal
 * strings with 3 places ("1234.500"); convert at the service boundary with `parseKwd` / `toKwdString`.
 */

export type Fils = number;
/** Quantity in thousandths of a unit (1.5 m of cable = 1500). */
export type Qty = number;

const SCALE = 1000;

/** "1,234.5" / "1234.500" / 12.5 → fils. Invalid input → 0. Extra decimals round half-up. */
export function parseKwd(value: string | number | null | undefined): Fils {
  if (value === null || value === undefined || value === '') return 0;
  const text = String(value).replace(/,/g, '').trim();
  if (!/^-?\d*(\.\d*)?$/.test(text) || text === '-' || text === '.') return 0;
  const negative = text.startsWith('-');
  const [whole = '0', frac = ''] = text.replace('-', '').split('.');
  const padded = (frac + '0000').slice(0, 4);
  let fils = Number(whole || '0') * SCALE + Number(padded.slice(0, 3));
  if (Number(padded[3]) >= 5) fils += 1;
  return negative ? -fils : fils;
}

/** Fils → "1234.500" (API / input value format, no grouping). */
export function toKwdString(fils: Fils): string {
  const negative = fils < 0;
  const abs = Math.abs(Math.round(fils));
  const s = `${Math.floor(abs / SCALE)}.${String(abs % SCALE).padStart(3, '0')}`;
  return negative ? `-${s}` : s;
}

/** Fils → "1,234.500 KWD" for display. */
export function formatKwd(fils: Fils, opts: { code?: boolean } = {}): string {
  const negative = fils < 0;
  const [whole, frac] = toKwdString(Math.abs(fils)).split('.');
  const grouped = whole!.replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  return `${negative ? '-' : ''}${grouped}.${frac}${opts.code === false ? '' : ' KWD'}`;
}

export const parseQty = parseKwd;
export const toQtyString = toKwdString;

/** 1500 → "1.5", 2000 → "2", 1250 → "1.25" (quantities drop trailing zeros). */
export function formatQty(qty: Qty): string {
  return toKwdString(qty).replace(/\.?0+$/, '');
}

/** Line amount = quantity × rate, rounded half-up to the fils. */
export function lineAmount(qty: Qty, rate: Fils): Fils {
  const raw = (qty * rate) / SCALE;
  return Math.sign(raw) * Math.round(Math.abs(raw));
}

/** Value of a quantity at a unit cost (same rounding as a line amount). */
export const valueOf = lineAmount;

export function sumFils(values: Fils[]): Fils {
  return values.reduce((a, b) => a + b, 0);
}

/** Margin as a percentage of the selling amount, one decimal ("12.5%"); "-" when nothing was sold. */
export function marginPercent(margin: Fils, amount: Fils): string {
  if (!amount) return '-';
  return `${((margin / amount) * 100).toFixed(1)}%`;
}

/**
 * An amount in any currency, held like fils (thousandths), for display: "1,234.50 USD". `decimals` is the
 * currency's (USD 2, KWD 3); KWD keeps formatKwd's look.
 */
export function formatMoney(value: Fils, code = 'KWD', decimals = 3): string {
  if (code === 'KWD') return formatKwd(value);
  const shown = (Math.round(value) / SCALE).toLocaleString('en-US', { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
  return `${shown} ${code}`;
}
