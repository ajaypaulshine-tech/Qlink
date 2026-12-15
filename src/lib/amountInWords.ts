import type { Fils } from './money';

const ONES = ['', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine', 'Ten', 'Eleven', 'Twelve',
  'Thirteen', 'Fourteen', 'Fifteen', 'Sixteen', 'Seventeen', 'Eighteen', 'Nineteen'];
const TENS = ['', '', 'Twenty', 'Thirty', 'Forty', 'Fifty', 'Sixty', 'Seventy', 'Eighty', 'Ninety'];
const SCALES = ['', 'Thousand', 'Million', 'Billion'];

/** 0-999 in words ("" for 0). */
function hundreds(n: number): string {
  const words: string[] = [];
  if (n >= 100) words.push(ONES[Math.floor(n / 100)]!, 'Hundred');
  const rest = n % 100;
  if (rest >= 20) words.push(TENS[Math.floor(rest / 10)]! + (rest % 10 ? `-${ONES[rest % 10]}` : ''));
  else if (rest) words.push(ONES[rest]!);
  return words.join(' ');
}

/** Whole number in English words: 2800 → "Two Thousand Eight Hundred". */
export function numberInWords(n: number): string {
  if (n === 0) return 'Zero';
  const groups: string[] = [];
  for (let scale = 0; n > 0; scale++, n = Math.floor(n / 1000)) {
    const chunk = n % 1000;
    if (chunk) groups.unshift([hundreds(chunk), SCALES[scale]].filter(Boolean).join(' '));
  }
  return groups.join(' ');
}

/** Fils → "Two Thousand Eight Hundred Kuwaiti Dinars and Five Hundred Fils Only", for printed totals. */
export function kwdInWords(fils: Fils): string {
  const abs = Math.abs(Math.round(fils));
  const dinars = Math.floor(abs / 1000);
  const rest = abs % 1000;
  const parts = [`${numberInWords(dinars)} Kuwaiti Dinar${dinars === 1 ? '' : 's'}`];
  if (rest) parts.push(`${numberInWords(rest)} Fils`);
  return `${fils < 0 ? 'Minus ' : ''}${parts.join(' and ')} Only`;
}
