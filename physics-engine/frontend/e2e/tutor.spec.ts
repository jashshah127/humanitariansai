import { expect, test } from "@playwright/test";
import { STATE } from "./support/env.ts";
import {
  PROBLEMS,
  expectNoA11yViolations,
  resultRegion,
  submitProblem,
} from "./support/helpers.ts";

// Full stack: real server.py and engine, canned parse (E2E_FAKE_PARSE). Battery case U002.
test.use({ storageState: STATE.user });

test("@smoke hints are revealed one at a time, answer last", async ({ page }) => {
  await page.goto("/app");
  await submitProblem(page, PROBLEMS.atwood, "Hints");

  const result = resultRegion(page);
  const hints = result.getByRole("heading", { name: "Hints" }).locator("..").getByRole("listitem");
  await expect(hints).toHaveCount(1);
  const counter = await result.getByText(/^1 of \d+ shown$/).textContent();
  const total = Number(counter?.match(/of (\d+)/)?.[1]);
  expect(total).toBeGreaterThan(2);

  // No final numbers until the student asks for them.
  await expect(result.getByText(/Worked result/)).toHaveCount(0);

  for (let shown = 2; shown < total; shown++) {
    await result.getByRole("button", { name: "Show next hint" }).click();
    await expect(hints).toHaveCount(shown);
    await expect(result.getByText(`${shown} of ${total} shown`)).toBeVisible();
    await expect(result.getByText(/Worked result/)).toHaveCount(0);
  }

  await result.getByRole("button", { name: "Show the answer" }).click();
  await expect(hints).toHaveCount(total);
  await expect(result.getByText(/Worked result/)).toBeVisible();
  await expect(result.getByRole("button", { name: /Show (next hint|the answer)/ })).toHaveCount(0);
  await expectNoA11yViolations(page);
});

test("a new problem starts the hints again from the first one", async ({ page }) => {
  await page.goto("/app");
  await submitProblem(page, PROBLEMS.atwood, "Hints");
  const result = resultRegion(page);
  await result.getByRole("button", { name: "Show next hint" }).click();
  await expect(result.getByText(/^2 of \d+ shown$/)).toBeVisible();

  await submitProblem(page, PROBLEMS.kinematics, "Hints");
  await expect(result.getByText(/^1 of \d+ shown$/)).toBeVisible();
});
