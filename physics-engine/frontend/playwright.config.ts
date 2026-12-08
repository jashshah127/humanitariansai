import { defineConfig, devices } from "@playwright/test";
import {
  API_ORIGIN,
  API_PORT,
  BASE_URL,
  ENGINE_DIR,
  FIXTURES_DIR,
  FRONTEND_DIR,
  WEB_PORT,
  supabaseEnv,
} from "./e2e/support/env.ts";
import path from "node:path";

const sb = supabaseEnv();
const python = process.env.E2E_PYTHON ?? "python";

export default defineConfig({
  testDir: "./e2e",
  globalSetup: "./e2e/global-setup.ts",
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  workers: process.env.CI ? 2 : undefined,
  reporter: process.env.CI ? [["github"], ["html", { open: "never" }]] : [["list"]],
  use: {
    baseURL: BASE_URL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    { name: "setup", testMatch: /auth\.setup\.ts/ },
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
      dependencies: ["setup"],
    },
    // The other engines run only the main flows (tests tagged @smoke).
    // WebKit is close to Safari but is NOT Safari: check real Safari by hand.
    {
      name: "firefox",
      use: { ...devices["Desktop Firefox"] },
      dependencies: ["setup"],
      grep: /@smoke/,
    },
    {
      name: "webkit",
      use: { ...devices["Desktop Safari"] },
      dependencies: ["setup"],
      grep: /@smoke/,
    },
  ],
  webServer: [
    {
      // The real server.py, with only the LLM parse faked (see E2E_FAKE_PARSE in server.py).
      command: `${python} server.py`,
      cwd: ENGINE_DIR,
      url: `${API_ORIGIN}/health`,
      reuseExistingServer: false,
      timeout: 60_000,
      env: {
        PORT: String(API_PORT),
        E2E_FAKE_PARSE: path.join(FIXTURES_DIR, "canned_parses.json"),
        SUPABASE_URL: sb.url,
        SUPABASE_PUBLISHABLE_KEY: sb.publishableKey,
        SUPABASE_SECRET_KEY: sb.secretKey,
        GUEST_PROBLEM_LIMIT: "3",
        GUEST_DAILY_CAP: "100000",
      },
    },
    {
      // A production build, in dist-e2e/ so the committed dist/ is never overwritten
      // with a build that points at local Supabase.
      command:
        "npx vite build --outDir dist-e2e --emptyOutDir && " +
        `npx vite preview --outDir dist-e2e --host 127.0.0.1 --port ${WEB_PORT} --strictPort`,
      cwd: FRONTEND_DIR,
      url: BASE_URL,
      reuseExistingServer: false,
      timeout: 180_000,
      stdout: "pipe",
      stderr: "pipe",
      env: {
        VITE_SUPABASE_URL: sb.url,
        VITE_SUPABASE_PUBLISHABLE_KEY: sb.publishableKey,
        E2E_API_ORIGIN: API_ORIGIN,
      },
    },
  ],
});
