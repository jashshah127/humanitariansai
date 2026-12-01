import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { axeIssues } from "../test/axe.ts";
import { Showcase } from "./Showcase.tsx";
import { SHOWCASE } from "./showcase.ts";

function sheet(name: string) {
  return screen.getByRole("article", { name });
}

describe("Showcase", () => {
  it("shows one example per outcome, each under its badge", () => {
    render(<Showcase />);
    const articles = screen.getAllByRole("article");
    expect(articles).toHaveLength(3);
    expect(articles.map((a) => a.getAttribute("data-state"))).toEqual([
      "verified",
      "verified",
      "unverified",
    ]);
    expect(within(articles[2] as HTMLElement).getByText("Unverified")).toBeInTheDocument();
  });

  it("the answer example shows the engine's values (golden set EM-006)", () => {
    render(<Showcase />);
    const proton = sheet("Asked for the answer");
    expect(proton).toHaveTextContent("r = 0.04176 m");
    expect(proton).toHaveTextContent("T = 1.312 × 10⁻⁷ s");
  });

  it("the hints example shows the first rungs, not the answer", () => {
    render(<Showcase />);
    const incline = sheet("Asked for hints");
    expect(within(incline).getAllByRole("listitem")).toHaveLength(3);
    expect(incline).toHaveTextContent("4 more steps; the worked result comes last.");
    expect(incline).not.toHaveTextContent("3.203"); // the worked result stays hidden
  });

  it("the out-of-scope example gives no answer and says why", () => {
    render(<Showcase />);
    const out = sheet("Asked about something the library doesn’t cover");
    expect(within(out).queryByRole("term")).not.toBeInTheDocument();
    expect(out).toHaveTextContent("gives no answer instead of guessing");
  });

  it("every example shows what was read from the problem", () => {
    render(<Showcase />);
    for (const ex of SHOWCASE) {
      expect(sheet(ex.asked)).toHaveTextContent(`from “${ex.read[0]?.phrase ?? ""}”`);
    }
  });

  it("has no WCAG A/AA issues", async () => {
    const { container } = render(<Showcase />);
    expect(await axeIssues(container)).toEqual([]);
  });
});
