// The history page's filters live in the URL, so a filtered view can be bookmarked, shared,
// or opened from a chart on the admin dashboard. Uses the 5 sample rows:
//   1 Mechanics, verified          2 Mechanics, verified, needs review ("pulley" in both)
//   3 Other, unverified, needs review   4 E&M, verified   5 not tagged, unverified
import { fireEvent, render, screen } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { describe, expect, it } from "vitest";
import { sampleProblemLog } from "../../api/problemLog.ts";
import ProblemLogPage from "./ProblemLogPage.tsx";

function open(url: string) {
  const router = createMemoryRouter(
    [{ path: "/app/history", element: <ProblemLogPage store={sampleProblemLog()} /> }],
    { initialEntries: [url] },
  );
  render(<RouterProvider router={router} />);
  return router;
}

describe("history filters in the URL", () => {
  it("opens with the topic from the URL already applied", async () => {
    open("/app/history?topic=E%26M");
    expect(await screen.findByText("Showing 1 of 5")).toBeInTheDocument();
    expect(screen.getByLabelText("Topic")).toHaveValue("E&M");
  });

  it("combines verification and review from the URL", async () => {
    open("/app/history?verification=unverified&review=needs_review");
    expect(await screen.findByText("Showing 1 of 5")).toBeInTheDocument();
    expect(screen.getByLabelText("Verification")).toHaveValue("unverified");
    expect(screen.getByLabelText("Review")).toHaveValue("needs_review");
  });

  it("opens with the search from the URL", async () => {
    open("/app/history?q=pulley");
    expect(await screen.findByText("Showing 2 of 5")).toBeInTheDocument();
    expect(screen.getByLabelText("Search")).toHaveValue("pulley");
  });

  it("writes a changed filter to the URL, without adding a history entry", async () => {
    const router = open("/app/history");
    await screen.findByText("Showing 5 of 5");
    fireEvent.change(screen.getByLabelText("Review"), { target: { value: "needs_review" } });
    expect(await screen.findByText("Showing 2 of 5")).toBeInTheDocument();
    expect(router.state.location.search).toBe("?review=needs_review");
    expect(router.state.historyAction).toBe("REPLACE");
  });

  it("ignores values it doesn't know and shows everything", async () => {
    open("/app/history?review=maybe&verification=sorta");
    expect(await screen.findByText("Showing 5 of 5")).toBeInTheDocument();
  });

  it("keeps a linked topic selected even when no loaded row has it", async () => {
    open("/app/history?topic=Thermodynamics");
    expect(await screen.findByText("No problems match.")).toBeInTheDocument();
    expect(screen.getByLabelText("Topic")).toHaveValue("Thermodynamics");
  });

  it("'Clear filters' empties the URL", async () => {
    const router = open("/app/history?topic=Thermodynamics");
    await screen.findByText("No problems match.");
    fireEvent.click(screen.getByRole("button", { name: "Clear filters" }));
    expect(await screen.findByText("Showing 5 of 5")).toBeInTheDocument();
    expect(router.state.location.search).toBe("");
  });
});
