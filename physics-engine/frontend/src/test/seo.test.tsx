import { render } from "@testing-library/react";
import type { Session } from "@supabase/supabase-js";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import indexHtml from "../../index.html?raw";
import { AuthContext, signedOut } from "../features/auth/AuthContext.ts";
import { RequireAuth } from "../features/auth/RequireAuth.tsx";
import { useNoIndex } from "../utils/useNoIndex.ts";

/** The content of <meta property|name="key" content="..."> in index.html, or null. */
function meta(key: string): string | null {
  const doc = new DOMParser().parseFromString(indexHtml, "text/html");
  const el = doc.querySelector(`meta[property="${key}"], meta[name="${key}"]`);
  return el?.getAttribute("content") ?? null;
}

const robotsMeta = () => document.head.querySelector('meta[name="robots"]');

describe("index.html: what search engines and link previews read", () => {
  // Crawlers and link previews (Slack, WhatsApp, LinkedIn) don't run JavaScript,
  // so everything they need must be in the static HTML.
  it("has the product name as its title, and a description", () => {
    const doc = new DOMParser().parseFromString(indexHtml, "text/html");
    expect(doc.title).toBe("Medhavy Physics Engine");
    expect(meta("description")?.length ?? 0).toBeGreaterThan(50);
  });

  it("has Open Graph and Twitter card tags, with absolute URLs", () => {
    for (const key of ["og:title", "og:description", "og:type", "og:url", "og:image"]) {
      expect(meta(key), key).toBeTruthy();
    }
    expect(meta("og:image")).toMatch(/^https:\/\/.+\.png$/);
    expect(meta("og:url")).toMatch(/^https:\/\//);
    expect(meta("twitter:card")).toBe("summary_large_image");
  });

  it("makes no accuracy or count claims in the preview text", () => {
    const text = `${meta("description") ?? ""} ${meta("og:description") ?? ""}`;
    expect(text).not.toMatch(/\d+(\.\d+)?\s*%/);
    expect(text).not.toMatch(/\d+\s*(formula|formulas|cards|problems)\b/i);
  });
});

function NoIndexPage() {
  useNoIndex();
  return <p>private</p>;
}

describe("noindex on signed-in pages", () => {
  it("useNoIndex adds a robots noindex tag, and removes it when the page closes", () => {
    const { unmount } = render(<NoIndexPage />);
    expect(robotsMeta()).toHaveAttribute("content", "noindex");
    unmount();
    expect(robotsMeta()).toBeNull();
  });

  it("every page behind RequireAuth is marked noindex", () => {
    const session = { user: { id: "u1" } } as unknown as Session;
    const { unmount } = render(
      <AuthContext.Provider value={{ ...signedOut, configured: true, session, token: "t" }}>
        <MemoryRouter>
          <RequireAuth>
            <p>workspace</p>
          </RequireAuth>
        </MemoryRouter>
      </AuthContext.Provider>,
    );
    expect(robotsMeta()).toHaveAttribute("content", "noindex");
    unmount();
  });
});
