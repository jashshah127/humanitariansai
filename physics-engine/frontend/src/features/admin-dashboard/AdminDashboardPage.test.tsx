import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DashboardError, sampleDashboard } from "../../api/dashboard.ts";
import type { DashboardStore, DashboardSummary, SampleRow } from "../../api/dashboard.ts";
import { sampleProblemLog } from "../../api/problemLog.ts";
import AdminDashboardPage from "./AdminDashboardPage.tsx";

// jsdom has no canvas: the charts' drawing is tested in BarChart.test.tsx.
vi.mock("./chartjs.ts", () => ({ createBarChart: () => ({ destroy: () => {} }) }));
vi.mock("./cards.ts", () => ({ fetchCardNames: () => Promise.resolve({}) }));

afterEach(() => vi.restoreAllMocks());

/** A stat's value, read inside the headline section only (the chart tables repeat the labels). */
function stat(label: string): string | null | undefined {
  const headline = screen.getByRole("region", { name: "Headline numbers" });
  return within(headline).getByText(label).closest("div")?.querySelector("dd")?.textContent;
}

const hoursAgo = (h: number) => new Date(Date.now() - h * 3_600_000).toISOString();

function row(n: number, patch: Partial<SampleRow>): SampleRow {
  return {
    id: `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`,
    problem_text: `problem ${n}`,
    topic: "Mechanics",
    subtopic: "Dynamics",
    grade_level: "high_school",
    difficulty: "easy",
    verification: "verified",
    needs_review: false,
    matched_card: null,
    meaning: null,
    created_at: hoursAgo(5),
    ...patch,
  };
}

// 5 problems in the last 30 days: 3 verified, 1 needs review, 1 unverified + untagged + flagged.
// Row 5 is 20 days back, so a 7-day range has 4.
const ROWS = [
  row(1, {}),
  row(2, {}),
  row(3, { verification: "needs_review" }),
  row(4, { verification: "unverified", topic: null, subtopic: null, needs_review: true }),
  row(5, { created_at: hoursAgo(24 * 20) }),
];

function open(
  url: string,
  store: DashboardStore = sampleDashboard(ROWS),
  { admin = true }: { admin?: boolean } = {},
) {
  const router = createMemoryRouter(
    [
      { path: "/app", element: <p>workspace</p> },
      { path: "/app/history", element: <p>history</p> },
      {
        path: "/app/admin",
        element: (
          <AdminDashboardPage store={store} accessStore={sampleProblemLog(undefined, { admin })} />
        ),
      },
    ],
    { initialEntries: [url] },
  );
  render(<RouterProvider router={router} />);
  return router;
}

const ZERO: DashboardSummary = {
  total: 0,
  verified: 0,
  needs_review: 0,
  unverified: 0,
  tagged: 0,
  untagged: 0,
  awaiting_review: 0,
  not_embedded: 0,
};

describe("AdminDashboardPage", () => {
  it("a non-admin sees 'Admins only' and no numbers are requested", async () => {
    const store = sampleDashboard(ROWS);
    const summary = vi.spyOn(store, "summary");
    open("/app/admin", store, { admin: false });
    expect(await screen.findByText("Admins only")).toBeInTheDocument();
    expect(screen.getByText(/The dashboard is for admins/)).toBeInTheDocument();
    expect(summary).not.toHaveBeenCalled();
  });

  it("shows the headline numbers for the last 30 days by default", async () => {
    open("/app/admin");
    expect(await screen.findByText("Problems asked")).toBeInTheDocument();
    expect(stat("Problems asked")).toBe("5");
    expect(stat("Verified")).toBe("3 (60%)");
    expect(stat("Needs review")).toBe("1 (20%)");
    expect(stat("Unverified")).toBe("1 (20%)");
    expect(stat("Tagged")).toBe("4 (80%)");
    expect(screen.getByLabelText("Date range")).toHaveValue("30");
  });

  it("links the flagged count to the history page, filtered", async () => {
    open("/app/admin");
    const link = await screen.findByRole("link", { name: "Review them" });
    expect(link).toHaveAttribute("href", "/app/history?review=needs_review");
  });

  it("changing the range reloads and keeps it in the URL", async () => {
    const router = open("/app/admin");
    await screen.findByText("Problems asked");
    fireEvent.change(screen.getByLabelText("Date range"), { target: { value: "7" } });
    expect(router.state.location.search).toBe("?days=7");
    await waitFor(() => expect(stat("Problems asked")).toBe("4"));
  });

  it("reads the range from the URL and ignores values it doesn't offer", async () => {
    open("/app/admin?days=13");
    await screen.findByText("Problems asked");
    expect(screen.getByLabelText("Date range")).toHaveValue("30");
  });

  it("says so when nothing was logged", async () => {
    const store = { ...sampleDashboard(ROWS), summary: () => Promise.resolve({ ...ZERO }) };
    open("/app/admin?days=7", store);
    expect(
      await screen.findByText(/No problems were logged in the last 7 days/),
    ).toBeInTheDocument();
  });

  it("a failed load offers a retry that works", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    const good = sampleDashboard(ROWS);
    const summary = vi
      .fn<DashboardStore["summary"]>()
      .mockRejectedValueOnce(new DashboardError("failed", "network down"))
      .mockImplementation((r) => good.summary(r));
    open("/app/admin", { ...good, summary });
    expect(await screen.findByRole("alert")).toHaveTextContent(/couldn’t be loaded/);
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Problems asked")).toBeInTheDocument();
    expect(summary).toHaveBeenCalledTimes(2);
  });

  it("a refusal from the database shows the admins message, not an error", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    const store = {
      ...sampleDashboard(ROWS),
      summary: () => Promise.reject(new DashboardError("denied", "admins only")),
    };
    open("/app/admin", store);
    expect(await screen.findByText(/The dashboard is for admins/)).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("shows the coverage gaps with links to those problems", async () => {
    open("/app/admin");
    expect(
      await screen.findByRole("heading", { name: "Where the engine struggles" }),
    ).toBeInTheDocument();
    const gaps = screen.getByRole("region", { name: "Where the engine struggles" });
    expect(within(gaps).getByRole("link", { name: "Not tagged", hidden: true })).toHaveAttribute(
      "href",
      "/app/history?topic=untagged&verification=unverified",
    );
    expect(screen.getByRole("heading", { name: "By grade level" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "By difficulty" })).toBeInTheDocument();
  });

  it("if the charts fail, the headline numbers still show", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    const store = {
      ...sampleDashboard(ROWS),
      breakdown: () => Promise.reject(new DashboardError("failed", "down")),
    };
    open("/app/admin", store);
    expect(await screen.findByRole("alert")).toHaveTextContent(/charts couldn’t be loaded/);
    expect(stat("Problems asked")).toBe("5");
  });
});
