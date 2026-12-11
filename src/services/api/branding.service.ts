import { apiClient } from '@/lib/axios';
import { env } from '@/config/environment';
import { get } from './http';

export interface Branding {
  name: string;
  /** Absolute URL ready for an <img>; undefined when no logo is set. */
  logoUrl?: string;
}

interface ApiBranding {
  name: string;
  logoUrl?: string | null;
}

/** The server stores a path such as /uploads/logos/x.png; the image is served by the API host. */
function toBranding(row: ApiBranding): Branding {
  const origin = new URL(env.apiBaseUrl, window.location.origin).origin;
  return { name: row.name, logoUrl: row.logoUrl ? `${origin}${row.logoUrl}` : undefined };
}

/** The signed-in company's (Admin) or sub company's (HR) logo: docs/PLATFORM_TIME_API.md `logoUrl`. */
export const brandingService = {
  async get(): Promise<Branding> {
    return toBranding(await get<ApiBranding>('/branding'));
  },

  async upload(file: File): Promise<Branding> {
    const body = new FormData();
    body.append('file', file);
    const { data } = await apiClient.put<ApiBranding>('/branding/logo', body, { headers: { 'Content-Type': 'multipart/form-data' } });
    return toBranding(data);
  },

  async remove(): Promise<Branding> {
    return toBranding((await apiClient.delete<ApiBranding>('/branding/logo')).data);
  },
};

