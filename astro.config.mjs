import { defineConfig } from 'astro/config';
import tailwindcss from '@tailwindcss/vite';
import { marketApiPlugin } from './server/market-api.mjs';

export default defineConfig({
  output: 'static',
  vite: {
    plugins: [tailwindcss(), marketApiPlugin()],
    server: {
      watch: {
        ignored: ['**/soja_rag/.venv/**', '**/soja_rag/data/**', '**/soja_rag/.cache/**', '**/soja_rag/**/__pycache__/**', '**/soja_rag/.pytest_cache/**', '**/soja_rag/.mypy_cache/**'],
      },
    },
  },
});
