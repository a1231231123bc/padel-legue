import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import path from 'path'

// Where the app is mounted in production:
//   - Vercel (legacy): "/"
//   - VPS via gip-pro.com/app: set VITE_APP_BASE_PATH="/app/"
const BASE_PATH = process.env.VITE_APP_BASE_PATH ?? '/'

export default defineConfig({
  base: BASE_PATH,
  plugins: [react()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
  },
})
