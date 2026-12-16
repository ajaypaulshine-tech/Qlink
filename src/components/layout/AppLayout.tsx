import { useEffect, useRef, useState } from 'react';
import { Outlet, useLocation, useNavigation } from 'react-router-dom';
import { Sidebar } from './Sidebar';
import { Topbar } from './Topbar';
import { CommandPalette } from './CommandPalette';
import { TopProgressBar } from './TopProgressBar';
import { AppLoader } from '@/components/feedback/PageLoader';
import { visibleNav, type NavItem } from '@/config/navigation';
import { useUIStore } from '@/store/uiStore';
import { useFeatureAccess } from '@/features/modules/hooks/useModules';

interface AppLayoutProps {
  navItems: NavItem[];
  roleName: string;
  contextLabel?: React.ReactNode;
}

export function AppLayout({ navItems, roleName, contextLabel }: AppLayoutProps) {
  // Remount the page when the Admin switches sub-company, so page numbers, picked employees and
  // other selections from the previous scope never carry over.
  const scopeKey = useUIStore((s) => s.selectedSubCompanyId);
  // Hide what the company is not subscribed to; FeatureRoute still guards direct links.
  const access = useFeatureAccess();
  const shownNav = visibleNav(navItems, access);

  // A page that is still downloading shows a progress bar across the top; the current page stays usable.
  const navigation = useNavigation();
  const loading = navigation.state === 'loading';
  const showLoader = useNavigationLoader(loading);

  const { pathname } = useLocation();

  // Each new page starts at the top.
  const mainRef = useRef<HTMLElement>(null);
  useEffect(() => {
    mainRef.current?.scrollTo({ top: 0 });
  }, [pathname]);

  const [searchOpen, setSearchOpen] = useState(false);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setSearchOpen((v) => !v);
      }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, []);

  return (
    <div className="flex h-screen overflow-hidden bg-surface-50 print:block print:h-auto print:overflow-visible print:bg-white">
      <div className="print:hidden"><TopProgressBar active={loading} /></div>
      <div className="contents print:hidden"><Sidebar navItems={shownNav} roleName={roleName} /></div>
      <div className="relative flex flex-col flex-1 min-w-0 overflow-hidden print:block print:overflow-visible">
        <div className="flex-shrink-0 print:hidden"><Topbar contextLabel={contextLabel} onSearch={() => setSearchOpen(true)} /></div>
        {showLoader && (
          <div className="absolute inset-x-0 bottom-0 top-16 z-20 grid place-items-center bg-surface-50 animate-fade-in" role="status" aria-live="polite" aria-label="Loading page">
            <div className="flex flex-col items-center gap-4">
              <AppLoader />
              <p className="text-sm font-medium text-surface-500">Loading...</p>
            </div>
          </div>
        )}
        <main key={scopeKey} ref={mainRef} className="app-canvas flex-1 overflow-y-auto scrollbar-thin print:overflow-visible print:bg-white">
          <div className="mx-auto w-full max-w-[1600px] print:max-w-none">
            <Outlet />
          </div>
        </main>
      </div>
      <CommandPalette open={searchOpen} onClose={() => setSearchOpen(false)} navItems={shownNav} />
    </div>
  );
}

/** The loader waits this long before showing, then stays at least this long, so it never flickers. */
const LOADER_DELAY_MS = 150;
const LOADER_MIN_MS = 400;

/** True while the next page is loading, ignoring loads too quick to notice. */
function useNavigationLoader(loading: boolean) {
  const [visible, setVisible] = useState(false);
  const shownAt = useRef(0);
  useEffect(() => {
    if (loading) {
      const timer = window.setTimeout(() => {
        shownAt.current = Date.now();
        setVisible(true);
      }, LOADER_DELAY_MS);
      return () => window.clearTimeout(timer);
    }
    const timer = window.setTimeout(() => setVisible(false), Math.max(LOADER_MIN_MS - (Date.now() - shownAt.current), 0));
    return () => window.clearTimeout(timer);
  }, [loading]);
  return visible;
}
