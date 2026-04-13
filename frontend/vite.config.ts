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
      manifest: false, // 使用 public 目录下的 manifest.json
      strategies: ['injectManifest'],
      srcDir: 'public',
      filename: 'service-worker.js',
      injectRegister: 'auto',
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
    setupFiles: ['src/test/setup.ts'],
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
        // 优化代码分割策略
        chunkFileNames: 'assets/[name].[hash].js',
        entryFileNames: 'assets/[name].[hash].js',
        assetFileNames: 'assets/[name].[hash].[ext]',
      },
    },
    // 输出到 dist 目录
    outDir: 'dist',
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
        // 进一步优化压缩
        pure_funcs: ['console.log', 'console.warn', 'console.error'],
        passes: 2,
      },
      mangle: {
        toplevel: true,
        eval: true,
      },
      output: {
        beautify: false,
        comments: false,
      },
    },
    // 优化静态资源
    assetsInlineLimit: 4096, // 4KB 以下的资源内联
    // 启用动态导入
    dynamicImportVars: true,
  },
  // 启用预加载
  optimizeDeps: {
    include: ['vue', 'vue-router', 'pinia', 'vant', 'axios'],
    // 强制预构建
    force: true,
  },
})
