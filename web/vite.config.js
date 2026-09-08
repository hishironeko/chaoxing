import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// 与 app.py 的 resolve_port 保持一致：CHAOXING_PORT → PORT → 5000
const backendPort = process.env.CHAOXING_PORT || process.env.PORT || 5000

export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    proxy: {
      '/api': {
        target: `http://localhost:${backendPort}`,
        changeOrigin: true
      }
    }
  }
})
