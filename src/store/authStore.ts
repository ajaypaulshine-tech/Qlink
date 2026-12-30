import { create } from 'zustand';
import type { AuthUser } from '@/types/auth';
import { queryClient } from '@/lib/queryClient';
import { clearSavedLogo } from '@/lib/savedLogo';
import { useUIStore } from './uiStore';

interface AuthStore {
  user: AuthUser | null;
  token: string | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  setAuth: (user: AuthUser, token: string) => void;
  updateUser: (patch: Partial<AuthUser>) => void;
  clearAuth: () => void;
  setLoading: (loading: boolean) => void;
  hydrateFromStorage: () => void;
}

const STORAGE_KEY_USER = 'auth_user';
const STORAGE_KEY_TOKEN = 'auth_token';

export const useAuthStore = create<AuthStore>((set) => ({
  user: null,
  token: null,
  isAuthenticated: false,
  isLoading: true,

  setAuth: (user, token) => {
    localStorage.setItem(STORAGE_KEY_USER, JSON.stringify(user));
    localStorage.setItem(STORAGE_KEY_TOKEN, token);
    set({ user, token, isAuthenticated: true, isLoading: false });
  },

  // Applies profile edits to the signed-in user and keeps the stored session in sync.
  updateUser: (patch) =>
    set((state) => {
      if (!state.user) return state;
      const user = { ...state.user, ...patch };
      localStorage.setItem(STORAGE_KEY_USER, JSON.stringify(user));
      return { user };
    }),

  // Drops everything tied to the signed-in user so the next account never sees their cached data or scope.
  clearAuth: () => {
    queryClient.clear();
    clearSavedLogo();
    useUIStore.getState().setSelectedSubCompany('');
    localStorage.removeItem(STORAGE_KEY_USER);
    localStorage.removeItem(STORAGE_KEY_TOKEN);
    set({ user: null, token: null, isAuthenticated: false, isLoading: false });
  },

  setLoading: (loading) => set({ isLoading: loading }),

  hydrateFromStorage: () => {
    try {
      const userStr = localStorage.getItem(STORAGE_KEY_USER);
      const token = localStorage.getItem(STORAGE_KEY_TOKEN);
      if (userStr && token) {
        const user = JSON.parse(userStr) as AuthUser;
        set({ user, token, isAuthenticated: true, isLoading: false });
      } else {
        set({ isLoading: false });
      }
    } catch {
      set({ isLoading: false });
    }
  },
}));
