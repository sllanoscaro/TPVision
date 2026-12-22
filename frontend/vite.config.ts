/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// En Docker el backend se alcanza como http://backend:8000 (ver compose.yaml).
const backendUrl = process.env.BACKEND_URL ?? 'http://localhost:8000'

// changeOrigin queda en false: Django recibe Host "localhost:5173" y arma la
// URI de retorno de Google sobre el mismo origen que usa el navegador.
const toBackend = { target: backendUrl, changeOrigin: false }

// Host del acceso remoto por HTTPS (ver README, "Acceso remoto"). Vite
// rechaza cualquier Host que no sea localhost o una IP si no está en la lista.
const remoteHost = process.env.REMOTE_HOST?.trim()

export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 5173,
    strictPort: true,
    allowedHosts: remoteHost ? [remoteHost] : [],
    proxy: {
      '/api': toBackend,
      '/_allauth': toBackend,
      '/accounts': toBackend,
      // Webhook de WhatsApp, para la prueba con el número de prueba de Meta
      // a través de Tailscale Funnel (ver README, "Avisos por WhatsApp").
      '/webhooks': toBackend,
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
