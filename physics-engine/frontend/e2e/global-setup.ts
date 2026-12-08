// Runs once before the suite. Resets the LOCAL Supabase to a known state:
// recreates the test accounts, makes one an admin, clears guest counts, and seeds
// the problem log with rows the history tests can rely on.
import { mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";
import { SEED_FILE, TEST_EMAIL_PREFIX, USERS, supabaseEnv } from "./support/env.ts";

const sb = supabaseEnv(); // throws unless Supabase is local

function headers(extra: Record<string, string> = {}): Record<string, string> {
  // New-style keys (sb_secret_...) go in `apikey` only; legacy JWT keys also need Authorization.
  const auth: Record<string, string> = sb.secretKey.startsWith("sb_")
    ? { apikey: sb.secretKey }
    : { apikey: sb.secretKey, Authorization: `Bearer ${sb.secretKey}` };
  return { ...auth, "Content-Type": "application/json", ...extra };
}

async function call<T>(method: string, route: string, body?: unknown, extra = {}): Promise<T> {
  const res = await fetch(sb.url + route, {
    method,
    headers: headers(extra),
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    throw new Error(`${method} ${route} failed: ${res.status} ${await res.text()}`);
  }
  const text = await res.text();
  return (text ? JSON.parse(text) : null) as T;
}

interface AuthUser {
  id: string;
  email?: string | null;
  is_anonymous?: boolean;
}

async function deleteOldTestUsers() {
  const { users } = await call<{ users: AuthUser[] }>("GET", "/auth/v1/admin/users?per_page=1000");
  const old = users.filter((u) => u.is_anonymous || u.email?.startsWith(TEST_EMAIL_PREFIX));
  for (const u of old) await call("DELETE", `/auth/v1/admin/users/${u.id}`);
}

async function createUser(email: string, password: string): Promise<string> {
  const user = await call<AuthUser>("POST", "/auth/v1/admin/users", {
    email,
    password,
    email_confirm: true,
  });
  return user.id;
}

const minimal = { Prefer: "return=minimal" };

export default async function globalSetup() {
  await deleteOldTestUsers();
  await createUser(USERS.user.email, USERS.user.password);
  await createUser(USERS.auth.email, USERS.auth.password);
  await createUser(USERS.signout.email, USERS.signout.password);
  await createUser(USERS.reset.email, USERS.reset.password);
  const adminId = await createUser(USERS.admin.email, USERS.admin.password);
  // The service key bypasses RLS, so this is the operator "bootstrap" step.
  await call("PATCH", `/rest/v1/profiles?id=eq.${adminId}`, { role: "admin" }, minimal);

  // Guests share one daily total; clear it so earlier runs can't use it up.
  await call("DELETE", "/rest/v1/guest_daily_usage?day=not.is.null", undefined, minimal);

  // Problem log: start empty, then add known rows for the history tests.
  await call("DELETE", "/rest/v1/problems_log?id=not.is.null", undefined, minimal);
  const topics = await call<{ topic: string; subtopic: string }[]>(
    "GET",
    "/rest/v1/topics?select=topic,subtopic&order=topic,subtopic",
  );
  const first = topics[0];
  const other = topics.find((t) => t.topic !== first?.topic);
  if (!first || !other) throw new Error("Expected at least two topics in public.topics.");
  // Every row needs the same keys (one bulk insert), and a topic needs a tag_source
  // (constraint problems_log_tag_source_with_topic).
  const rows = [
    {
      problem_text: "E2E seed: a verified problem",
      verification: "verified",
      tag_source: "engine_card",
      ...first,
    },
    {
      problem_text: "E2E seed: an unverified problem",
      verification: "unverified",
      tag_source: "llm",
      ...other,
    },
    {
      problem_text: "E2E seed: an untagged problem",
      verification: "unverified",
      tag_source: null,
      topic: null,
      subtopic: null,
    },
  ];
  await call("POST", "/rest/v1/problems_log", rows, minimal);

  mkdirSync(path.dirname(SEED_FILE), { recursive: true });
  writeFileSync(SEED_FILE, JSON.stringify({ rows }, null, 2));
}
