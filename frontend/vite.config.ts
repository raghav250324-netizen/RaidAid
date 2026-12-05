import path from "node:path"
import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"
import { deployedHeaders } from "./securityHeaders.ts"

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
  // The built app is served with the deployed security headers (CSP included), so the smoke test checks them.
  // Only the preview server: the dev server injects inline scripts for hot reload, which the CSP would block.
  preview: { headers: deployedHeaders() },
})
