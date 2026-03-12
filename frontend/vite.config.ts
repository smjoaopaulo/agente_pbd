import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 5173,
  },
  preview: {
    host: true,
    port: 5173,
    // Esta é a linha que resolve o erro "Blocked request"
    allowedHosts: ['agente-front-production.up.railway.app', '.up.railway.app']
  }
})