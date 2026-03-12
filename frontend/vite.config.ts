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
    allowedHosts: [
      'agente-front-production.up.railway.app', 
      '.up.railway.app' // Isso libera qualquer subdomínio do Railway
    ]
  }
})