import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { resolve } from 'path'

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
  resolve: {
    alias: {
      '@': resolve(__dirname, 'src'),
    },
  },
  build: {
    // 启用代码分割
    rollupOptions: {
      output: {
        manualChunks: {
          // 将第三方库打包为独立的chunk
          vendor: ['vue', 'vue-router', 'pinia'],
          // 将vant组件库打包为独立的chunk
          vant: ['vant'],
          // 将axios打包为独立的chunk
          axios: ['axios'],
        },
        // 启用gzip压缩
        compact: true,
      },
    },
    // 启用CSS提取
    cssCodeSplit: true,
    // 启用sourcemap
    sourcemap: false,
    // 配置缓存
    cacheDir: './node_modules/.vite/cache',
    // 优化资源大小
    minify: 'terser',
    terserOptions: {
      compress: {
        drop_console: true,
        drop_debugger: true,
      },
    },
  },
  // 启用预加载
  optimizeDeps: {
    include: ['vue', 'vue-router', 'pinia', 'vant', 'axios'],
    // 强制预构建
    force: true,
  },
})
