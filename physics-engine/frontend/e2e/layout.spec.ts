// Automatic design checks (design QA): every screen in support/screens.ts, at desktop and
// phone width. Each test lists everything wrong on that screen at once, in plain words.
//
//   - nothing sticks out of the screen or gets squeezed letter by letter
//   - no text smaller than 12px (SVG diagrams measured as drawn)
//   - tap targets at least 24 x 24px (WCAG 2.2 AA), or spaced far enough apart
//   - no link left in the browser's default blue
//   - no unexpected errors in the browser console
//   - no WCAG A/AA problems (axe)
//
// Chromium only: these measure our CSS, which every engine applies the same way.
// To see what a failure means, open the HTML report: each failing test has a screenshot.
import { readFileSync } from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";
import { FRONTEND_DIR } from "./support/env.ts";
import { expectNoA11yViolations, resultRegion, waitForAnimations } from "./support/helpers.ts";
import { layoutProblems } from "./support/layout.ts";
import { SCREENS, VIEWPORTS, storageFor } from "./support/screens.ts";

test.skip(({ browserName }) => browserName !== "chromium", "Layout checks run in Chromium only");

for (const [size, viewport] of Object.entries(VIEWPORTS)) {
  test.describe(size, () => {
    test.use({ viewport });

    for (const screen of SCREENS) {
      test.describe(() => {
        test.use({ storageState: storageFor(screen) });

        test(`${screen.name} passes the layout checks`, async ({ page }) => {
          const errors: string[] = [];
          page.on("console", (m) => {
            if (m.type() !== "error") return;
            if (screen.expectedConsole?.test(m.text())) return;
            errors.push(m.text().slice(0, 200));
          });
          page.on("pageerror", (e) => errors.push(`uncaught: ${e.message.slice(0, 200)}`));

          await screen.open(page);
          await page.waitForLoadState("networkidle");
          await page.evaluate(() => document.fonts.ready);
          await waitForAnimations(page); // measure the page at rest, not mid-fade
          const found = await layoutProblems(page);
          // Every check reported together, so one run shows everything to fix on the screen.
          expect.soft(found.overflow, "sticks out of the screen").toEqual([]);
          expect.soft(found.smallText, `text smaller than 12px`).toEqual([]);
          expect.soft(found.smallTargets, "tap targets under 24 x 24px").toEqual([]);
          expect.soft(found.defaultLinks, "unstyled links").toEqual([]);
          expect.soft(errors, "browser console errors").toEqual([]);
          await expectNoA11yViolations(page);
        });
      });
    }
  });
}

test.describe("answer content", () => {
  test.use({ storageState: storageFor(SCREENS.find((s) => s.name === "answer-verified")!) });

  // "180" could be metres or seconds: in physics a value without a unit is an incomplete answer.
  const VALUE_WITH_UNIT = /=\s*[-−]?[\d.,]+(\s*[×x]\s*10\S*)?\s+[^\s\d]/;

  test("every value in an answer shows its unit", async ({ page }) => {
    await SCREENS.find((s) => s.name === "answer-verified")!.open(page);
    const values = resultRegion(page).getByRole("list", { name: "Answer" }).getByRole("listitem");
    await expect(values.first()).toBeVisible();
    for (const text of await values.allTextContents()) {
      expect(text.replace(/\s+/g, " "), "answer value without a unit").toMatch(VALUE_WITH_UNIT);
    }
  });

  test("every candidate's values show their units", async ({ page }) => {
    await SCREENS.find((s) => s.name === "answer-needs-review")!.open(page);
    const gives = resultRegion(page).getByText(/^Gives:/);
    await expect(gives.first()).toBeVisible();
    for (const text of await gives.allTextContents()) {
      for (const part of text.replace(/^Gives:\s*/, "").split(/,\s*/)) {
        expect(part, "candidate value without a unit").toMatch(VALUE_WITH_UNIT);
      }
    }
  });
});

test.describe("page addresses", () => {
  // The address people reach the app at. If it changes, change it here, in index.html and
  // in .github/workflows/health-check.yml.
  const LIVE = "https://physics-engine-hr0x.onrender.com";

  test("index.html points search engines and link previews at the live address", () => {
    const html = readFileSync(path.join(FRONTEND_DIR, "index.html"), "utf8");
    const urls = [
      ...html.matchAll(
        /<(?:link|meta)\b[^>]*(?:rel="canonical"|property="og:(?:url|image)")[^>]*>/g,
      ),
    ].map((m) => /(?:href|content)="([^"]+)"/.exec(m[0])?.[1] ?? "");
    expect(urls.length, "canonical, og:url and og:image are all present").toBeGreaterThanOrEqual(3);
    for (const url of urls) expect(url, "an old or wrong address").toMatch(new RegExp(`^${LIVE}/`));
  });

  test("sitemap.xml and robots.txt use only the live address", () => {
    for (const file of ["public/sitemap.xml", "public/robots.txt"]) {
      const text = readFileSync(path.join(FRONTEND_DIR, file), "utf8");
      // Only the app's own addresses: the sitemap also holds its XML namespace URL.
      const urls = text.match(/https?:\/\/[\w.-]+\.onrender\.com[^\s<"]*/g) ?? [];
      expect(urls.length, `${file} has an address`).toBeGreaterThan(0);
      for (const url of urls)
        expect(url, `${file}: an old or wrong address`).toMatch(new RegExp(`^${LIVE}/`));
    }
  });
});
