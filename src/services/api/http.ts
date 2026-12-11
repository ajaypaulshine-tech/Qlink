import { apiClient } from '@/lib/axios';

type Params = Record<string, unknown> | undefined;

/** Drops empty filters so they are not sent as `?search=` / `?status=undefined`. */
export function clean(params?: Params): Record<string, unknown> | undefined {
  if (!params) return undefined;
  return Object.fromEntries(Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== ''));
}

export async function get<T>(url: string, params?: Params): Promise<T> {
  return (await apiClient.get<T>(url, { params: clean(params) })).data;
}

export async function post<T>(url: string, body?: unknown): Promise<T> {
  return (await apiClient.post<T>(url, body)).data;
}

export async function put<T>(url: string, body?: unknown): Promise<T> {
  return (await apiClient.put<T>(url, body)).data;
}

export async function patch<T>(url: string, body?: unknown): Promise<T> {
  return (await apiClient.patch<T>(url, body)).data;
}

export async function del(url: string): Promise<void> {
  await apiClient.delete(url);
}

/** Resolves to `undefined` instead of throwing when the server answers 404. */
export async function getOrNothing<T>(url: string): Promise<T | undefined> {
  try {
    return await get<T>(url);
  } catch (error) {
    if ((error as { status?: number }).status === 404) return undefined;
    throw error;
  }
}
