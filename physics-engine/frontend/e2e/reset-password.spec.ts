import { expect, test } from "@playwright/test";
import { USERS, supabaseEnv } from "./support/env.ts";
import { signIn } from "./support/helpers.ts";

// USERS.reset exists only for this file: the full-flow test changes its password.
// global-setup.ts recreates it with the original password on every run.
const account = USERS.reset;
const NEW_PASSWORD = "e2e-New-Password-456";

/**
 * A real recovery link for `email`, made by local Supabase's admin API (so no email is
 * sent: local Supabase allows only 2 emails an hour). Following it runs the real
 * verify step; we keep the tokens it returns and open our own reset page with them.
 */
async function recoveryHash(email: string): Promise<string> {
  const sb = supabaseEnv();
  const auth: Record<string, string> = sb.secretKey.startsWith("sb_")
    ? { apikey: sb.secretKey }
    : { apikey: sb.secretKey, Authorization: `Bearer ${sb.secretKey}` };
  const res = await fetch(`${sb.url}/auth/v1/admin/generate_link`, {
    method: "POST",
    headers: { ...auth, "Content-Type": "application/json" },
    body: JSON.stringify({ type: "recovery", email }),
  });
  if (!res.ok) throw new Error(`generate_link failed: ${res.status} ${await res.text()}`);
  const body = (await res.json()) as {
    action_link?: string;
    properties?: { action_link?: string };
  };
  const link = body.action_link ?? body.properties?.action_link;
  if (!link) throw new Error("generate_link returned no action_link");

  const verify = await fetch(link, { redirect: "manual" });
  const location = verify.headers.get("location");
  if (!location) throw new Error(`verify did not redirect (status ${verify.status})`);
  const hash = new URL(location).hash;
  if (!hash.includes("type=recovery")) throw new Error(`unexpected redirect: ${location}`);
  return hash;
}

test("the request form says the link is on its way", async ({ page }) => {
  // The UI only: the email call itself is answered here, so no email is used up.
  await page.route("**/auth/v1/recover**", (route) => route.fulfill({ status: 200, json: {} }));
  await page.goto("/login");
  await page.getByRole("link", { name: "Forgot your password?" }).click();
  await expect(page.getByRole("heading", { name: "Reset your password" })).toBeVisible();
  await page.getByLabel("Email").fill(account.email);
  await page.getByRole("button", { name: "Send reset link" }).click();
  await expect(page.getByRole("heading", { name: "Check your email" })).toBeVisible();
  await expect(page.getByText(account.email)).toBeVisible();
});

test("an expired link explains itself and offers a new one", async ({ page }) => {
  await page.goto(
    "/reset-password#error=access_denied&error_code=otp_expired" +
      "&error_description=Email+link+is+invalid+or+has+expired",
  );
  await expect(page.getByRole("alert")).toHaveText(
    "That reset link has expired or was already used. Ask for a new one below.",
  );
  await expect(page.getByRole("button", { name: "Send reset link" })).toBeVisible();
});

test("following a reset link sets a new password that works", async ({ page, browser }) => {
  await page.goto(`/reset-password${await recoveryHash(account.email)}`);
  await expect(page.getByRole("heading", { name: "Choose a new password" })).toBeVisible();

  await page.getByLabel("New password", { exact: true }).fill(NEW_PASSWORD);
  await page.getByLabel("Confirm new password").fill(NEW_PASSWORD + "x");
  await page.getByRole("button", { name: "Save new password" }).click();
  await expect(page.getByRole("alert")).toHaveText("The two passwords don't match.");

  await page.getByLabel("Confirm new password").fill(NEW_PASSWORD);
  await page.getByRole("button", { name: "Save new password" }).click();
  await expect(page).toHaveURL(/\/app$/);

  // A fresh browser, with no saved session, can sign in with the new password.
  const fresh = await browser.newContext({ storageState: { cookies: [], origins: [] } });
  const other = await fresh.newPage();
  await signIn(other, { email: account.email, password: NEW_PASSWORD });
  await fresh.close();
});
