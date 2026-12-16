import axios from 'axios';
import { env } from '@/config/environment';
import { reportNetworkFailure } from './connectivity';

export const apiClient = axios.create({
  baseURL: env.apiBaseUrl,
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json',
  },
});

apiClient.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('auth_token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

/** Sign-in answers 401 for a wrong password; that must reach the form, not trigger a sign-out. */
const AUTH_ENDPOINTS = ['/auth/login'];

apiClient.interceptors.response.use(
  (response) => response,
  async (error) => {
    const url: string = error.config?.url ?? '';
    // No response at all (not a cancelled request): maybe the connection dropped. The offline screen decides.
    if (axios.isAxiosError(error) && !error.response && error.code !== 'ERR_CANCELED') reportNetworkFailure();
    if (error.response?.status === 401 && !AUTH_ENDPOINTS.some((p) => url.endsWith(p))) {
      localStorage.removeItem('auth_token');
      localStorage.removeItem('auth_user');
      window.location.href = '/login';
    }
    return Promise.reject(await toApiError(error));
  }
);

/** An `Error`, so existing `err instanceof Error ? err.message` handling shows the server's text. */
export class ApiError extends Error {
  status: number;
  code?: string;
  fields?: Record<string, string>;

  constructor(message: string, status: number, code?: string, fields?: Record<string, string>) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.fields = fields;
  }
}

/** Error bodies are JSON, except when the request asked for a file (blob): then parse the blob. */
async function toApiError(error: unknown): Promise<ApiError> {
  if (!axios.isAxiosError(error)) {
    return new ApiError(error instanceof Error ? error.message : 'An unknown error occurred', 0);
  }
  let data = error.response?.data as { message?: string; code?: string; fields?: Record<string, string> } | Blob | undefined;
  if (data instanceof Blob) {
    try {
      data = JSON.parse(await data.text());
    } catch {
      data = undefined;
    }
  }
  const body = data as { message?: string; code?: string; fields?: Record<string, string> } | undefined;
  const offline = !error.response ? 'Cannot reach the server. Check your internet connection and try again.' : undefined;
  return new ApiError(body?.message || offline || error.message || 'An error occurred', error.response?.status ?? 0, body?.code, body?.fields);
}

export function normalizeApiError(error: unknown): ApiError {
  return error instanceof ApiError ? error : new ApiError(error instanceof Error ? error.message : 'An unknown error occurred', 0);
}
