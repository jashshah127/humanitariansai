import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import { expect, test } from "@playwright/test";
import type { Page, Route } from "@playwright/test";
import { FIXTURES_DIR } from "./env.ts";

/** A saved API reply from e2e/fixtures/ (made by make_fixtures.py). */
export function fixture<T = Record<string, unknown>>(name: string): T {
  return JSON.parse(readFileSync(path.join(FIXTURES_DIR, `${name}.json`), "utf8")) as T;
}

/** The problem texts the fixtures and the fake parser were made from. */
export const PROBLEMS = fixture<{ kinematics: string; atwood: string; outOfScope: string }>(
  "problems",
);

export async function signIn(page: Page, user: { email: string; password: string }) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(user.email);
  await page.getByLabel("Password", { exact: true }).fill(user.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL(/\/app/);
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
}

export type ModeLabel = "Answer" | "Hints" | "Grade";
const SUBMIT: Record<ModeLabel, string> = {
  Answer: "Solve",
  Hints: "Get hints",
  Grade: "Enter my answers",
};

/** Types a problem, picks the mode, and presses the submit button. */
export async function submitProblem(page: Page, text: string, mode: ModeLabel = "Answer") {
  await page.getByLabel("Your problem").fill(text);
  // The radio inputs are visually hidden inside their labels, so click the label text.
  const modes = page.getByRole("group", { name: "Show me" });
  await modes.getByText(mode, { exact: true }).click();
  await expect(modes.getByRole("radio", { name: mode })).toBeChecked();
  await page.getByRole("button", { name: SUBMIT[mode], exact: true }).click();
}

export function resultRegion(page: Page) {
  return page.getByRole("region", { name: "Result" });
}

type Reply =
  { fixture: string } | { status: number; body: unknown; headers?: Record<string, string> };

/** Answers one API path from the browser side, so the request never reaches server.py. */
export async function mockApi(page: Page, apiPath: "/solve" | "/parse" | "/grade", reply: Reply) {
  await page.route(`**${apiPath}`, async (route: Route) => {
    if (route.request().method() !== "POST") return route.fallback();
    if ("fixture" in reply) return route.fulfill({ json: fixture(reply.fixture) });
    return route.fulfill({ status: reply.status, headers: reply.headers, json: reply.body });
  });
}

const requireCjs = createRequire(import.meta.url);
const AXE_PATH = requireCjs.resolve("axe-core/axe.min.js");

/**
 * Waits until every CSS animation and transition on the page has finished. A result card
 * fades in from transparent: measured mid-fade, its grey text reads as failing contrast.
 */
export async function waitForAnimations(page: Page) {
  await page.evaluate(() =>
    Promise.all(document.getAnimations().map((a) => a.finished.catch(() => undefined))),
  );
}

/** Fails the test if axe finds WCAG 2 A/AA problems on the page as it is now. */
export async function expectNoA11yViolations(page: Page) {
  // axe reads page structure, so one engine is enough; it also crashed Firefox once.
  if (test.info().project.name !== "chromium") return;
  await waitForAnimations(page);
  await page.addScriptTag({ path: AXE_PATH });
  const violations = await page.evaluate(async () => {
    const axe = (window as unknown as { axe: { run: (o: unknown) => Promise<AxeResult> } }).axe;
    const r = await axe.run({ runOnly: { type: "tag", values: ["wcag2a", "wcag2aa"] } });
    return r.violations.map((v) => `${v.id} (${v.nodes.length}): ${v.help}`);
  });
  expect(violations, "accessibility problems").toEqual([]);
}

interface AxeResult {
  violations: { id: string; help: string; nodes: unknown[] }[];
}
