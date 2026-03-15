import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 开发时 API 代理目标：默认 8000（本机 uvicorn）；用 Docker 时在 frontend/.env 设 VITE_PROXY_TARGET=http://127.0.0.1:80
const proxyTarget = process.env.VITE_PROXY_TARGET || 'http://127.0.0.1:8001'

export default defineConfig({
  plugins: [vue()],
  test: {
    globals: true,
    environment: 'jsdom',
    include: ['src/**/*.{spec,test}.{ts,vue}'],
    env: { VITE_LOGIN_DIRECT_URL: 'http://localhost:8000' },
  },
  server: {
    port: 5173,
    proxy: {
      '/api': { target: proxyTarget, changeOrigin: true },
      '/health': { target: proxyTarget, changeOrigin: true },
      '/uploads': { target: proxyTarget, changeOrigin: true },
      '/ws': { target: proxyTarget, ws: true },
    },
  },
})
