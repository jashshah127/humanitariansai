import { render, screen, within } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { describe, expect, it } from "vitest";
import { axeIssues } from "../test/axe.ts";
import HelpPage from "./HelpPage.tsx";

function renderHelp() {
  const router = createMemoryRouter([{ path: "/help", element: <HelpPage /> }], {
    initialEntries: ["/help"],
  });
  return render(<RouterProvider router={router} />);
}

describe("HelpPage", () => {
  it("has one page heading and a section for each group", () => {
    renderHelp();
    expect(screen.getByRole("heading", { level: 1, name: "Help" })).toBeInTheDocument();
    for (const name of [
      "Using the engine",
      "The labels on every answer",
      "When something goes wrong",
      "Your problems and privacy",
    ]) {
      expect(screen.getByRole("heading", { level: 2, name })).toBeInTheDocument();
    }
  });

  it("links each contents entry to its section", () => {
    renderHelp();
    const contents = screen.getByRole("navigation", { name: "On this page" });
    for (const link of within(contents).getAllByRole("link")) {
      const id = link.getAttribute("href")?.slice(1) ?? "";
      expect(document.getElementById(id), id).not.toBeNull();
    }
  });

  it("sets the tab title", () => {
    renderHelp();
    expect(document.title).toBe("Help – Medhavy Physics Engine");
  });

  it("makes no accuracy claim", () => {
    // Task rule: only measured facts. The one percentage allowed is the grading tolerance.
    const { container } = renderHelp();
    const text = (container.textContent ?? "").replace("within 2% of", "");
    expect(text).not.toMatch(/\d+(\.\d+)?\s*%/);
    expect(text).not.toMatch(/\b(always|guaranteed) (correct|right|accurate)\b/i);
  });

  it("gives the guest limit no number (it is a server setting)", () => {
    renderHelp();
    const answer = screen.getByRole("heading", {
      name: "Do I need an account?",
    }).nextElementSibling;
    expect(answer?.textContent).not.toMatch(/\d/);
  });

  it("has no WCAG A/AA issues", async () => {
    const { container } = renderHelp();
    expect(await axeIssues(container)).toEqual([]);
  });
});
