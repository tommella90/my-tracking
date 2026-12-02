import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    // src/lib/api.ts calls the backend with relative /api/* paths; forward
    // them to uvicorn (api/main.py) in dev. In production uvicorn serves
    // web/dist and /api from the same origin, so no proxy is needed there.
    proxy: {
      // 127.0.0.1, not localhost: uvicorn binds IPv4 only, and Node may
      // resolve localhost to ::1 first, which would 502 the proxy.
      '/api': 'http://127.0.0.1:8000',
    },
  },
})
