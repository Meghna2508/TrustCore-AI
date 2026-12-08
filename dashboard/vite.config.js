import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// strictPort: the API only allows the dashboard origin on port 5173 (CORS),
// so fail loudly instead of silently moving to another port.
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, strictPort: true },
  preview: { port: 5173, strictPort: true },
})
