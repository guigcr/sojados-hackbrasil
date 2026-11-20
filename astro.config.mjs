import { defineConfig } from 'astro/config';
import tailwindcss from '@tailwindcss/vite';
import { marketApiPlugin } from './server/market-api.mjs';

export default defineConfig({
  output: 'static',
  vite: {
    plugins: [tailwindcss(), marketApiPlugin()],
  },
});
