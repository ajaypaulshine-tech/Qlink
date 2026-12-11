import { sleep } from '@/lib/utils';
import type { Branding } from '../api/branding.service';

/** In-memory logo for demo mode (lost on reload, like the rest of the mock data). */
let current: Branding = { name: 'Company' };

export const brandingService = {
  async get(): Promise<Branding> {
    await sleep(100);
    return current;
  },

  async upload(file: File): Promise<Branding> {
    await sleep(200);
    const logoUrl = await new Promise<string>((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result));
      reader.onerror = () => reject(new Error('Could not read the file'));
      reader.readAsDataURL(file);
    });
    current = { ...current, logoUrl };
    return current;
  },

  async remove(): Promise<Branding> {
    await sleep(100);
    current = { name: current.name };
    return current;
  },
};
