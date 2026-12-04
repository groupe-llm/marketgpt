import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    // En dev, /api/* est redirigé vers le backend FastAPI (pas de souci de CORS).
    proxy: { '/api': 'http://localhost:8000' },
  },
})
