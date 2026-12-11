import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { CornerDownLeft, Search } from 'lucide-react';
import { cn } from '@/lib/utils';
import type { NavItem } from '@/config/navigation';
import { NAV_ICONS } from '@/config/navIcons';

interface CommandPaletteProps {
  open: boolean;
  onClose: () => void;
  navItems: NavItem[];
}

interface Entry {
  label: string;
  group: string;
  path: string;
  icon: string;
}

/** Every page in the menu, flattened, with its section (or parent) as the group. */
function entriesFrom(items: NavItem[]): Entry[] {
  let section = 'Pages';
  return items.flatMap((item) => {
    section = item.section ?? section;
    if (item.children) {
      return item.children.map((c) => ({ label: c.label, group: item.label, path: c.path, icon: c.icon }));
    }
    return [{ label: item.label, group: section, path: item.path, icon: item.icon }];
  });
}

/** Quick page search, opened with Ctrl/⌘ + K or the search box in the topbar. */
export function CommandPalette({ open, onClose, navItems }: CommandPaletteProps) {
  const navigate = useNavigate();
  const [query, setQuery] = useState('');
  const [active, setActive] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  const results = useMemo(() => {
    const q = query.trim().toLowerCase();
    const all = entriesFrom(navItems);
    return q ? all.filter((e) => `${e.label} ${e.group}`.toLowerCase().includes(q)) : all;
  }, [navItems, query]);

  useEffect(() => {
    if (!open) return;
    setQuery('');
    setActive(0);
    inputRef.current?.focus();
  }, [open]);

  if (!open) return null;

  const go = (entry: Entry | undefined) => {
    if (!entry) return;
    onClose();
    navigate(entry.path);
  };

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setActive((i) => Math.min(i + 1, results.length - 1));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setActive((i) => Math.max(i - 1, 0));
    } else if (e.key === 'Enter') {
      e.preventDefault();
      go(results[active]);
    } else if (e.key === 'Escape') {
      e.preventDefault();
      onClose();
    }
  };

  return (
    <div className="fixed inset-0 z-[60] flex items-start justify-center p-4 pt-[12vh]" role="dialog" aria-modal="true" aria-label="Search pages">
      <div className="absolute inset-0 bg-slate-950/40 backdrop-blur-sm animate-fade-in" onClick={onClose} aria-hidden="true" />
      <div className="relative w-full max-w-lg overflow-hidden rounded-2xl border border-surface-200 bg-card shadow-soft-xl animate-scale-in">
        <div className="flex items-center gap-3 border-b border-surface-100 px-4">
          <Search className="h-4 w-4 flex-shrink-0 text-surface-400" />
          <input
            ref={inputRef}
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setActive(0);
            }}
            onKeyDown={onKeyDown}
            placeholder="Search pages..."
            className="h-14 flex-1 bg-transparent text-sm text-surface-900 placeholder-surface-400 outline-none"
            aria-controls="command-results"
            aria-activedescendant={results[active] ? `cmd-${results[active].path}` : undefined}
          />
          <kbd className="rounded-md border border-surface-200 px-1.5 py-0.5 text-2xs font-medium text-surface-400">Esc</kbd>
        </div>
        <ul id="command-results" role="listbox" className="max-h-80 overflow-y-auto scrollbar-thin p-2">
          {results.length === 0 && <li className="px-3 py-8 text-center text-sm text-surface-400">No pages match "{query}"</li>}
          {results.map((entry, i) => {
            const Icon = NAV_ICONS[entry.icon];
            const showGroup = i === 0 || results[i - 1]?.group !== entry.group;
            return (
              <li key={entry.path}>
                {showGroup && <p className="px-3 pb-1 pt-2 text-2xs font-semibold uppercase tracking-[0.08em] text-surface-400">{entry.group}</p>}
                <button
                  id={`cmd-${entry.path}`}
                  type="button"
                  role="option"
                  aria-selected={i === active}
                  onMouseMove={() => setActive(i)}
                  onClick={() => go(entry)}
                  className={cn(
                    'flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left text-sm',
                    i === active ? 'bg-brand-50 text-brand-700' : 'text-surface-700'
                  )}
                >
                  <span className={cn('flex h-7 w-7 items-center justify-center rounded-lg', i === active ? 'bg-brand-100 text-brand-600' : 'bg-surface-100 text-surface-500')}>
                    {Icon && <Icon className="h-4 w-4" />}
                  </span>
                  <span className="flex-1 font-medium">{entry.label}</span>
                  {i === active && <CornerDownLeft className="h-3.5 w-3.5 animate-pop-in" />}
                </button>
              </li>
            );
          })}
        </ul>
      </div>
    </div>
  );
}
