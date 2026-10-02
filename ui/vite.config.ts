import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Build output goes inside the Python package so `cascade serve` ships the UI (docs/09 §2).
export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: { outDir: '../src/certcascade/server/static', emptyOutDir: true },
  server: {
    proxy: {
      '/v1': 'http://127.0.0.1:8787',
      '/cascade': 'http://127.0.0.1:8787',
    },
  },
})
