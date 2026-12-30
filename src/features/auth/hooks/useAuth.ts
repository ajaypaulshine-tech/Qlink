import { useAuthStore } from '@/store/authStore';
import { authService } from '@/services';
import { preloadBranding } from '@/hooks/useBranding';
import type { LoginCredentials } from '@/types/auth';

export function useAuth() {
  const { user, token, isAuthenticated, isLoading, setAuth, clearAuth } = useAuthStore();

  async function login(credentials: LoginCredentials) {
    const { user: authUser, token: authToken } = await authService.login(credentials);
    await preloadBranding(authUser, authToken);
    setAuth(authUser, authToken);
    return authUser;
  }

  async function logout() {
    await authService.logout();
    clearAuth();
  }

  return { user, token, isAuthenticated, isLoading, login, logout };
}
