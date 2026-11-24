import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Portas nao predefinidas para nao colidir com outros projetos locais.
// /api e reencaminhado para a API FastAPI local. Alterar com PROMPTOPS_API_URL.
const apiTarget = process.env.PROMPTOPS_API_URL || 'http://127.0.0.1:18080';

export default defineConfig({
  plugins: [react()],
  server: {
    port: 15273,
    strictPort: true,
    proxy: {
      '/api': {
        target: apiTarget,
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
    },
  },
});
