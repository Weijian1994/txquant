import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { VitePWA } from 'vite-plugin-pwa'
import { resolve } from 'path'

// 开发时 API 代理目标：默认 8000（本机 uvicorn）；用 Docker 时在 frontend/.env 设 VITE_PROXY_TARGET=http://127.0.0.1:80
const proxyTarget = process.env.VITE_PROXY_TARGET || 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [
    vue(),
    VitePWA({
      registerType: 'autoUpdate',
      includeAssets: ['favicon.ico', 'favicon.png', 'favicon.svg'],
      manifest: {
        name: '天行量化',
        short_name: 'TxQuant',
        description: '为个人投资者设计的量化交易系统',
        theme_color: '#2563eb',
        display: 'standalone',
        start_url: '/',
        scope: '/',
        background_color: '#ffffff',
        icons: [
          {
            src: 'favicon.ico',
            sizes: '48x48 72x72 96x96 128x128 256x256 512x512',
            type: 'image/x-icon',
            purpose: 'any'
          },
          {
            src: 'favicon.png',
            sizes: '192x192',
            type: 'image/png',
            purpose: 'any'
          },
          {
            src: 'favicon.png',
            sizes: '512x512',
            type: 'image/png',
            purpose: 'any'
          },
          {
            src: 'favicon.svg',
            sizes: '512x512',
            type: 'image/svg+xml',
            purpose: 'any maskable'
          }
        ]
      },
      workbox: {
        globPatterns: ['**/*.{js,css,html,ico,png,svg}'],
        cleanupOutdatedCaches: true,
        maximumFileSizeToCacheInBytes: 5 * 1024 * 1024, // 5 MB，足够容纳favicon.png
        runtimeCaching: [
          {
            urlPattern: /^\/api\//,
            handler: 'NetworkFirst',
            options: {
              cacheName: 'api-cache',
              expiration: {
                maxEntries: 50,
                maxAgeSeconds: 60 * 60 * 24 // 24小时
              },
              networkTimeoutSeconds: 3
            }
          }
        ]
      }
    })
  ],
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
    // 输出到 backend/static 目录
    outDir: '../backend/static',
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
