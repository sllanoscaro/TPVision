/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// En Docker el backend se alcanza como http://backend:8000 (ver compose.yaml).
const backendUrl = process.env.BACKEND_URL ?? 'http://localhost:8000'

// changeOrigin queda en false: Django recibe Host "localhost:5173" y arma la
// URI de retorno de Google sobre el mismo origen que usa el navegador.
const toBackend = { target: backendUrl, changeOrigin: false }

export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': toBackend,
      '/_allauth': toBackend,
      '/accounts': toBackend,
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    css: { modules: { classNameStrategy: 'non-scoped' } },
    restoreMocks: true,
    unstubGlobals: true,
  },
})
