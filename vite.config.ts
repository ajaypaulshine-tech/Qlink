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
  build: {
    rolldownOptions: {
      output: {
        // Libraries in their own long-lived chunks: the app's own code changes often, these rarely, so the browser
        // keeps them cached between releases, and the chart library loads only with the pages that draw charts.
        codeSplitting: {
          // A group takes only the modules it names, so a small helper shared with the app (clsx) never drags the
          // chart library into the first page load.
          includeDependenciesRecursively: false,
          groups: [
            { name: 'react', test: /node_modules[\\/](react|react-dom|react-router|react-router-dom|scheduler)[\\/]/, priority: 40 },
            { name: 'charts', test: /node_modules[\\/](recharts|d3-[^\\/]+|victory-vendor|decimal\.js-light|internmap|react-smooth|recharts-scale)[\\/]/, priority: 30 },
            { name: 'query', test: /node_modules[\\/]@tanstack[\\/]/, priority: 20 },
            { name: 'icons', test: /node_modules[\\/]lucide-react[\\/]/, priority: 20 },
            { name: 'vendor', test: /node_modules[\\/]/, priority: 10 },
          ],
        },
      },
    },
  },
  server: {
    // Reachable from other devices on the same network (http://<this-machine-ip>:5173).
    host: true,
    // Public share links: `cloudflared tunnel --url http://localhost:5173` (trycloudflare.com)
    // or `ssh -R 80:localhost:5173 nokey@localhost.run` (lhr.life), or `ssh -p 443 -R0:localhost:5173 a.pinggy.io`.
    allowedHosts: ['.trycloudflare.com', '.lhr.life', '.pinggy.link', '.pinggy.net', '.pinggy-free.link'],
    // With VITE_API_BASE_URL=/api/v1 the browser calls the dev server, which forwards to the backend,
    // so the app works from any device without CORS or a hard-coded backend address.
    proxy: {
      '/api': 'http://localhost:8000',
      // Uploaded logos are served by the backend too (src/services/api/branding.service.ts).
      '/uploads': 'http://localhost:8000',
    },
  },
});
