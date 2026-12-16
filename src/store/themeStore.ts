import { create } from 'zustand';
import { flushSync } from 'react-dom';
import { ACCENTS, DEFAULT_ACCENT, type Accent } from '@/config/themes';

export type Theme = 'light' | 'dark';

const STORAGE_KEY = 'attendanceiq-theme';
const ACCENT_KEY = 'attendanceiq-accent';

function systemTheme(): Theme {
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}

function read(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null; // storage can be blocked (private mode); fall back to the defaults
  }
}

function write(key: string, value: string) {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* not persisted, still applied for this session */
  }
}

function savedTheme(): Theme | null {
  const v = read(STORAGE_KEY);
  return v === 'dark' || v === 'light' ? v : null;
}

function savedAccent(): Accent {
  const v = read(ACCENT_KEY);
  return ACCENTS.some((a) => a.id === v) ? (v as Accent) : DEFAULT_ACCENT;
}

/** The `dark` class and `data-accent` on <html> drive Tailwind's `dark:` variants and the colour variables. */
function applyToDocument(theme: Theme, accent: Accent) {
  const root = document.documentElement;
  root.classList.toggle('dark', theme === 'dark');
  root.style.colorScheme = theme;
  root.dataset.accent = accent;
}

function prefersReducedMotion() {
  return window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;
}

/**
 * Runs a theme change with an animation: the old and new themes cross-fade. A view transition fades two
 * snapshots on the graphics card, so it stays smooth on large high-resolution screens (a growing circle
 * clip had to be repainted every frame and stuttered in Chrome); without view transitions the colours fade.
 */
function animateChange(change: () => void) {
  const root = document.documentElement;
  if (prefersReducedMotion()) {
    change();
    return;
  }
  if (!document.startViewTransition) {
    root.classList.add('theme-fading');
    change();
    window.setTimeout(() => root.classList.remove('theme-fading'), 450);
    return;
  }
  root.classList.add('theme-vt');
  // flushSync so React has re-rendered (icons, charts) before the browser takes the "after" snapshot.
  const transition = document.startViewTransition(() => flushSync(change));
  transition.finished.finally(() => root.classList.remove('theme-vt'));
}

interface ThemeStore {
  theme: Theme;
  accent: Accent;
  setTheme: (theme: Theme) => void;
  toggleTheme: () => void;
  setAccent: (accent: Accent) => void;
}

// First visit: start from the OS setting. After that, whatever the user last picked.
const initialTheme = savedTheme() ?? systemTheme();
const initialAccent = savedAccent();
applyToDocument(initialTheme, initialAccent);

export const useThemeStore = create<ThemeStore>((set, get) => ({
  theme: initialTheme,
  accent: initialAccent,

  setTheme: (theme) => {
    write(STORAGE_KEY, theme);
    if (theme === get().theme) return;
    animateChange(() => {
      applyToDocument(theme, get().accent);
      set({ theme });
    });
  },

  toggleTheme: () => get().setTheme(get().theme === 'dark' ? 'light' : 'dark'),

  setAccent: (accent) => {
    write(ACCENT_KEY, accent);
    if (accent === get().accent) return;
    animateChange(() => {
      applyToDocument(get().theme, accent);
      set({ accent });
    });
  },
}));
