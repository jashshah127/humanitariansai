// Automatic design checks, run in the browser on a page as it is now. Each returns a list of
// problems in plain words (empty = pass), so a failure says what is wrong and where.
//
// They catch what can be measured: things sticking out of the screen, text too small to
// read, tap targets too small, links in the browser's default blue. Whether wording makes
// sense or a page looks good still needs a person.
import type { Page } from "@playwright/test";

/** WCAG 2.2 AA, 2.5.8 "Target size (minimum)". */
export const MIN_TARGET_PX = 24;
/** Smallest text we allow on screen. The design system's smallest size is 14px. */
export const MIN_TEXT_PX = 12;

export interface LayoutProblems {
  overflow: string[];
  smallText: string[];
  smallTargets: string[];
  defaultLinks: string[];
}

/** Runs every check on the page. Each list is empty when that check passes. */
export async function layoutProblems(page: Page): Promise<LayoutProblems> {
  return page.evaluate(
    ({ MIN_TARGET_PX, MIN_TEXT_PX }) => {
      const vw = document.documentElement.clientWidth;

      /** Short, readable name for an element: tag, its text or label, and a class hint. */
      function describe(el: Element): string {
        const text = (el.getAttribute("aria-label") || el.textContent || "")
          .replace(/\s+/g, " ")
          .trim()
          .slice(0, 40);
        const cls = (el.getAttribute("class") || "").split(/\s+/)[0]?.replace(/_[\w-]+$/, "");
        return `<${el.tagName.toLowerCase()}${cls ? ` .${cls}` : ""}>${text ? ` "${text}"` : ""}`;
      }

      function visible(el: Element): boolean {
        const r = el.getBoundingClientRect();
        if (r.width === 0 || r.height === 0) return false;
        const cs = getComputedStyle(el);
        if (cs.visibility === "hidden" || cs.display === "none" || Number(cs.opacity) === 0)
          return false;
        // Visually-hidden text for screen readers (1px, clipped) is meant to be invisible.
        if (r.width <= 1 && r.height <= 1) return false;
        if (cs.clip === "rect(0px, 0px, 0px, 0px)" || cs.clipPath === "inset(50%)") return false;
        return !el.closest("details:not([open]) > :not(summary)");
      }

      /** True when the element sits inside a box that scrolls or clips sideways on purpose. */
      function inSideScroller(el: Element): boolean {
        for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
          const ox = getComputedStyle(p).overflowX;
          if (ox === "auto" || ox === "scroll" || ox === "hidden" || ox === "clip") return true;
        }
        return false;
      }

      const all = Array.from(document.body.querySelectorAll("*")).filter(visible);

      // 1. Nothing wider than the screen, nothing cut off at either side.
      const overflow: string[] = [];
      const pageWidth = document.documentElement.scrollWidth;
      if (pageWidth > vw + 1)
        overflow.push(`the page scrolls sideways: ${pageWidth}px wide on a ${vw}px screen`);
      for (const el of all) {
        if (inSideScroller(el)) continue;
        const r = el.getBoundingClientRect();
        if (r.left < -1 || r.right > vw + 1) {
          // Report the outermost offender only, not every child inside it.
          const parent = el.parentElement?.getBoundingClientRect();
          if (parent && (parent.left < -1 || parent.right > vw + 1)) continue;
          overflow.push(
            `${describe(el)} runs off the screen (${Math.round(r.left)} to ${Math.round(r.right)}px)`,
          );
        }
      }
      // Text squeezed so narrow it breaks one letter per line.
      for (const el of all) {
        const text = Array.from(el.childNodes)
          .filter((n) => n.nodeType === Node.TEXT_NODE)
          .map((n) => n.textContent ?? "")
          .join("")
          .trim();
        if (text.length < 8) continue;
        const cs = getComputedStyle(el);
        const fs = parseFloat(cs.fontSize);
        const r = el.getBoundingClientRect();
        if (r.width < fs * 3 && r.height > fs * 4) {
          overflow.push(
            `${describe(el)} is squeezed to ${Math.round(r.width)}px wide, so its text breaks letter by letter`,
          );
        }
      }

      // 2. Text big enough to read. SVG text is measured as drawn, after the drawing is scaled.
      const smallText: string[] = [];
      const seen = new Set<string>();
      for (const el of all) {
        // Maths (KaTeX) shrinks sub- and superscripts on purpose; they're read as part of a formula.
        if (el.closest(".katex")) continue;
        // Diagrams (design QA decision, Dec 2026): every drawing is 600 units wide and shrinks
        // to fit, so on a phone its labels are about 7px. Bigger labels overlapped the drawings,
        // and every number in a diagram is also written in readable text right under it, so
        // diagram labels are exempt. Students can pinch to zoom.
        if (el.closest("figure svg[role='img']")) continue;
        const ownText = Array.from(el.childNodes).some(
          (n) => n.nodeType === Node.TEXT_NODE && (n.textContent ?? "").trim() !== "",
        );
        if (!ownText) continue;
        let px = parseFloat(getComputedStyle(el).fontSize);
        if (el instanceof SVGTextElement || el instanceof SVGTSpanElement) {
          const m = el.getScreenCTM();
          if (m) px *= Math.hypot(m.a, m.b);
        }
        if (px < MIN_TEXT_PX - 0.25) {
          const d = `${describe(el)} is ${px.toFixed(1)}px`;
          if (!seen.has(d)) smallText.push(d);
          seen.add(d);
        }
      }

      // 3. Tap targets at least 24 x 24, unless a 24px circle around each doesn't touch
      //    another target (WCAG's spacing exception) or it's a link inside a sentence.
      const targets = all.filter((el) =>
        el.matches(
          'a[href], button, input:not([type="hidden"]), select, textarea, summary, [role="button"], [role="radio"], [role="tab"], label:has(> input[type="radio"])',
        ),
      );
      const rects = targets.map((el) => el.getBoundingClientRect());
      const smallTargets: string[] = [];
      targets.forEach((el, i) => {
        const r = rects[i]!;
        if (r.width >= MIN_TARGET_PX - 0.5 && r.height >= MIN_TARGET_PX - 0.5) return;
        // A radio inside its label: the label is the target, checked on its own.
        if (el.matches("input[type=radio], input[type=checkbox]") && el.closest("label")) return;
        // A link inside a sentence is exempt (WCAG "inline" exception).
        if (el.tagName === "A" && getComputedStyle(el).display === "inline") {
          const block = el.parentElement;
          const blockText = (block?.textContent ?? "").replace(/\s+/g, " ").trim();
          const ownText = (el.textContent ?? "").replace(/\s+/g, " ").trim();
          const sentence =
            blockText.length > ownText.length + 10 && block?.querySelectorAll("a").length === 1;
          if (sentence) return;
        }
        // Spacing exception: a 24px circle centred on this target must not reach another target.
        const cx = r.left + r.width / 2;
        const cy = r.top + r.height / 2;
        const clash = rects.some((o, j) => {
          if (j === i || targets[j]!.contains(el) || el.contains(targets[j]!)) return false;
          const nx = Math.max(o.left, Math.min(cx, o.right));
          const ny = Math.max(o.top, Math.min(cy, o.bottom));
          return Math.hypot(nx - cx, ny - cy) < MIN_TARGET_PX / 2;
        });
        if (clash) {
          smallTargets.push(
            `${describe(el)} is ${Math.round(r.width)} x ${Math.round(r.height)}px and too close to another control`,
          );
        }
      });

      // 4. No link in the browser's default blue or visited purple: a sign it was never styled.
      const DEFAULT_LINK = new Set(["rgb(0, 0, 238)", "rgb(85, 26, 139)", "rgb(0, 0, 255)"]);
      const defaultLinks = all
        .filter((el) => el.tagName === "A" && DEFAULT_LINK.has(getComputedStyle(el).color))
        .map((el) => `${describe(el)} uses the browser's default link colour`);

      return { overflow, smallText, smallTargets, defaultLinks };
    },
    { MIN_TARGET_PX, MIN_TEXT_PX },
  );
}
