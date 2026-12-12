// Visual regression (co-op plan task 3): each screen in support/screens.ts at desktop and
// phone width, compared with a saved screenshot in e2e/__screenshots__/. A change of more
// than a sliver of pixels fails the test; the HTML report shows before / after / difference.
//
// Rules:
// - Saved screenshots are made on Linux in CI only. Fonts render differently on Windows and
//   macOS, so these tests skip there (run `npm run e2e` as usual; they just won't run).
// - To accept an intended change: Actions tab -> "physics-engine E2E" -> Run workflow, tick
//   "Update saved screenshots", download the "visual-screenshots" artifact, and commit its
//   files into e2e/__screenshots__/. Look at every image before committing it.
// - Engine replies are mocked, so a change in the engine can't move a screenshot. Admin pages
//   show live data, so they have no screenshot (screenshot: false in screens.ts).
import { expect, test } from "@playwright/test";
import { waitForAnimations } from "./support/helpers.ts";
import { SCREENS, VIEWPORTS, storageFor } from "./support/screens.ts";

test.skip(process.platform !== "linux", "Saved screenshots are made on Linux (CI) only");

for (const [size, viewport] of Object.entries(VIEWPORTS)) {
  test.describe(size, () => {
    test.use({ viewport });

    for (const screen of SCREENS.filter((s) => s.screenshot !== false)) {
      test.describe(() => {
        test.use({ storageState: storageFor(screen) });

        test(screen.name, async ({ page }) => {
          await screen.open(page);
          await page.waitForLoadState("networkidle");
          await page.evaluate(() => document.fonts.ready);
          await waitForAnimations(page);
          await expect(page).toHaveScreenshot(`${size}-${screen.name}.png`, { fullPage: true });
        });
      });
    }
  });
}
