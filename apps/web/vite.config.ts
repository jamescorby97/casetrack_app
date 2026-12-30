/// <reference types="vitest/config" />
import { fileURLToPath } from "node:url";

import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    // "@/components/ui/button" means src/components/ui/button (shadcn/ui's convention).
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
  build: {
    // The pipeline's file is mostly AG Grid (~840 kB before compression) and
    // only loads on that page. Warn if any file grows past it.
    chunkSizeWarningLimit: 900,
  },
  server: {
    port: 5173,
    strictPort: true,
    // The browser only ever talks to this one site. Requests to /api are
    // forwarded to FastAPI, so the session cookie is same-site and no CORS
    // is needed. In Azure, Static Web Apps does the same forwarding.
    proxy: {
      "/api": { target: "http://127.0.0.1:8000", changeOrigin: false },
    },
  },
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.{ts,tsx}"], // e2e/ is Playwright's
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    css: false,
  },
});
