import { fireEvent, render, screen, within } from "@testing-library/react";
import type { Session } from "@supabase/supabase-js";
import { createMemoryRouter, RouterProvider } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { AuthContext, signedOut } from "../features/auth/AuthContext.ts";
import type { AuthValue } from "../features/auth/AuthContext.ts";
import { axeIssues } from "../test/axe.ts";
import LandingPage from "./LandingPage.tsx";

const SESSION = { user: { id: "u1", email: "a@test.dev" } } as unknown as Session;

function open(auth: Partial<AuthValue> = {}) {
  const value: AuthValue = { ...signedOut, configured: true, ...auth };
  const router = createMemoryRouter(
    [
      { path: "/", element: <LandingPage /> },
      { path: "/app", element: <p>workspace</p> },
    ],
    { initialEntries: ["/"] },
  );
  const view = render(
    <AuthContext.Provider value={value}>
      <RouterProvider router={router} />
    </AuthContext.Provider>,
  );
  return { router, ...view };
}

describe("LandingPage", () => {
  it("says what the product is, in one heading", () => {
    open();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      "Physics answers that tell you whether to trust them.",
    );
  });

  it("offers signed-out visitors a guest try, an account, and sign-in", () => {
    open();
    expect(screen.getByRole("button", { name: "Try it free, no account" })).toBeEnabled();
    expect(screen.getByRole("link", { name: "Create an account" })).toHaveAttribute(
      "href",
      "/signup",
    );
    expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/login");
    expect(screen.queryByRole("link", { name: "Open the app" })).not.toBeInTheDocument();
  });

  it("offers signed-in visitors the app instead, with no guest button", () => {
    open({ session: SESSION, token: "t" });
    const links = screen.getAllByRole("link", { name: "Open the app" });
    expect(links.length).toBeGreaterThan(0);
    links.forEach((l) => expect(l).toHaveAttribute("href", "/app"));
    expect(screen.queryByRole("button", { name: /Try it free/ })).not.toBeInTheDocument();
  });

  it("'Try it free' signs in as a guest and opens the app", async () => {
    const signInAsGuest = vi.fn(() => Promise.resolve());
    const { router } = open({ signInAsGuest });
    fireEvent.click(screen.getByRole("button", { name: "Try it free, no account" }));
    expect(await screen.findByText("workspace")).toBeInTheDocument();
    expect(signInAsGuest).toHaveBeenCalledTimes(1);
    expect(router.state.location.pathname).toBe("/app");
  });

  it("shows why a guest sign-in failed, and lets the visitor try again", async () => {
    const signInAsGuest = vi.fn(() =>
      Promise.reject(new Error("Guest access isn't available right now.")),
    );
    open({ signInAsGuest });
    fireEvent.click(screen.getByRole("button", { name: "Try it free, no account" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("isn't available right now");
    expect(screen.getByRole("button", { name: "Try it free, no account" })).toBeEnabled();
  });

  it("disables the guest button when sign-in isn't set up on this site", () => {
    open({ configured: false });
    expect(screen.getByRole("button", { name: "Try it free, no account" })).toBeDisabled();
  });

  it("shows the example answer under a Verified badge, with its values", () => {
    open();
    const sheet = screen.getByRole("figure", { name: "A real answer from the engine." });
    expect(sheet).toHaveTextContent("Verified");
    expect(sheet).toHaveTextContent("a = 1.96 m/s²");
    expect(sheet).toHaveTextContent("T = 47.04 N");
  });

  it("explains all three labels, each next to its badge", () => {
    open();
    const section = screen.getByRole("region", { name: "What the labels mean" });
    const terms = within(section).getAllByRole("term");
    expect(terms.map((t) => t.textContent)).toEqual(["Verified", "Needs review", "Unverified"]);
    expect(section).toHaveTextContent("The same problem always gives the same answer.");
    expect(section).toHaveTextContent("Choosing needs your judgment.");
    expect(section).toHaveTextContent("instead of guessing");
  });

  it("explains the five steps, in order", () => {
    open();
    const section = screen.getByRole("region", { name: "How it works" });
    expect(within(section).getAllByRole("listitem")).toHaveLength(5);
    expect(
      within(section)
        .getAllByRole("heading", { level: 3 })
        .map((h) => h.textContent),
    ).toEqual([
      "Read the problem",
      "Find a formula that fits",
      "Solve with a symbolic solver",
      "Check the answer",
      "Label the result",
    ]);
    expect(section).toHaveTextContent("It doesn’t calculate anything.");
    expect(section).toHaveTextContent("No AI model touches the numbers.");
  });

  it("lists the covered areas and what isn't covered yet", () => {
    open();
    const section = screen.getByRole("region", { name: "What it covers" });
    expect(
      within(section)
        .getAllByRole("heading", { level: 3 })
        .map((h) => h.textContent),
    ).toEqual([
      "Mechanics",
      "Electricity and magnetism",
      "Heat and thermodynamics",
      "Not covered yet",
    ]);
    expect(section).toHaveTextContent("it reads typed text only");
  });

  it("makes no count or accuracy claims anywhere on the page", () => {
    const { container } = open();
    const text = container.textContent ?? "";
    expect(text).not.toMatch(/\d+\s*(formula|formulas|cards|problems|topics)\b/i);
    expect(text).not.toMatch(/\d+(\.\d+)?\s*%/);
  });

  it("has no WCAG A/AA issues", async () => {
    const { container } = open();
    expect(await axeIssues(container)).toEqual([]);
  });
});
