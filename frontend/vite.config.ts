import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// 前後端分離：前端 5173，後端 FastAPI 8010；開發時 /api 轉給後端
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { '/api': 'http://127.0.0.1:8010' } },
})
