// Every screen worth checking, and how to reach it. Shared by visual.spec.ts (screenshots)
// and layout.spec.ts (automatic design checks), so both always cover the same screens.
//
// Engine replies are mocked from e2e/fixtures/, so a screen looks the same on every run.
// Admin pages read the rows global-setup.ts seeds into local Supabase.
import { expect } from "@playwright/test";
import type { Page } from "@playwright/test";
import { STATE } from "./env.ts";
import { PROBLEMS, fixture, mockApi, resultRegion, submitProblem } from "./helpers.ts";

export const VIEWPORTS = {
  desktop: { width: 1280, height: 800 },
  phone: { width: 390, height: 844 },
} as const;

export interface Screen {
  name: string;
  /** Saved sign-in to start from; none = signed out. */
  as?: "user" | "admin";
  /** Errors this screen causes on purpose (a mocked 500, say), so the console check allows them. */
  expectedConsole?: RegExp;
  /** false: the page shows live data (dates, counts from other tests), so no saved screenshot. */
  screenshot?: false;
  open: (page: Page) => Promise<void>;
}

export const storageFor = (s: Screen) => (s.as ? STATE[s.as] : undefined);

/** More than one principle fits: candidates, each with its condition. */
export const NEEDS_REVIEW = {
  ...fixture("solve_verified"),
  verification: "needs_review",
  badge: "Needs review - more than one principle applies",
  answer: null,
  card_id: null,
  candidates: [
    {
      principle: "Constant-acceleration kinematics (1D)",
      applies_when: "the acceleration stays the same the whole time",
      answer: { v: 30, s: 180 },
      units: { v: "m/s", s: "m" },
    },
    {
      principle: "Free fall",
      applies_when: "the only force is gravity",
      answer: { v: 58.8, s: 176.4 },
      units: { v: "m/s", s: "m" },
    },
  ],
};

async function workspace(page: Page) {
  await page.goto("/app");
  await expect(page.getByLabel("Your problem")).toBeVisible();
}

async function gradeForm(page: Page) {
  await workspace(page);
  await mockApi(page, "/parse", { fixture: "parse_atwood" });
  await submitProblem(page, PROBLEMS.atwood, "Grade");
  await expect(page.getByLabel("Linear acceleration (a)")).toBeVisible();
}

const resultIs = (page: Page, state: string) =>
  expect(resultRegion(page).locator(`article[data-state="${state}"]`)).toBeVisible();

export const SCREENS: Screen[] = [
  // ---- signed out
  { name: "landing", open: (p) => p.goto("/").then(() => {}) },
  { name: "help", open: (p) => p.goto("/help").then(() => {}) },
  { name: "login", open: (p) => p.goto("/login").then(() => {}) },
  { name: "signup", open: (p) => p.goto("/signup").then(() => {}) },
  { name: "reset-password", open: (p) => p.goto("/reset-password").then(() => {}) },
  { name: "not-found", open: (p) => p.goto("/no-such-page").then(() => {}) },

  // ---- workspace, signed in as a regular user
  { name: "workspace-empty", as: "user", open: workspace },
  // Admins see two more buttons (Dashboard, Problem logs), so the header is fullest here.
  { name: "workspace-admin", as: "admin", open: workspace },
  {
    name: "answer-verified",
    as: "user",
    open: async (p) => {
      await workspace(p);
      await mockApi(p, "/solve", { fixture: "solve_verified" });
      await submitProblem(p, PROBLEMS.kinematics);
      await resultIs(p, "verified");
    },
  },
  {
    name: "answer-needs-review",
    as: "user",
    open: async (p) => {
      await workspace(p);
      await mockApi(p, "/solve", { status: 200, body: NEEDS_REVIEW });
      await submitProblem(p, PROBLEMS.kinematics);
      await resultIs(p, "needs_review");
    },
  },
  {
    name: "answer-unverified",
    as: "user",
    open: async (p) => {
      await workspace(p);
      await mockApi(p, "/solve", { fixture: "solve_unverified" });
      await submitProblem(p, PROBLEMS.outOfScope);
      await resultIs(p, "unverified");
    },
  },
  {
    name: "feedback-reasons",
    as: "user",
    open: async (p) => {
      await workspace(p);
      await mockApi(p, "/solve", { fixture: "solve_verified" });
      await submitProblem(p, PROBLEMS.kinematics);
      await resultRegion(p).getByRole("button", { name: "No", exact: true }).click();
      await expect(resultRegion(p).getByText("What went wrong?")).toBeVisible();
    },
  },
  {
    name: "hints",
    as: "user",
    open: async (p) => {
      await workspace(p);
      await mockApi(p, "/solve", { fixture: "tutor_verified" });
      await submitProblem(p, PROBLEMS.atwood, "Hints");
      await expect(resultRegion(p).getByText(/^1 of \d+ shown$/)).toBeVisible();
    },
  },
  { name: "grade-form", as: "user", open: gradeForm },
  {
    name: "grade-wrong",
    as: "user",
    open: async (p) => {
      await gradeForm(p);
      await mockApi(p, "/grade", { fixture: "grade_wrong" });
      await p.getByLabel("Linear acceleration (a)").fill("3");
      await p.getByLabel("Tension in the string (T)").fill("47.04");
      await p.getByRole("button", { name: "Check my answers" }).click();
      await expect(resultRegion(p).getByRole("heading", { name: "Not correct yet" })).toBeVisible();
    },
  },
  {
    name: "error-rate-limit",
    as: "user",
    expectedConsole: /status of 429/,
    open: async (p) => {
      // Frozen clock: the "try again in N seconds" countdown can't move between runs.
      await p.clock.install();
      await workspace(p);
      await mockApi(p, "/solve", {
        status: 429,
        headers: { "Retry-After": "30" },
        body: { error: "rate limit exceeded", retry_after_seconds: 30 },
      });
      await submitProblem(p, PROBLEMS.kinematics);
      await expect(p.getByRole("alert")).toContainText("Too many requests right now.");
    },
  },
  {
    name: "error-server",
    as: "user",
    expectedConsole: /status of 500/,
    open: async (p) => {
      await workspace(p);
      await mockApi(p, "/solve", { status: 500, body: { error: "internal" } });
      await submitProblem(p, PROBLEMS.kinematics);
      await expect(p.getByRole("alert")).toBeVisible();
    },
  },

  // ---- admin pages (rows seeded by global-setup.ts)
  {
    name: "problem-logs",
    as: "admin",
    screenshot: false,
    open: async (p) => {
      await p.goto("/app/history");
      await expect(p.getByRole("heading", { name: "Problem logs", level: 1 })).toBeVisible();
    },
  },
  {
    name: "problem-detail",
    as: "admin",
    screenshot: false,
    open: async (p) => {
      await p.goto("/app/history");
      await p.getByLabel("Search").fill("E2E seed");
      await p
        .getByRole("link", { name: /^E2E seed/ })
        .first()
        .click();
      await expect(p.getByRole("heading", { level: 1 })).toBeVisible();
    },
  },
  {
    name: "dashboard",
    as: "admin",
    screenshot: false,
    open: async (p) => {
      await p.goto("/app/admin");
      await expect(p.getByRole("heading", { name: "Dashboard", level: 1 })).toBeVisible();
      await expect(p.getByText("Problems asked")).toBeVisible();
    },
  },
];
