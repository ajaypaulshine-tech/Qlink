/**
 * Accent colours offered in the theme menu. The full colour scales live in globals.css under
 * `:root[data-accent=...]`; `swatch` is the 500 shade, used for the menu dots and for charts.
 */
export const ACCENTS = [
  { id: 'indigo', label: 'Indigo', swatch: '#6366f1' },
  { id: 'blue', label: 'Ocean', swatch: '#3b82f6' },
  { id: 'violet', label: 'Violet', swatch: '#8b5cf6' },
  { id: 'emerald', label: 'Emerald', swatch: '#10b981' },
  { id: 'teal', label: 'Teal', swatch: '#14b8a6' },
  { id: 'rose', label: 'Rose', swatch: '#f43f5e' },
] as const;

export type Accent = (typeof ACCENTS)[number]['id'];

export const DEFAULT_ACCENT: Accent = 'indigo';

export function accentSwatch(accent: Accent): string {
  return ACCENTS.find((a) => a.id === accent)?.swatch ?? ACCENTS[0].swatch;
}
