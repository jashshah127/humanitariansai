// Runs the physics cases (P001-P023) of tests/battery/cases.json against the LIVE app,
// in a real browser, and writes a results file in the battery's format.
//
// Run from physics-engine/frontend (it uses the Playwright already installed there):
//
//   $env:BATTERY_EMAIL = "your-test-account@example.com"
//   $env:BATTERY_PASSWORD = "..."
//   node scripts/run-physics.mjs                 # all physics cases
//   node scripts/run-physics.mjs --only P001     # one case (a probe)
//   node scripts/run-physics.mjs --headed        # watch the browser
//
// Rules it follows (tests/battery/README.md):
//  - Expected values come only from cases.json; nothing here is copied from the app.
//  - A case passes only if the badge is Verified AND every expected quantity is shown
//    within its tolerance. Getting an answer is not a pass.
//  - It stops early if the engine keeps failing, so a broken deploy doesn't use up the
//    shared model quota. Cases it didn't reach are recorded as "blocked", with the reason.
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const BATTERY_DIR = path.resolve(HERE, "..", "..", "tests", "battery");
const CASES_FILE = path.join(BATTERY_DIR, "cases.json");

const GAP_MS = 10_000; // server allows 8 solves a minute for everyone; stay under it
const SOLVE_TIMEOUT_MS = 120_000; // a cold Render start can take a minute
const STOP_AFTER_ERRORS = 2; // consecutive engine errors before giving up

const args = process.argv.slice(2);
const only = args.includes("--only") ? args[args.indexOf("--only") + 1].split(",") : null;
const headed = args.includes("--headed");

const email = process.env.BATTERY_EMAIL;
const password = process.env.BATTERY_PASSWORD;
if (!email || !password) {
  console.error("Set BATTERY_EMAIL and BATTERY_PASSWORD (a normal test account, never a guest).");
  process.exit(2);
}

const doc = JSON.parse(readFileSync(CASES_FILE, "utf8"));
const APP = (process.env.BATTERY_APP ?? doc.app).replace(/\/app\/?$/, "");
const cases = doc.cases.filter((c) => c.type === "physics" && (!only || only.includes(c.id)));
if (cases.length === 0) {
  console.error("No physics cases matched.");
  process.exit(2);
}

const today = new Date().toISOString().slice(0, 10);
const shotDir = path.join(BATTERY_DIR, "results", "screenshots", today);
mkdirSync(shotDir, { recursive: true });

/** Does `shown` match `expected` within its relative tolerance? */
export function within(shown, expected, rel) {
  return typeof shown === "number" && Math.abs(shown - expected) <= rel * Math.abs(expected);
}

/**
 * Finds the shown value for one expected quantity. First by name (the engine may add a
 * trailing underscore, e.g. range_), then, if the name differs, by value: any shown number
 * inside the tolerance. The name used is recorded, so a by-value match can be checked.
 */
export function findValue(answer, exp) {
  for (const key of [exp.symbol, `${exp.symbol}_`]) {
    if (key in answer) return { key, value: answer[key], by: "name" };
  }
  for (const [key, value] of Object.entries(answer)) {
    if (within(value, exp.value, exp.relative_tolerance)) return { key, value, by: "value" };
  }
  return null;
}

async function signIn(page) {
  await page.goto(`${APP}/login`);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL(/\/app/, { timeout: SOLVE_TIMEOUT_MS });
  if (await page.getByText("Guest", { exact: true }).count()) {
    throw new Error("Signed in as a guest. Use a normal test account.");
  }
}

async function runCase(page, c) {
  await page.goto(`${APP}/app`);
  await page.getByLabel("Your problem").fill(c.question);
  await page.getByRole("group", { name: "Show me" }).getByText("Answer", { exact: true }).click();

  const replyPromise = page.waitForResponse(
    (r) => r.url().endsWith("/solve") && r.request().method() === "POST",
    { timeout: SOLVE_TIMEOUT_MS },
  );
  const started = Date.now();
  await page.getByRole("button", { name: "Solve", exact: true }).click();

  let reply;
  try {
    reply = await replyPromise;
  } catch {
    return { status: "error", observed: "No /solve reply within 120 s." };
  }
  const ms = Date.now() - started;
  const shot = path.join(shotDir, `${c.id}.png`);
  const evidence = path.relative(BATTERY_DIR, shot).split(path.sep).join("/");

  if (reply.status() !== 200) {
    const alert = page.getByRole("alert");
    await alert
      .first()
      .waitFor({ timeout: 10_000 })
      .catch(() => {});
    await page.screenshot({ path: shot, fullPage: true });
    const text = (await alert.allTextContents()).join(" ").trim();
    return {
      status: "error",
      observed: `HTTP ${reply.status()}: ${text || "(no message)"}`,
      evidence,
      ms,
    };
  }

  const data = await reply.json();
  await page.locator("article[data-state]").first().waitFor({ timeout: 10_000 });
  await page.screenshot({ path: shot, fullPage: true });
  const badge = await page.locator("article[data-state]").first().getAttribute("data-state");
  const answer = data.answer ?? {};

  const values = {};
  const problems = [];
  if (badge !== "verified") problems.push(`badge is ${badge}, not verified`);
  if (!data.answer && data.candidates) problems.push("engine returned several candidates");
  for (const exp of c.expected.values) {
    const hit = findValue(answer, exp);
    if (!hit) {
      problems.push(`${exp.symbol} not shown`);
      continue;
    }
    values[exp.symbol] = hit.by === "name" ? hit.value : `${hit.value} (shown as ${hit.key})`;
    if (!within(hit.value, exp.value, exp.relative_tolerance)) {
      problems.push(
        `${exp.symbol} = ${hit.value}, expected ${exp.value} ± ${exp.relative_tolerance * 100}%`,
      );
    }
  }
  return {
    status: problems.length ? "fail" : "pass",
    observed: { badge, values, route: data.route, explanation: data.explanation },
    evidence,
    ms,
    notes: problems.join("; "),
  };
}

async function appBuild() {
  try {
    const h = await (await fetch(`${APP}/health`)).json();
    return h.commit ?? "unknown (/health has no commit field: change not deployed)";
  } catch (e) {
    return `unknown (/health failed: ${e.message})`;
  }
}

const browser = await chromium.launch({ headless: !headed });
const browserVersion = browser.version();
const page = await (await browser.newContext()).newPage();
const results = [];
let errorsInRow = 0;
let stopReason = null;

try {
  console.log(`App: ${APP}  |  build: ${await appBuild()}`);
  await signIn(page);
  for (const [i, c] of cases.entries()) {
    if (stopReason) {
      results.push({
        case_id: c.id,
        status: "blocked",
        observed: null,
        evidence: null,
        notes: stopReason,
      });
      continue;
    }
    if (i > 0) await page.waitForTimeout(GAP_MS);
    const r = await runCase(page, c);
    results.push({ case_id: c.id, ...r });
    console.log(
      `${c.id}  ${r.status.toUpperCase().padEnd(5)}  ${r.notes || ""}${r.status === "error" ? r.observed : ""}`,
    );
    errorsInRow = r.status === "error" ? errorsInRow + 1 : 0;
    if (errorsInRow >= STOP_AFTER_ERRORS) {
      stopReason = `Stopped after ${STOP_AFTER_ERRORS} engine errors in a row, to save the model quota.`;
    }
  }
} finally {
  await browser.close();
}

const counts = { pass: 0, fail: 0, error: 0, blocked: 0, not_run: 0 };
for (const r of results) counts[r.status] += 1;
const out = {
  schema_version: 1,
  test_version: doc.test_version,
  run_date: today,
  app: `${APP}/app`,
  app_build: await appBuild(),
  method: "playwright",
  runner: "frontend/scripts/run-physics.mjs",
  browser: `Chromium ${browserVersion}`,
  account: "user",
  scope: only ? `physics cases ${only.join(", ")}` : "all physics cases",
  counts,
  results,
};
const file = path.join(
  BATTERY_DIR,
  "results",
  `${today}-physics${only ? "-" + only.join("-") : ""}.json`,
);
writeFileSync(file, JSON.stringify(out, null, 2) + "\n");
console.log(`\n${JSON.stringify(counts)}\nWrote ${path.relative(process.cwd(), file)}`);
