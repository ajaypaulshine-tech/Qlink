import { useLayoutEffect, useRef, useState } from 'react';
import { cn } from '@/lib/utils';

interface Tab {
  id: string;
  label: string;
  icon?: React.ReactNode;
  badge?: string | number;
}

interface TabsProps {
  tabs: Tab[];
  activeTab: string;
  onChange: (tabId: string) => void;
  variant?: 'underline' | 'pill';
  className?: string;
}

const reducedMotion = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;

/**
 * Slides the tab's content in from the side the user moved towards. The content is whatever
 * follows the tab bar in the page, so pages need no wrapper around each panel.
 */
function animatePanels(root: HTMLElement, direction: 1 | -1) {
  if (reducedMotion()) return;
  let el = root.nextElementSibling as HTMLElement | null;
  for (let i = 0; el && i < 4; el = el.nextElementSibling as HTMLElement | null, i++) {
    if (el.getAttribute('role') === 'dialog') break;
    // Drop the page-entry animation so the two do not run on top of each other.
    el.getAnimations().forEach((a) => a.cancel());
    el.animate(
      [
        { opacity: 0, transform: `translateX(${direction * 28}px)`, filter: 'blur(2px)' },
        { opacity: 1, transform: 'none', filter: 'none' },
      ],
      { duration: 380, delay: i * 40, easing: 'cubic-bezier(0.16, 1, 0.3, 1)', fill: 'backwards' }
    );
  }
}

/** Position of the active tab, so one indicator can glide between tabs instead of jumping. */
function useIndicator(tabs: Tab[], activeTab: string) {
  const rootRef = useRef<HTMLDivElement>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const [box, setBox] = useState<{ left: number; width: number } | null>(null);
  const previous = useRef(activeTab);

  useLayoutEffect(() => {
    const list = listRef.current;
    if (!list) return;
    const measure = () => {
      const active = list.querySelector<HTMLElement>('[data-active="true"]');
      setBox(active ? { left: active.offsetLeft, width: active.offsetWidth } : null);
    };
    measure();
    // On narrow screens, bring the active tab to the middle of the (sideways-scrolling) list.
    const active = list.querySelector<HTMLElement>('[data-active="true"]');
    if (active && list.scrollWidth > list.clientWidth) {
      list.scrollTo({ left: active.offsetLeft - (list.clientWidth - active.offsetWidth) / 2, behavior: 'smooth' });
    }

    if (previous.current !== activeTab && rootRef.current) {
      const from = tabs.findIndex((t) => t.id === previous.current);
      const to = tabs.findIndex((t) => t.id === activeTab);
      animatePanels(rootRef.current, to >= from ? 1 : -1);
    }
    previous.current = activeTab;

    const observer = new ResizeObserver(measure);
    observer.observe(list);
    return () => observer.disconnect();
    // `tabs` is read only to find the direction; a new array each render must not re-run this.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeTab]);

  return { rootRef, listRef, box };
}

function TabBadge({ value, active, pill }: { value: string | number; active: boolean; pill: boolean }) {
  return (
    <span
      className={cn(
        'inline-flex items-center justify-center h-5 min-w-[20px] px-1.5 rounded-full text-xs font-semibold transition-colors duration-200',
        active ? 'bg-brand-100 text-brand-700' : pill ? 'bg-surface-200 text-surface-600' : 'bg-surface-100 text-surface-500'
      )}
    >
      {value}
    </span>
  );
}

export function Tabs({ tabs, activeTab, onChange, variant = 'underline', className }: TabsProps) {
  const { rootRef, listRef, box } = useIndicator(tabs, activeTab);

  // Arrow keys move between tabs, Home / End jump to the ends.
  const onKeyDown = (e: React.KeyboardEvent) => {
    const i = tabs.findIndex((t) => t.id === activeTab);
    const next =
      e.key === 'ArrowRight' ? tabs[(i + 1) % tabs.length]
      : e.key === 'ArrowLeft' ? tabs[(i - 1 + tabs.length) % tabs.length]
      : e.key === 'Home' ? tabs[0]
      : e.key === 'End' ? tabs[tabs.length - 1]
      : undefined;
    if (!next) return;
    e.preventDefault();
    onChange(next.id);
    requestAnimationFrame(() => listRef.current?.querySelector<HTMLElement>('[data-active="true"]')?.focus());
  };

  const tabButtons = (pill: boolean) =>
    tabs.map((tab) => {
      const active = tab.id === activeTab;
      return (
        <button
          key={tab.id}
          type="button"
          role="tab"
          aria-selected={active}
          tabIndex={active ? 0 : -1}
          data-active={active}
          onClick={() => onChange(tab.id)}
          className={cn(
            'relative z-10 flex flex-shrink-0 items-center gap-2 text-sm font-medium whitespace-nowrap',
            pill ? 'px-4 py-2 rounded-lg' : 'px-4 py-3 rounded-t-lg',
            active
              ? pill ? 'text-surface-900' : 'text-brand-600'
              : pill ? 'text-surface-500 hover:text-surface-700' : 'text-surface-500 hover:text-surface-800 hover:bg-surface-100/70'
          )}
        >
          {tab.icon}
          {tab.label}
          {tab.badge !== undefined && <TabBadge value={tab.badge} active={active} pill={pill} />}
        </button>
      );
    });

  if (variant === 'pill') {
    return (
      <div ref={rootRef} className={cn('w-fit max-w-full', className)}>
        <div ref={listRef} className="relative flex gap-1 p-1 bg-surface-100 rounded-xl overflow-x-auto no-scrollbar" role="tablist" onKeyDown={onKeyDown}>
          {box && (
            <span
              aria-hidden="true"
              className="absolute top-1 bottom-1 rounded-lg bg-card shadow-soft-sm transition-all duration-300 ease-[cubic-bezier(0.16,1,0.3,1)]"
              style={{ left: box.left, width: box.width }}
            />
          )}
          {tabButtons(true)}
        </div>
      </div>
    );
  }

  return (
    <div ref={rootRef} className={className}>
      {/* The baseline is an inset shadow (not a border) so the list can scroll sideways on phones. */}
      <div
        ref={listRef}
        className="relative flex gap-1 overflow-x-auto no-scrollbar shadow-[inset_0_-1px_0_rgb(var(--c-surface-200))]"
        role="tablist"
        aria-label="Tabs"
        onKeyDown={onKeyDown}
      >
        {tabButtons(false)}
        {box && (
          <span
            aria-hidden="true"
            className="absolute bottom-0 h-0.5 rounded-full bg-brand-600 transition-all duration-300 ease-[cubic-bezier(0.16,1,0.3,1)]"
            style={{ left: box.left, width: box.width }}
          />
        )}
      </div>
    </div>
  );
}
