import type { AuthUser, LoginCredentials } from '@/types/auth';
import { get, post } from './http';

export const authService = {
  login: (credentials: LoginCredentials) =>
    post<{ user: AuthUser; token: string }>('/auth/login', { email: credentials.email.trim(), password: credentials.password }),

  changePassword: (_userId: string, currentPassword: string, newPassword: string) =>
    post<void>('/auth/change-password', { currentPassword, newPassword }),

  logout: () => post<void>('/auth/logout'),

  /** The token is already attached by the axios interceptor. */
  getCurrentUser: (_token: string) => get<AuthUser>('/auth/me'),
};
