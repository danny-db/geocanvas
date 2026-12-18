import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: { port: 5191, proxy: { '/api': 'http://localhost:8791' } },
  build: { outDir: 'dist', sourcemap: true, chunkSizeWarningLimit: 1600 },
})
