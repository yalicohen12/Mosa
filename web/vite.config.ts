/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  server: { proxy: { '/api': 'http://localhost:8000' } },
  build: { chunkSizeWarningLimit: 650 }, // echarts chunk (~620 kB min, lazy) is the known exception, issue #76
  test: { environment: 'jsdom' },
})
