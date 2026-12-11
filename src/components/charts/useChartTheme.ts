import { useThemeStore } from '@/store/themeStore';
import { accentSwatch } from '@/config/themes';

/**
 * Recharts draws with SVG attributes, which cannot read the app's CSS variables reliably,
 * so the neutral chart colours (grid, axes, tooltips) are chosen here per theme.
 * Series colours (green / red / amber / blue…) are the same in both themes; `accent` follows
 * the accent colour picked in the theme menu.
 */
export function useChartTheme() {
  const dark = useThemeStore((s) => s.theme === 'dark');
  const accent = accentSwatch(useThemeStore((s) => s.accent));
  return dark
    ? {
        accent,
        grid: '#272b34',
        axis: '#737987',
        muted: '#9196a3',
        tooltipBg: '#15171d',
        tooltipBorder: '#272b34',
        cursorLine: '#383d49',
        cursorFill: '#1c1f26',
        dotFill: '#15171d',
      }
    : {
        accent,
        grid: '#eff1f4',
        axis: '#94a3b8',
        muted: '#64748b',
        tooltipBg: '#ffffff',
        tooltipBorder: '#e2e8f0',
        cursorLine: '#e2e8f0',
        cursorFill: '#f6f7f9',
        dotFill: '#ffffff',
      };
}
