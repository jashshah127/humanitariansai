import { expect, test } from "@playwright/test";
import { STATE } from "./support/env.ts";
import { PROBLEMS, resultRegion, submitProblem } from "./support/helpers.ts";

// Battery cases that can't be forced on the live app (method "mocked" in cases.json).
test.use({ storageState: STATE.user });

test("F001 engine error, then retry, keeps the problem text", async ({ page }) => {
  await page.goto("/app");
  await page.route("**/solve", (route) =>
    route.request().method() === "POST"
      ? route.fulfill({
          status: 503,
          json: {
            error:
              "The engine couldn't finish this problem. This is usually temporary; try again in a minute.",
          },
        })
      : route.fallback(),
  );
  await submitProblem(page, PROBLEMS.kinematics);
  await expect(page.getByRole("alert")).toContainText(
    "The engine couldn't finish this problem. This is usually temporary; try again in a minute.",
  );
  await expect(page.getByLabel("Your problem")).toHaveValue(PROBLEMS.kinematics);

  // The engine is back: the retry reaches the real server.
  await page.unroute("**/solve");
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(resultRegion(page).locator('article[data-state="verified"]')).toBeVisible();
});

test("F003 rate limit counts down before Try again works", async ({ page }) => {
  await page.goto("/app");
  await page.route("**/solve", (route) =>
    route.fulfill({
      status: 429,
      headers: { "Retry-After": "3" },
      json: { error: "rate limit exceeded", retry_after_seconds: 3 },
    }),
  );
  await submitProblem(page, PROBLEMS.kinematics);
  const alert = page.getByRole("alert");
  await expect(alert).toContainText("Too many requests right now.");
  await expect(alert).toContainText(/try again in \d seconds/);
  const retry = page.getByRole("button", { name: "Try again" });
  await expect(retry).toBeDisabled();
  await expect(retry).toBeEnabled({ timeout: 6000 });
});

test("F004 a request that hangs ends with a timeout message", async ({ page }) => {
  // Fake clock: the app's 5 s "slow" notice and 90 s timeout run without real waiting.
  await page.clock.install();
  await page.goto("/app");
  await page.route("**/solve", () => {
    /* never answer */
  });
  await submitProblem(page, PROBLEMS.kinematics);

  await page.clock.fastForward("00:06");
  await expect(
    page.getByText("Still working. The server may be starting up, which can take up to a minute."),
  ).toBeVisible();

  await page.clock.fastForward("01:30");
  await expect(page.getByRole("alert")).toContainText(
    "The engine took too long to answer. Try again in a minute.",
  );
  await expect(page.getByLabel("Your problem")).toHaveValue(PROBLEMS.kinematics);
});

test("F009 a double-click on Solve gives exactly one result", async ({ page }) => {
  await page.goto("/app");
  await page.getByLabel("Your problem").fill(PROBLEMS.kinematics);
  await page.getByRole("button", { name: "Solve", exact: true }).dblclick();
  const result = resultRegion(page);
  await expect(result.locator('article[data-state="verified"]')).toHaveCount(1);
  await expect(page.getByRole("alert")).toHaveCount(0);
});
