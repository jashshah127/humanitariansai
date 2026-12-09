import { fileURLToPath, URL } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";
import { configDefaults } from "vitest/config";

// Dev: Vite on :5173 forwards API calls to server.py on :8000, so the browser
// sees one origin and no CORS preflight happens. Prod: server.py serves dist/.
// E2E_API_ORIGIN: the E2E suite runs its own server.py on another port (playwright.config.ts).
const api = process.env.E2E_API_ORIGIN ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
  server: {
    proxy: {
      "/solve": api,
      "/parse": api,
      "/grade": api,
      "/health": api,
      "/cards": api,
      "/stats": api,
      "/me": api,
    },
  },
  // Do NOT change outDir: engine/static_files.py serves exactly frontend/dist.
  build: { outDir: "dist", emptyOutDir: true },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    css: false,
    // e2e/ is Playwright's (npm run e2e), not Vitest's.
    exclude: [...configDefaults.exclude, "e2e/**"],
    // Tests never talk to a real Supabase project, whatever frontend/.env.local says.
    // Blank settings mean no Supabase client, so nothing can reach the network by accident.
    env: {
      VITE_SUPABASE_URL: "",
      VITE_SUPABASE_PUBLISHABLE_KEY: "",
      VITE_HISTORY_SOURCE: "",
    },
  },
});
