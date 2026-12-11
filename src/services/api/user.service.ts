import type { AppUser, CreateUserPayload } from '@/types/user';
import type { PaginatedResponse, PaginationParams, FilterParams } from '@/types/common';
import { get, patch, post } from './http';

/** The profile page reads and edits the signed-in user through `/auth/profile`, which every role may use. */
function isSelf(id: string): boolean {
  try {
    return (JSON.parse(localStorage.getItem('auth_user') ?? 'null') as { id?: string } | null)?.id === id;
  } catch {
    return false;
  }
}

export const userService = {
  getUsers: (params?: PaginationParams & FilterParams & { companyId?: string; subCompanyId?: string; role?: string }) =>
    get<PaginatedResponse<AppUser>>('/users', params),
  getUserById: (id: string) => get<AppUser>(isSelf(id) ? '/auth/profile' : `/users/${id}`),
  createUser: (payload: CreateUserPayload) => post<AppUser>('/users', payload),
  updateUser: (id: string, payload: Partial<CreateUserPayload>) =>
    isSelf(id)
      ? patch<AppUser>('/auth/profile', { firstName: payload.firstName, lastName: payload.lastName, phone: payload.phone })
      : patch<AppUser>(`/users/${id}`, payload),
  async toggleUserStatus(id: string): Promise<AppUser> {
    const current = await get<AppUser>(`/users/${id}`);
    return patch<AppUser>(`/users/${id}/status`, { status: current.status === 'ACTIVE' ? 'INACTIVE' : 'ACTIVE' });
  },
};
