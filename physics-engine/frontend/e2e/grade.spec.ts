import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";
import { STATE } from "./support/env.ts";
import {
  PROBLEMS,
  expectNoA11yViolations,
  resultRegion,
  submitProblem,
} from "./support/helpers.ts";

// Full stack: real /parse and /grade, canned parse. Battery cases U008, U009, V013-V015, F007.
// Expected values are independent: a = 0.2 g = 1.96 m/s^2, T = 4.8 g = 47.04 N (g = 9.8).
test.use({ storageState: STATE.user });

const ACCEL = "Linear acceleration (a)";
const TENSION = "Tension in the string (T)";

async function setUpAtwood(page: Page) {
  await page.goto("/app");
  await submitProblem(page, PROBLEMS.atwood, "Grade");
  await expect(page.getByLabel(ACCEL)).toBeVisible();
  await expect(page.getByLabel(TENSION)).toBeVisible();
}

async function check(page: Page, a: string, t: string) {
  await page.getByLabel(ACCEL).fill(a);
  await page.getByLabel(TENSION).fill(t);
  await page.getByRole("button", { name: "Check my answers" }).click();
}

test("@smoke U008 a correct answer is marked correct", async ({ page }) => {
  await setUpAtwood(page);
  await check(page, "1.96", "47.04");
  await expect(
    resultRegion(page).getByRole("heading", { name: "Correct", exact: true }),
  ).toBeVisible();
  await expectNoA11yViolations(page);
});

test("U009 wrong twice, then the correct value is shown", async ({ page }) => {
  await setUpAtwood(page);
  const result = resultRegion(page);

  await check(page, "3", "47.04");
  await expect(result.getByRole("heading", { name: "Not correct yet" })).toBeVisible();
  await expect(result.getByText("The correct values appear after one more try.")).toBeVisible();
  await expect(result.getByText("Correct: 1.96")).toHaveCount(0);

  await check(page, "2.5", "47.04");
  await expect(result.getByRole("heading", { name: "Not correct yet" })).toBeVisible();
  await expect(result.getByText("Correct: 1.96")).toBeVisible();
});

test("V013 a non-number is refused before sending", async ({ page }) => {
  await setUpAtwood(page);
  let sent = false;
  page.on("request", (r) => {
    if (r.url().endsWith("/grade")) sent = true;
  });
  await check(page, "abc", "47.04");
  await expect(page.getByText("Enter a number, like 9.8 or -1.5e3.")).toBeVisible();
  await expect(page.getByLabel(ACCEL)).toBeFocused();
  expect(sent).toBe(false);
});

test("V014 a unit typed into the box is explained", async ({ page }) => {
  await setUpAtwood(page);
  await check(page, "1.96 m/s^2", "47.04");
  await expect(page.getByText(/^Enter only the number\. The unit is already set:/)).toBeVisible();
});

test("V015 an empty box is flagged", async ({ page }) => {
  await setUpAtwood(page);
  await check(page, "", "47.04");
  await expect(page.getByText("Enter a number.", { exact: true })).toBeVisible();
});

test("F007 typed answers survive a failed check", async ({ page }) => {
  await setUpAtwood(page);
  await page.route("**/grade", (route) => route.abort("failed"));
  await check(page, "1.96", "47.04");
  await expect(page.getByRole("alert")).toContainText("Can't reach the server");
  await expect(page.getByLabel(ACCEL)).toHaveValue("1.96");
  await expect(page.getByLabel(TENSION)).toHaveValue("47.04");

  await page.unroute("**/grade");
  await page.getByRole("button", { name: "Check my answers" }).click();
  await expect(
    resultRegion(page).getByRole("heading", { name: "Correct", exact: true }),
  ).toBeVisible();
});
