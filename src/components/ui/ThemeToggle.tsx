import { Moon, Sun } from 'lucide-react';
import { useThemeStore } from '@/store/themeStore';
import { cn } from '@/lib/utils';

interface ThemeToggleProps {
  className?: string;
}

/**
 * Light / dark switch: a pill with a sliding knob. The new theme spreads out from the click
 * (see store/themeStore.ts).
 */
export function ThemeToggle({ className }: ThemeToggleProps) {
  const { theme, toggleTheme } = useThemeStore();
  const isDark = theme === 'dark';

  return (
    <button
      type="button"
      onClick={(e) => toggleTheme({ x: e.clientX, y: e.clientY })}
      role="switch"
      aria-checked={isDark}
      aria-label="Dark mode"
      title={isDark ? 'Switch to light mode' : 'Switch to dark mode'}
      data-no-ripple
      className={cn(
        'relative inline-flex h-8 w-[60px] flex-shrink-0 items-center rounded-full border border-surface-200 bg-surface-100 p-0.5',
        'hover:border-surface-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500',
        className
      )}
    >
      <span
        aria-hidden="true"
        className={cn(
          'absolute top-0.5 h-[26px] w-[26px] rounded-full bg-card shadow-soft ring-1 ring-surface-200 transition-transform duration-500 ease-[cubic-bezier(0.16,1,0.3,1)]',
          isDark ? 'translate-x-[28px]' : 'translate-x-0'
        )}
      />
      <span className="relative z-10 grid h-[26px] w-[26px] place-items-center">
        <Sun className={cn('h-3.5 w-3.5 transition-all duration-500', isDark ? 'text-surface-400' : 'text-warning-500 rotate-180')} />
      </span>
      <span className="relative z-10 ml-0.5 grid h-[26px] w-[26px] place-items-center">
        <Moon className={cn('h-3.5 w-3.5 transition-all duration-500', isDark ? 'text-brand-400 -rotate-12' : 'text-surface-400')} />
      </span>
    </button>
  );
}
