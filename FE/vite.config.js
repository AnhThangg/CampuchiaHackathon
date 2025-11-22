import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    host: "0.0.0.0",
    port: 5173,
    proxy: {
      // Chỉ proxy cho API kiểm tra lừa đảo
      "/api/chat": {
        target: "http://172.20.10.5:8000",
        changeOrigin: true,
      },
    },
  },
})