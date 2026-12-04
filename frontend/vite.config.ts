import path from "node:path"
import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

// The UI talks to the backend through /api (prefix stripped) and /ws (websocket), both on port 8000.
// API_TARGET / WS_TARGET only exist so tests can point at another port; the defaults are the normal setup.
const API_TARGET = process.env.API_TARGET ?? "http://localhost:8000";
const WS_TARGET = API_TARGET.replace(/^http/, "ws");
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": path.resolve(import.meta.dirname, "./src") } },
  server: {
    port: 5173,
    proxy: {
      "/api": { target: API_TARGET, rewrite: (p) => p.replace(/^\/api/, "") },
      "/ws": { target: WS_TARGET, ws: true },
    },
  },
})
