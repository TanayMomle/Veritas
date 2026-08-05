import path from "node:path";

import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// The dashboard is served from the same origin as the API in production, so
// every request is relative and there is no base URL to configure. In
// development Vite proxies `/api` to the Python process instead, which keeps the
// browser on one origin there too - no CORS header is needed for the common
// case, and `VERITAS_API_ORIGINS` exists only for a deployment that splits them.
export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: { "@": path.resolve(import.meta.dirname, "src") },
  },
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: process.env.VERITAS_API_URL ?? "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    css: false,
  },
});
