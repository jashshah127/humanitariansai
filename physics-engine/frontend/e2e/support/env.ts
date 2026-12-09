// Shared settings for the E2E suite: ports, paths, test accounts, and the local
// Supabase connection details. Imported by playwright.config.ts, global setup and tests.
import { execSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

export const FRONTEND_DIR = fileURLToPath(new URL("../..", import.meta.url));
export const ENGINE_DIR = path.resolve(FRONTEND_DIR, "..");
export const FIXTURES_DIR = path.join(FRONTEND_DIR, "e2e", "fixtures");
const AUTH_DIR = path.join(FRONTEND_DIR, "e2e", ".auth");

// Not 8000/5173, so a dev server you already have running is never reused by mistake.
export const API_PORT = 8010;
export const WEB_PORT = 5180;
export const API_ORIGIN = `http://127.0.0.1:${API_PORT}`;
export const BASE_URL = `http://127.0.0.1:${WEB_PORT}`;

/** Saved sign-ins, written by auth.setup.ts. */
export const STATE = {
  user: path.join(AUTH_DIR, "user.json"),
  admin: path.join(AUTH_DIR, "admin.json"),
};
export const SEED_FILE = path.join(AUTH_DIR, "seed.json");

/**
 * Test accounts, recreated by global-setup.ts on every run (local Supabase only).
 * `auth` is only for auth.spec.ts: signing out ends EVERY session of that account,
 * so it must not be one whose saved sign-in other tests reuse.
 */
const PASSWORD = "e2e-Password-123";
export const USERS = {
  user: { email: "e2e-user@example.test", password: PASSWORD },
  admin: { email: "e2e-admin@example.test", password: PASSWORD },
  auth: { email: "e2e-auth@example.test", password: PASSWORD },
  reset: { email: "e2e-reset@example.test", password: PASSWORD },
  // Only the sign-out test uses this: signing out ends every session of the account.
  signout: { email: "e2e-signout@example.test", password: PASSWORD },
};
/** Every test account's email starts with this, so global setup can clean them all up. */
export const TEST_EMAIL_PREFIX = "e2e-";

export interface SupabaseEnv {
  url: string;
  publishableKey: string;
  secretKey: string;
}

/**
 * Reads the LOCAL Supabase's URL and keys from `supabase status`. Throws if Supabase isn't
 * running, or if the URL isn't on this machine: global setup deletes users and rows, so it
 * must never be pointed at the hosted project.
 *
 * The result is cached in process.env, so Playwright's worker processes don't run it again.
 */
export function supabaseEnv(): SupabaseEnv {
  if (!process.env.E2E_SUPABASE_URL) {
    const cmd = process.env.E2E_SUPABASE_CMD ?? "npx supabase@2.121.0";
    let raw: string;
    try {
      raw = execSync(`${cmd} status -o json`, {
        cwd: ENGINE_DIR,
        encoding: "utf8",
        stdio: ["ignore", "pipe", "pipe"],
      });
    } catch {
      throw new Error(
        "Local Supabase isn't running. Start it first, from physics-engine/:\n" +
          "  npx supabase@2.121.0 start",
      );
    }
    const s = JSON.parse(raw.slice(raw.indexOf("{"))) as Record<string, string | undefined>;
    process.env.E2E_SUPABASE_URL = s.API_URL ?? "";
    process.env.E2E_SUPABASE_PUBLISHABLE_KEY = s.PUBLISHABLE_KEY ?? s.ANON_KEY ?? "";
    process.env.E2E_SUPABASE_SECRET_KEY = s.SECRET_KEY ?? s.SERVICE_ROLE_KEY ?? "";
  }
  const env = {
    url: process.env.E2E_SUPABASE_URL ?? "",
    publishableKey: process.env.E2E_SUPABASE_PUBLISHABLE_KEY ?? "",
    secretKey: process.env.E2E_SUPABASE_SECRET_KEY ?? "",
  };
  const host = env.url ? new URL(env.url).hostname : "";
  if (host !== "127.0.0.1" && host !== "localhost") {
    throw new Error(`E2E tests only run against a local Supabase. Got: "${env.url}"`);
  }
  if (!env.publishableKey || !env.secretKey) {
    throw new Error("Couldn't read the local Supabase keys from `supabase status`.");
  }
  return env;
}
