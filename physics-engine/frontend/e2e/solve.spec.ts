import { expect, test } from "@playwright/test";
import { STATE } from "./support/env.ts";
import {
  PROBLEMS,
  expectNoA11yViolations,
  mockApi,
  resultRegion,
  submitProblem,
} from "./support/helpers.ts";

test.use({ storageState: STATE.user });

test.beforeEach(async ({ page }) => {
  await page.goto("/app");
});

test.describe("mocked API", () => {
  test("@smoke a verified answer shows its values", async ({ page }) => {
    await mockApi(page, "/solve", { fixture: "solve_verified" });
    const request = page.waitForRequest("**/solve");
    await submitProblem(page, PROBLEMS.kinematics);

    // The page sends what the API contract asks for.
    const body = (await request).postDataJSON() as Record<string, unknown>;
    expect(body).toMatchObject({ query: PROBLEMS.kinematics, render: "solve" });
    expect(typeof body.session_id).toBe("string");

    const result = resultRegion(page);
    await expect(result.locator('article[data-state="verified"]')).toBeVisible();
    // Each value with its unit: a bare number is an incomplete physics answer.
    const answer = result.getByRole("list", { name: "Answer" });
    await expect(answer).toContainText("v = 30 m/s");
    await expect(answer).toContainText("s = 180 m");
    await expectNoA11yViolations(page);
  });

  test("an unverified answer is labelled as unverified", async ({ page }) => {
    await mockApi(page, "/solve", { fixture: "solve_unverified" });
    await submitProblem(page, PROBLEMS.outOfScope);
    const result = resultRegion(page);
    await expect(result.locator('article[data-state="unverified"]')).toBeVisible();
    await expect(result.locator('article[data-state="verified"]')).toHaveCount(0);
  });

  test("a rate-limited request says when to try again", async ({ page }) => {
    await mockApi(page, "/solve", {
      status: 429,
      headers: { "Retry-After": "30" },
      body: { error: "rate limit exceeded", retry_after_seconds: 30 },
    });
    await submitProblem(page, PROBLEMS.kinematics);
    const alert = page.getByRole("alert");
    await expect(alert).toContainText("Too many requests right now.");
    await expect(alert).toContainText(/try again in \d+ seconds/);
  });

  test("a network failure says the server can't be reached", async ({ page }) => {
    await page.route("**/solve", (route) => route.abort("failed"));
    await submitProblem(page, PROBLEMS.kinematics);
    await expect(page.getByRole("alert")).toContainText("Can't reach the server");
  });

  test("a problem over the length limit can't be sent", async ({ page }) => {
    await page.getByLabel("Your problem").fill("x".repeat(1501));
    await expect(page.getByRole("button", { name: "Solve", exact: true })).toBeDisabled();
  });
});

test.describe("full stack", () => {
  // Real server.py and real engine; only the LLM parse is canned (E2E_FAKE_PARSE).
  test("the real engine solves a golden-set problem", async ({ page }) => {
    await submitProblem(page, PROBLEMS.kinematics);
    const result = resultRegion(page);
    await expect(result.locator('article[data-state="verified"]')).toBeVisible();
    // Each value with its unit: a bare number is an incomplete physics answer.
    const answer = result.getByRole("list", { name: "Answer" });
    await expect(answer).toContainText("v = 30 m/s");
    await expect(answer).toContainText("s = 180 m");
  });
});
