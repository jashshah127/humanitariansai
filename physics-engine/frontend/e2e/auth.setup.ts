// Signs in once per role and saves the session, so other tests start signed in.
import { test as setup } from "@playwright/test";
import { STATE, USERS } from "./support/env.ts";
import { signIn } from "./support/helpers.ts";

setup("sign in as a regular user", async ({ page }) => {
  await signIn(page, USERS.user);
  await page.context().storageState({ path: STATE.user });
});

setup("sign in as an admin", async ({ page }) => {
  await signIn(page, USERS.admin);
  await page.context().storageState({ path: STATE.admin });
});
