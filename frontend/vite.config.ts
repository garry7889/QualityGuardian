import { fileURLToPath, URL } from 'node:url'
import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  build: {
    rollupOptions: {
      output: {
        // Keep the renderer separate from the chart library and application.
        manualChunks(id) {
          if (id.includes('/node_modules/zrender/')) return 'renderer'
          if (id.includes('/node_modules/echarts/')) return 'charts'
        },
      },
    },
  },
  server: {
    port: 5173,
    fs: {
      // The local sample source imports the fixed Q1 fixtures from ../examples.
      allow: ['..'],
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test/setup.ts'],
    css: false,
  },
})
