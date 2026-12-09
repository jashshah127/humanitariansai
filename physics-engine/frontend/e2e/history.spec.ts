import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";
import { SEED_FILE, STATE } from "./support/env.ts";
import { PROBLEMS, expectNoA11yViolations, submitProblem } from "./support/helpers.ts";

// Admin-only pages. global-setup.ts seeds three rows whose text starts with "E2E seed".
// Other tests also log rows while this runs, so every check first narrows to the seeds.
interface Seed {
  problem_text: string;
  verification: string;
  topic: string | null;
}
const { rows: SEEDS } = JSON.parse(readFileSync(SEED_FILE, "utf8")) as { rows: Seed[] };
const tagged = SEEDS.find((s) => s.verification === "verified" && s.topic)!;
const untagged = SEEDS.find((s) => !s.topic)!;

test.describe("as an admin", () => {
  test.use({ storageState: STATE.admin });

  test.beforeEach(async ({ page }) => {
    await page.goto("/app/history");
    await expect(page.getByRole("heading", { name: "Problem logs", level: 1 })).toBeVisible();
    await page.getByLabel("Search").fill("E2E seed");
  });

  const link = (page: Page, text: string) => page.getByRole("link", { name: text });

  test("@smoke U010 search finds only matching rows", async ({ page }) => {
    await expect(page.getByText(/^Showing 3 of \d+$/)).toBeVisible();
    for (const s of SEEDS) await expect(link(page, s.problem_text)).toBeVisible();
    await expectNoA11yViolations(page);
  });

  test("U010 the topic filter shows only that topic", async ({ page }) => {
    await page.getByLabel("Topic").selectOption(tagged.topic!);
    await expect(link(page, tagged.problem_text)).toBeVisible();
    await expect(link(page, untagged.problem_text)).toHaveCount(0);

    await page.getByLabel("Topic").selectOption({ label: "Not tagged" });
    await expect(link(page, untagged.problem_text)).toBeVisible();
    await expect(link(page, tagged.problem_text)).toHaveCount(0);
  });

  test("the verification filter shows only that state", async ({ page }) => {
    await page.getByLabel("Verification").selectOption({ label: "Unverified" });
    await expect(page.getByText(/^Showing 2 of \d+$/)).toBeVisible();
    await expect(link(page, tagged.problem_text)).toHaveCount(0);
  });

  test("no match offers to clear the filters", async ({ page }) => {
    await page.getByLabel("Search").fill("no problem has this text zqxj");
    await expect(page.getByText("No problems match.")).toBeVisible();
    await page.getByRole("button", { name: "Clear filters" }).click();
    await expect(page.getByLabel("Search")).toHaveValue("");
  });

  test("U013 filters and the page survive a refresh", async ({ page }) => {
    await page.getByLabel("Topic").selectOption(tagged.topic!);
    await page.reload();
    await expect(page.getByLabel("Search")).toHaveValue("E2E seed");
    await expect(page.getByLabel("Topic")).toHaveValue(tagged.topic!);
    await expect(link(page, tagged.problem_text)).toBeVisible();
  });

  test("@smoke the detail page opens, and survives a refresh", async ({ page }) => {
    await link(page, tagged.problem_text).click();
    await expect(page).toHaveURL(/\/app\/history\/[0-9a-f-]{36}$/);
    await expect(page.getByRole("heading", { name: "Logged problem" })).toBeVisible();
    await expect(page.getByText(tagged.problem_text)).toBeVisible();

    await page.reload();
    await expect(page.getByRole("heading", { name: "Logged problem" })).toBeVisible();
  });
});

test.describe("as an admin, full stack", () => {
  test.use({ storageState: STATE.admin });

  test("a problem solved in the workspace appears in the history", async ({ page }) => {
    // Letters only, so the redactor never mistakes it for a phone number.
    const letters = "abcdefghjkmnpqrstuvwxyz";
    const pick = () => letters[Math.floor(Math.random() * letters.length)];
    const tag = "zq" + Array.from({ length: 8 }, pick).join("");
    // At the start: the list shows a shortened preview, which would cut off a tag at the end.
    const text = `Ref ${tag}. ${PROBLEMS.kinematics}`;

    await page.goto("/app");
    await submitProblem(page, text);
    await expect(page.locator('article[data-state="verified"]')).toBeVisible();

    await page.goto("/app/history");
    await page.getByLabel("Search").fill(tag);
    // The server writes the log row after replying, so allow a few seconds.
    await expect(async () => {
      await page.reload();
      await expect(page.getByRole("link", { name: new RegExp(tag) })).toBeVisible({
        timeout: 2000,
      });
    }).toPass({ timeout: 15_000 });
  });
});

test.describe("access", () => {
  test("U011 a regular user can't see the history", async ({ browser }) => {
    const context = await browser.newContext({ storageState: STATE.user });
    const page = await context.newPage();
    await page.goto("/app/history");
    await expect(page.getByRole("heading", { name: "Admins only" })).toBeVisible();
    await expect(page.getByRole("link", { name: /E2E seed/ })).toHaveCount(0);
    await context.close();
  });

  test("an unknown problem id shows 'Problem not found'", async ({ browser }) => {
    const context = await browser.newContext({ storageState: STATE.admin });
    const page = await context.newPage();
    await page.goto("/app/history/00000000-0000-0000-0000-000000000000");
    await expect(page.getByRole("heading", { name: "Problem not found" })).toBeVisible();
    await context.close();
  });
});
