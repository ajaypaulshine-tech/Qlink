import { apiClient } from '@/lib/axios';
import { get } from './http';

export interface Branding {
  name: string;
  /** The tenant's own logo as a data URL (the sub company's for HR); undefined when none is set. */
  logoUrl?: string;
  /** The company's logo, which an HR user's sub company falls back to. */
  companyLogoUrl?: string;
}

interface ApiBranding {
  name: string;
  logoUrl?: string | null;
  companyLogoUrl?: string | null;
}

function toBranding(row: ApiBranding): Branding {
  return { name: row.name, logoUrl: row.logoUrl ?? undefined, companyLogoUrl: row.companyLogoUrl ?? undefined };
}

/** The signed-in company's (Admin) or sub company's (HR) logo: docs/PLATFORM_TIME_API.md `logoUrl`. */
export const brandingService = {
  async get(): Promise<Branding> {
    return toBranding(await get<ApiBranding>('/branding'));
  },

  /** During sign-in, before the token is stored for the axios interceptor to attach. */
  async getWithToken(token: string): Promise<Branding> {
    const { data } = await apiClient.get<ApiBranding>('/branding', { headers: { Authorization: `Bearer ${token}` } });
    return toBranding(data);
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

