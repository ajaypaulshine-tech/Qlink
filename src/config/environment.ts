export const env = {
  apiBaseUrl: import.meta.env.VITE_API_BASE_URL as string,
  appName: (import.meta.env.VITE_APP_NAME as string) || 'Strata',
  appVersion: (import.meta.env.VITE_APP_VERSION as string) || '1.0.0',
} as const;
