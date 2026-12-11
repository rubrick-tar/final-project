import { loadEnv, type Connect, type Plugin } from 'vite'
import { defineConfig } from 'vitest/config'
import vue from '@vitejs/plugin-vue'
import tailwindcss from '@tailwindcss/vite'

const serveLanding: Connect.NextHandleFunction = (request, _res, next) => {
  const req = request as { url?: string }
  if (req.url === '/' || req.url?.startsWith('/?')) req.url = '/landing/index.html'
  next()
}

const landing: Plugin = {
  name: 'landing',
  configureServer: (server) => void server.middlewares.use(serveLanding),
  configurePreviewServer: (server) => void server.middlewares.use(serveLanding),
}

export default defineConfig(({ mode }) => ({
  plugins: [landing, vue(), tailwindcss()],
  test: {
    environment: 'jsdom',
  },
  server: {
    host: '0.0.0.0',
    port: 5173,
    proxy: {
      '/api': loadEnv(mode, '.', 'VITE_').VITE_PROXY_TARGET ?? 'http://localhost:8000',
    },
  },
}))
