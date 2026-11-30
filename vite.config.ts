import {defineConfig, loadEnv} from 'vite';
import react from '@vitejs/plugin-react';

// Local dev only: the deployed API's CORS allows just the Amplify origin, so `npm run dev`
// can set VITE_API_URL=/api and DEV_API_TARGET=<ApiUrl> to forward calls through Vite.
// Production builds are unaffected (no proxy, VITE_API_URL is the real API URL).
export default defineConfig(({mode}) => {
  const target = loadEnv(mode, process.cwd(), '').DEV_API_TARGET;
  return {
    plugins: [react()],
    define: {global: 'globalThis'},
    server: target
      ? {proxy: {'/api': {target, changeOrigin: true, rewrite: (path) => path.replace(/^\/api/, '')}}}
      : undefined,
  };
});
