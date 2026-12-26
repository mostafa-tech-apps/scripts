import { tanstackStart } from '@tanstack/react-start/plugin/vite';
import viteReact from '@vitejs/plugin-react';
import { nitro } from 'nitro/vite';
import { defineConfig } from 'vite';

export default defineConfig({
  // Serve pre-gzipped assets, as Next.js does by default.
  // swr: keep each response and regenerate it at most once a minute (like ISR).
  plugins: [
    tanstackStart(),
    viteReact(),
    nitro({
      compressPublicAssets: { gzip: true },
      routeRules: {
        '/': { swr: 60 },
        '/products/**': { swr: 60 },
        '/api/products': { swr: 60 },
      },
    }),
  ],
});
