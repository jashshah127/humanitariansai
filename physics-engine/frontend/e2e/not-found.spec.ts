import { expect, test } from "@playwright/test";
import { STATE } from "./support/env.ts";
import { expectNoA11yViolations } from "./support/helpers.ts";

test.use({ storageState: STATE.user });

// vite preview always serves index.html, so this checks the app's 404 page, not
// server.py's fallback for unknown paths. That needs the live app (battery U013).
test("@smoke an unknown address shows the 404 page with a way back", async ({ page }) => {
  await page.goto("/no-such-page");
  await expect(page.getByRole("heading", { name: "Page not found", level: 1 })).toBeVisible();
  await expectNoA11yViolations(page);
  await page.getByRole("link", { name: "Go to the workspace" }).click();
  await expect(page).toHaveURL(/\/app$/);
});
