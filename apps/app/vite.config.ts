import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Dev proxy: browser talks to Vite (same origin), Vite forwards /api to the
// FastAPI backend — so no CORS dance during local "потыкать".
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5174,
    proxy: {
      '/api': { target: 'http://localhost:8000', changeOrigin: true },
    },
  },
})
