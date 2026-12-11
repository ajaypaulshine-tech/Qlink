import { useCallback, useEffect, useRef, useState } from 'react';
import { Outlet, useLocation, useNavigation } from 'react-router-dom';
import { Sidebar } from './Sidebar';
import { Topbar } from './Topbar';
import { CommandPalette } from './CommandPalette';
import { ModuleLoader } from './ModuleLoader';
import { moduleLoaderFor, type ModuleLoaderInfo } from '@/config/moduleLoaders';
import { visibleNav, type NavItem } from '@/config/navigation';
import { useUIStore } from '@/store/uiStore';
import { useFeatureAccess, useModuleChangesFromOtherTabs } from '@/features/modules/hooks/useModules';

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
  useModuleChangesFromOtherTabs();
  const shownNav = visibleNav(navItems, access);

  // A page that is still downloading shows a bar across the top instead of a frozen screen.
  const navigation = useNavigation();
  const loading = navigation.state === 'loading';

  const { pathname } = useLocation();

  // Entering a product module (from elsewhere, or on landing) shows its branded loader. The
  // target of a pending navigation counts, so the loader covers the module's download too.
  const targetModule = moduleLoaderFor(navigation.location?.pathname ?? pathname);
  const [splash, setSplash] = useState<ModuleLoaderInfo | null>(targetModule);
  const lastModule = useRef(targetModule?.key);
  useEffect(() => {
    if (targetModule?.key === lastModule.current) return;
    lastModule.current = targetModule?.key;
    if (targetModule) setSplash(targetModule);
  }, [targetModule]);
  const endSplash = useCallback(() => setSplash(null), []);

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
    <div className="flex h-screen overflow-hidden bg-surface-50">
      {loading && !splash && (
        <div className="fixed inset-x-0 top-0 z-[70] h-0.5 overflow-hidden" role="progressbar" aria-label="Loading page">
          <div className="route-progress h-full w-1/2" />
        </div>
      )}
      <Sidebar navItems={shownNav} roleName={roleName} />
      <div className="relative flex flex-col flex-1 min-w-0 overflow-hidden">
        <Topbar contextLabel={contextLabel} onSearch={() => setSearchOpen(true)} />
        {splash && (
          <div className="absolute inset-x-0 bottom-0 top-16 z-20">
            <ModuleLoader key={splash.key} module={splash} ready={!loading} onDone={endSplash} />
          </div>
        )}
        <main key={scopeKey} ref={mainRef} className="app-canvas flex-1 overflow-y-auto scrollbar-thin">
          <div className="mx-auto w-full max-w-[1600px]">
            <Outlet />
          </div>
        </main>
      </div>
      <CommandPalette open={searchOpen} onClose={() => setSearchOpen(false)} navItems={shownNav} />
    </div>
  );
}
