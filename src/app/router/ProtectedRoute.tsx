import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useAuthStore } from '@/store/authStore';
import { homePathForRole } from '@/config/navigation';
import { AppLoader } from '@/components/feedback/PageLoader';
import { TopProgressBar } from '@/components/layout/TopProgressBar';

/** Shown while the session is restored or a page's code is first downloaded. */
export function FullPageLoader() {
  return (
    <div className="min-h-screen grid place-items-center bg-surface-50" role="status" aria-live="polite" aria-label="Loading">
      <TopProgressBar active />
      <div className="flex flex-col items-center gap-4 animate-fade-in">
        <AppLoader size={60} />
        <p className="text-sm font-medium text-surface-500">Loading...</p>
      </div>
    </div>
  );
}

export function ProtectedRoute() {
  const { isAuthenticated, isLoading } = useAuthStore();
  const location = useLocation();

  if (isLoading) return <FullPageLoader />;

  if (!isAuthenticated) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  return <Outlet />;
}

/** "/" sends a signed-in user to their own dashboard (ProtectedRoute handles everyone else). */
export function HomeRedirect() {
  const { user } = useAuthStore();
  return <Navigate to={user ? homePathForRole(user.role) : '/login'} replace />;
}
