import { Menu, ChevronDown, LogOut, User, Search } from 'lucide-react';
import { useState, useRef, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { cn } from '@/lib/utils';
import { Avatar } from '@/components/ui/Avatar';
import { useUIStore } from '@/store/uiStore';
import { useAuth } from '@/features/auth/hooks/useAuth';
import { isSuperAdminRole, ROLE_LABELS } from '@/config/permissions';
import { ThemeToggle } from '@/components/ui/ThemeToggle';
import { AccentPicker } from '@/components/ui/AccentPicker';

interface TopbarProps {
  contextLabel?: React.ReactNode;
  /** Opens the page search. */
  onSearch: () => void;
}

const isMac = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform);

export function Topbar({ contextLabel, onSearch }: TopbarProps) {
  const { user, logout } = useAuth();
  const { setMobileSidebarOpen } = useUIStore();
  const navigate = useNavigate();
  const [profileOpen, setProfileOpen] = useState(false);
  const profileRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function handleClick(e: MouseEvent) {
      if (profileRef.current && !profileRef.current.contains(e.target as Node)) {
        setProfileOpen(false);
      }
    }
    document.addEventListener('mousedown', handleClick);
    return () => document.removeEventListener('mousedown', handleClick);
  }, []);

  async function handleLogout() {
    await logout();
    navigate('/login');
  }

  const profilePath = user?.role === 'ADMIN' ? '/admin/profile' : '/hr/profile';

  return (
    <header className="relative z-30 h-16 bg-card/70 backdrop-blur-xl border-b border-surface-200/80 flex items-center justify-between px-4 lg:px-6 gap-4 flex-shrink-0">
      {/* Left: mobile hamburger + context label */}
      <div className="flex items-center gap-2 min-w-0">
        <button
          onClick={() => setMobileSidebarOpen(true)}
          className="lg:hidden p-2 rounded-lg text-surface-500 hover:bg-surface-100 hover:text-surface-700 transition-colors"
          aria-label="Open sidebar"
        >
          <Menu className="h-5 w-5" />
        </button>

        {contextLabel && contextLabel}
      </div>

      {/* Right: page search + theme + profile */}
      <div className="flex items-center gap-1.5 flex-shrink-0">
        <button
          type="button"
          onClick={onSearch}
          className="hidden md:flex items-center gap-2 h-9 w-56 rounded-xl border border-surface-200 bg-surface-50/80 px-3 text-sm text-surface-400 hover:border-surface-300 hover:text-surface-600"
        >
          <Search className="h-4 w-4" />
          <span className="flex-1 text-left">Search pages...</span>
          <kbd className="rounded-md border border-surface-200 bg-card px-1.5 text-2xs font-medium">{isMac ? '⌘K' : 'Ctrl K'}</kbd>
        </button>
        <button
          type="button"
          onClick={onSearch}
          className="md:hidden inline-flex h-9 w-9 items-center justify-center rounded-xl text-surface-500 hover:bg-surface-100"
          aria-label="Search pages"
        >
          <Search className="h-[18px] w-[18px]" />
        </button>
        <ThemeToggle className="mx-1" />
        <div className="mx-1 hidden sm:block h-6 w-px bg-surface-200" aria-hidden="true" />

        {/* Profile dropdown */}
        <div ref={profileRef} className="relative">
          <button
            onClick={() => setProfileOpen((v) => !v)}
            className={cn('flex items-center gap-2 pl-1 pr-2 py-1 rounded-xl hover:bg-surface-100', profileOpen && 'bg-surface-100')}
            aria-haspopup="true"
            aria-expanded={profileOpen}
          >
            <Avatar
              name={user ? `${user.firstName} ${user.lastName}` : 'User'}
              size="sm"
            />
            <div className="hidden sm:block text-left">
              <p className="text-sm font-medium text-surface-900 leading-tight">
                {user?.firstName} {user?.lastName}
              </p>
              <p className="text-2xs text-surface-400 leading-tight">
                {user ? ROLE_LABELS[user.role] : ''}
              </p>
            </div>
            <ChevronDown className={cn('hidden sm:block h-3.5 w-3.5 text-surface-400 transition-transform duration-300', profileOpen && 'rotate-180')} />
          </button>

          {profileOpen && (
            <div className="absolute right-0 top-full mt-2 w-60 origin-top-right bg-card rounded-2xl shadow-soft-xl border border-surface-200 z-50 p-1.5 animate-pop-in" role="menu">
              <div className="px-3 py-2.5 mb-1 border-b border-surface-100">
                <p className="text-sm font-semibold text-surface-900">{user?.firstName} {user?.lastName}</p>
                <p className="text-xs text-surface-500">{user?.email}</p>
              </div>
              <div className="px-3 pb-2.5 pt-1 mb-1 border-b border-surface-100">
                <p className="mb-2 text-2xs font-semibold uppercase tracking-[0.08em] text-surface-400">Accent colour</p>
                <AccentPicker />
              </div>
              {/* Super Admin roles have no profile page (no edit profile / change password). */}
              {!isSuperAdminRole(user?.role) && (
                <button
                  onClick={() => { setProfileOpen(false); navigate(profilePath); }}
                  role="menuitem"
                  className="flex items-center gap-2.5 w-full px-3 py-2 rounded-lg text-sm text-surface-700 hover:bg-surface-100"
                >
                  <User className="h-4 w-4 text-surface-400" />
                  My Profile
                </button>
              )}
              <div className={isSuperAdminRole(user?.role) ? 'py-0.5' : 'border-t border-surface-100 mt-1 pt-1'}>
                <button
                  onClick={handleLogout}
                  role="menuitem"
                  className="flex items-center gap-2.5 w-full px-3 py-2 rounded-lg text-sm text-danger-600 hover:bg-danger-50"
                >
                  <LogOut className="h-4 w-4" />
                  Sign Out
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
