import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useAuthStore } from '@/store/authStore';
import { homePathForRole } from '@/config/navigation';

/** Shown while the session is restored or a page's code is first downloaded. */
export function FullPageLoader() {
  return (
    <div className="min-h-screen flex items-center justify-center bg-surface-50">
      <div className="flex flex-col items-center gap-3">
        <div className="h-8 w-8 border-2 border-brand-600 border-t-transparent rounded-full animate-spin" />
        <p className="text-sm text-surface-500">Loading...</p>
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
