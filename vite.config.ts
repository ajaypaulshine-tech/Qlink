import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import path from 'path';

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@': path.resolve(import.meta.dirname, './src'),
    },
  },
  server: {
    // Reachable from other devices on the same network (http://<this-machine-ip>:5173).
    host: true,
    // Public share links from `cloudflared tunnel --url http://localhost:5173`.
    allowedHosts: ['.trycloudflare.com'],
    // With VITE_API_BASE_URL=/api/v1 the browser calls the dev server, which forwards to the backend,
    // so the app works from any device without CORS or a hard-coded backend address.
    proxy: {
      '/api': 'http://localhost:8000',
    },
  },
});
