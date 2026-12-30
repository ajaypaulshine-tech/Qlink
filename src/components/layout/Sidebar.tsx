import { useEffect, useState } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import { ChevronDown, X, PanelLeftClose, PanelLeft } from 'lucide-react';
import { env } from '@/config/environment';
import { cn } from '@/lib/utils';
import type { NavItem } from '@/config/navigation';
import { NAV_ICONS } from '@/config/navIcons';
import { useUIStore } from '@/store/uiStore';
import { useTenantLogo } from '@/hooks/useBranding';

interface SidebarProps {
  navItems: NavItem[];
  brandName?: string;
  roleName?: string;
}

function NavItemComponent({ item, collapsed }: { item: NavItem; collapsed: boolean }) {
  const location = useLocation();
  const childActive = item.children?.some((c) => location.pathname.startsWith(c.path)) ?? false;
  const [open, setOpen] = useState(childActive);

  // Opening a page inside a closed group (from search, a link or the back button) expands it.
  useEffect(() => {
    if (childActive) setOpen(true);
  }, [childActive]);

  const Icon = NAV_ICONS[item.icon];
  const isActive = location.pathname === item.path ||
    (item.children ? childActive : location.pathname.startsWith(item.path));

  // Collapsed sidebar: a group becomes a plain link to its first child, so it still goes somewhere.
  if (item.children && collapsed) {
    const first = item.children[0];
    return (
      <NavLink to={first?.path ?? item.path} title={item.label} aria-label={item.label} className={cn('sidebar-link justify-center', isActive && 'sidebar-link-active')}>
        {Icon && <Icon className="h-[18px] w-[18px] flex-shrink-0" />}
      </NavLink>
    );
  }

  if (item.children) {
    return (
      <div>
        <button
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
          className={cn('sidebar-link w-full', isActive && !open && 'sidebar-link-active')}
        >
          {Icon && <Icon className={cn('h-[18px] w-[18px] flex-shrink-0', isActive && 'text-brand-600')} />}
          <span className="flex-1 text-left">{item.label}</span>
          <ChevronDown className={cn('h-3.5 w-3.5 transition-transform duration-300', !open && '-rotate-90')} />
        </button>
        <div className="collapse-grid" data-open={open}>
          <div>
            <div className="ml-[21px] mt-0.5 space-y-0.5 border-l border-surface-200 pl-2.5">
              {item.children.map((child) => {
                const ChildIcon = NAV_ICONS[child.icon];
                return (
                  <NavLink
                    key={child.path}
                    to={child.path}
                    tabIndex={open ? undefined : -1}
                    className={({ isActive: a }) => cn('sidebar-link text-[13px] py-1.5', a && 'sidebar-link-active')}
                  >
                    {ChildIcon && <ChildIcon className="h-4 w-4 flex-shrink-0" />}
                    {child.label}
                  </NavLink>
                );
              })}
            </div>
          </div>
        </div>
      </div>
    );
  }

  return (
    <NavLink
      to={item.path}
      className={({ isActive: a }) => cn('sidebar-link', collapsed && 'justify-center', a && 'sidebar-link-active')}
      title={collapsed ? item.label : undefined}
    >
      {Icon && <Icon className="h-[18px] w-[18px] flex-shrink-0" />}
      {!collapsed && <span className="truncate">{item.label}</span>}
    </NavLink>
  );
}

/**
 * The Strata mark: a ledger margin whose lines grow upward like a chart, ending in a sky-blue dot for "now".
 * Fixed brand colours (slate tile, white lines, sky dot) so the logo stays the same whatever accent is chosen.
 */
export function BrandLogo({ className, src, loading }: { className?: string; src?: string; loading?: boolean }) {
  const [failed, setFailed] = useState<string>();
  // An empty space, not the Strata mark, while a company's own logo is on its way.
  if (loading) return <div className={cn('flex-shrink-0 h-12 w-12', className)} aria-hidden="true" />;
  if (src && src !== failed) {
    return (
      <div className={cn('flex-shrink-0 h-12 w-12 rounded-xl flex items-center justify-center overflow-hidden', className)}>
        <img src={src} alt="" className="max-h-full max-w-full object-contain" onError={() => setFailed(src)} />
      </div>
    );
  }
  return (
    <div className={cn('flex-shrink-0 h-9 w-9 rounded-xl bg-[#0F172A] shadow-md shadow-slate-900/20 ring-1 ring-inset ring-white/10 flex items-center justify-center', className)}>
      <svg viewBox="0 0 48 48" className="h-[70%] w-[70%]" aria-hidden="true">
        <rect x="7" y="8" width="5" height="32" rx="2.5" fill="#fff" />
        <rect x="16" y="31" width="11" height="5" rx="2.5" fill="#fff" opacity=".5" />
        <rect x="16" y="22" width="16" height="5" rx="2.5" fill="#fff" opacity=".75" />
        <rect x="16" y="13" width="21" height="5" rx="2.5" fill="#fff" />
        <circle cx="42" cy="15.5" r="3.6" fill="#38BDF8" />
      </svg>
    </div>
  );
}

export function Sidebar({ navItems, brandName = env.appName, roleName }: SidebarProps) {
  const { sidebarCollapsed, mobileSidebarOpen, setMobileSidebarOpen, toggleSidebar } = useUIStore();
  const { pathname } = useLocation();
  // The company's own logo replaces the Strata mark; the Strata name stays.
  const logo = useTenantLogo();

  // Close the mobile drawer once a link has been followed.
  useEffect(() => {
    setMobileSidebarOpen(false);
  }, [pathname, setMobileSidebarOpen]);

  useEffect(() => {
    if (!mobileSidebarOpen) return;
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setMobileSidebarOpen(false);
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [mobileSidebarOpen, setMobileSidebarOpen]);

  const content = (collapsed: boolean) => (
    <div className="flex flex-col h-full">
      {/* Brand */}
      <div className={cn('flex items-center gap-3 h-16 px-4 flex-shrink-0', collapsed && 'justify-center px-2')}>
        <BrandLogo src={logo.src} loading={logo.loading} />
        {!collapsed && (
          <div className="min-w-0 animate-fade-in">
            <p className="font-brand text-[17px] font-bold leading-tight tracking-tight text-surface-900 truncate">{brandName}</p>
            {roleName && <p className="text-2xs text-surface-400 font-medium truncate">{roleName}</p>}
          </div>
        )}
      </div>

      {/* Navigation, with a heading wherever a new section starts */}
      <nav className="flex-1 overflow-y-auto scrollbar-thin py-2 px-2.5 space-y-0.5" aria-label="Main navigation">
        {navItems.map((item, i) => {
          const prev = navItems.slice(0, i).reverse().find((p) => p.section)?.section;
          const heading = item.section && item.section !== prev ? item.section : null;
          return (
            <div key={item.path}>
              {heading && (collapsed
                ? i > 0 && <div className="mx-3 my-3 border-t border-surface-200" aria-hidden="true" />
                : <p className={cn('sidebar-section', i === 0 && 'pt-1')}>{heading}</p>)}
              <NavItemComponent item={item} collapsed={collapsed} />
            </div>
          );
        })}
      </nav>

      {/* Footer: collapse toggle */}
      <div className={cn('flex-shrink-0 p-2.5', collapsed && 'flex justify-center')}>
        <button
          onClick={toggleSidebar}
          className={cn(
            'hidden lg:flex items-center gap-2 rounded-xl px-3 py-2 text-surface-400 hover:bg-surface-100 hover:text-surface-700',
            !collapsed && 'w-full'
          )}
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        >
          {collapsed
            ? <PanelLeft className="h-4 w-4 flex-shrink-0" />
            : (
              <>
                <PanelLeftClose className="h-4 w-4 flex-shrink-0" />
                <span className="text-xs font-medium">Collapse</span>
                <span className="ml-auto text-2xs text-surface-300">© 2026</span>
              </>
            )
          }
        </button>
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop sidebar */}
      <aside
        className={cn(
          'hidden lg:flex flex-col bg-card/80 backdrop-blur-xl border-r border-surface-200/80 flex-shrink-0 transition-[width] duration-300 ease-[cubic-bezier(0.16,1,0.3,1)] overflow-hidden',
          sidebarCollapsed ? 'w-[72px]' : 'w-[264px]'
        )}
        aria-label="Sidebar"
      >
        {content(sidebarCollapsed)}
      </aside>

      {/* Mobile drawer (always expanded) */}
      {mobileSidebarOpen && (
        <div className="lg:hidden fixed inset-0 z-50 flex">
          <div
            className="absolute inset-0 bg-slate-950/50 backdrop-blur-sm animate-fade-in"
            onClick={() => setMobileSidebarOpen(false)}
          />
          <aside className="relative flex flex-col w-[264px] bg-card shadow-soft-xl animate-slide-in-left">
            <button
              onClick={() => setMobileSidebarOpen(false)}
              className="absolute top-4 right-3 p-1.5 rounded-lg text-surface-400 hover:text-surface-600 hover:bg-surface-100"
              aria-label="Close sidebar"
            >
              <X className="h-4 w-4" />
            </button>
            {content(false)}
          </aside>
        </div>
      )}
    </>
  );
}
