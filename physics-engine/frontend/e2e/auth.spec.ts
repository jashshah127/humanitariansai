import { expect, test } from "@playwright/test";
import { USERS } from "./support/env.ts";
import { expectNoA11yViolations, signIn } from "./support/helpers.ts";

// Uses USERS.auth, never USERS.user: signing out ends every session of the account,
// which would break the saved sign-in the other spec files reuse.
const account = USERS.auth;

test("@smoke a signed-out visitor is sent to the sign-in page", async ({ page }) => {
  await page.goto("/app");
  await expect(page).toHaveURL(/\/login/);
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await expectNoA11yViolations(page);
});

test("a wrong password shows a clear error", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email").fill(account.email);
  await page.getByLabel("Password", { exact: true }).fill("not-the-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("alert")).toHaveText("That email and password don't match.");
  await expect(page).toHaveURL(/\/login/);
});

test("@smoke sign in, then sign out", async ({ page }) => {
  await signIn(page, USERS.signout);
  await expect(page.getByText(USERS.signout.email)).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  // Signing out leaves the app (currently for the landing page at "/").
  await expect(page).not.toHaveURL(/\/app/);
  await expect(page.getByRole("button", { name: "Sign out" })).toHaveCount(0);

  // The session is really gone, not just hidden.
  await page.goto("/app");
  await expect(page).toHaveURL(/\/login/);
});

test("after signing in, the visitor lands on the page they asked for", async ({ page }) => {
  await page.goto("/app/history");
  await expect(page).toHaveURL(/\/login/);
  await page.getByLabel("Email").fill(account.email);
  await page.getByLabel("Password", { exact: true }).fill(account.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL(/\/app\/history$/);
});

test("sign up creates an account and opens the workspace", async ({ page }) => {
  const email = `e2e-signup-${Date.now()}@example.test`;
  await page.goto("/signup");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(account.password);
  await page.getByLabel("Confirm password").fill(account.password);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/app$/);
  await expect(page.getByText(email)).toBeVisible();
});

test("sign up refuses two different passwords", async ({ page }) => {
  await page.goto("/signup");
  await page.getByLabel("Email").fill(`e2e-mismatch-${Date.now()}@example.test`);
  await page.getByLabel("Password", { exact: true }).fill(account.password);
  await page.getByLabel("Confirm password").fill(account.password + "x");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("alert")).toHaveText("The two passwords don't match.");
});
