import { expect, test } from "@playwright/test";
import { PROBLEMS, resultRegion, submitProblem } from "./support/helpers.ts";

// Full stack: the guest limit is enforced by server.py and Supabase, so nothing is mocked.
// Each test signs in as a NEW guest. Local Supabase allows 30 guest sign-ins per hour
// per IP (config.toml), which is plenty for a few runs.

test.beforeEach(async ({ page }) => {
  await page.goto("/login");
  await page.getByRole("button", { name: "Continue as a guest" }).click();
  await expect(page).toHaveURL(/\/app$/);
  await expect(page.getByText(/trying the engine as a guest/)).toBeVisible();
});

test("a guest gets 3 problems, then is asked to sign up", async ({ page }) => {
  const banners = [
    "2 guest problems left.",
    "1 guest problem left.",
    "That was your last guest problem.",
  ];
  for (const banner of banners) {
    const reply = page.waitForResponse((r) => r.url().endsWith("/solve"));
    await submitProblem(page, PROBLEMS.kinematics);
    expect((await reply).status()).toBe(200);
    await expect(resultRegion(page).locator('article[data-state="verified"]')).toBeVisible();
    await expect(page.getByText(banner)).toBeVisible();
  }

  // The page stops a 4th try itself...
  await expect(page.getByRole("button", { name: "Solve", exact: true })).toBeDisabled();

  // ...and the server refuses it too. After a reload the page no longer knows the count,
  // so this request really reaches server.py.
  await page.reload();
  const refused = page.waitForResponse((r) => r.url().endsWith("/solve"));
  await submitProblem(page, PROBLEMS.kinematics);
  expect((await refused).status()).toBe(403);
  const limit = page.getByRole("alert");
  await expect(limit).toContainText("used all your guest problems");
  await expect(limit.getByRole("button", { name: "Create an account" })).toBeVisible();
});

test("a guest can't open the problem history", async ({ page }) => {
  await page.goto("/app/history");
  await expect(page.getByRole("heading", { name: "Admins only" })).toBeVisible();
});
