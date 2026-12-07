import { fireEvent, render, screen, within } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DashboardError, sampleDashboard } from "../../api/dashboard.ts";
import type { DashboardStore, SampleRow } from "../../api/dashboard.ts";
import type { CardNames } from "./cards.ts";
import { MostAsked } from "./MostAsked.tsx";

afterEach(() => vi.restoreAllMocks());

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
    created_at: hoursAgo(5 + n),
    ...patch,
  };
}

// Atwood x2 (same meaning), projectile x1 (card has no name on the server), one unsolved
// problem with an embedding, one with none.
const ROWS = [
  row(1, { matched_card: "MECH-DYN-ATWOOD", meaning: "atwood" }),
  // The older of the two, so it is the group's example (as in the database).
  row(2, {
    matched_card: "MECH-DYN-ATWOOD",
    meaning: "atwood",
    problem_text: "Two masses on a pulley",
  }),
  row(3, {
    matched_card: "MECH-KIN-PROJ",
    meaning: "projectile",
    topic: "Mechanics",
    subtopic: "Kinematics",
  }),
  row(4, { verification: "unverified", meaning: "well", topic: null, subtopic: null }),
  row(5, { verification: "unverified" }),
];

const NAMES = () => Promise.resolve<CardNames>({ "MECH-DYN-ATWOOD": "Atwood machine" });

function open({
  store = sampleDashboard(ROWS),
  total = ROWS.length,
  notEmbedded = 0,
  loadCardNames = NAMES,
}: {
  store?: DashboardStore;
  total?: number;
  notEmbedded?: number;
  loadCardNames?: () => Promise<CardNames>;
} = {}) {
  const router = createMemoryRouter(
    [
      {
        path: "/app/admin",
        element: (
          <MostAsked
            store={store}
            days={30}
            total={total}
            notEmbedded={notEmbedded}
            loadCardNames={loadCardNames}
          />
        ),
      },
      { path: "/app/history/:id", element: <p>detail</p> },
    ],
    { initialEntries: ["/app/admin"] },
  );
  render(<RouterProvider router={router} />);
  return router;
}

const items = async () => within(await screen.findByRole("list")).getAllByRole("listitem");

describe("MostAsked", () => {
  it("starts by formula card, with names from the engine and ids as a fallback", async () => {
    open();
    const [first, second] = await items();
    expect(first).toHaveTextContent("Atwood machine");
    expect(first).toHaveTextContent("2 times");
    expect(second).toHaveTextContent("MECH-KIN-PROJ");
    expect(second).toHaveTextContent("1 time");
    expect(screen.getByRole("button", { name: "By formula card" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });

  it("if the card names can't be fetched, shows ids instead of an error", async () => {
    vi.spyOn(console, "warn").mockImplementation(() => {});
    open({ loadCardNames: () => Promise.reject(new Error("down")) });
    const [first] = await items();
    expect(first).toHaveTextContent("MECH-DYN-ATWOOD");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("by meaning: groups include unsolved problems and link to an example", async () => {
    open();
    await items();
    fireEvent.click(screen.getByRole("button", { name: "By meaning" }));
    expect(await screen.findByRole("link", { name: "Two masses on a pulley" })).toHaveAttribute(
      "href",
      "/app/history/00000000-0000-4000-8000-000000000002",
    );
    const list = await items();
    expect(list).toHaveLength(3); // atwood, projectile, well; row 5 has no embedding
    expect(list[0]).toHaveTextContent("2 times");
    expect(screen.queryByText(/Only the newest/)).not.toBeInTheDocument();
  });

  it("says when grouping covers only the newest problems", async () => {
    open({ total: 2500 });
    await items();
    fireEvent.click(screen.getByRole("button", { name: "By meaning" }));
    expect(await screen.findByText(/Only the newest 1,000 of 2,500 problems/)).toBeInTheDocument();
  });

  it("says how many problems without an embedding are left out", async () => {
    open({ notEmbedded: 1 });
    await items();
    fireEvent.click(screen.getByRole("button", { name: "By meaning" }));
    expect(
      await screen.findByText(/1 problem without an embedding yet is left out/),
    ).toBeInTheDocument();
  });

  it("says nothing about embeddings when none are missing", async () => {
    open();
    await items();
    fireEvent.click(screen.getByRole("button", { name: "By meaning" }));
    await screen.findByRole("link", { name: "Two masses on a pulley" });
    expect(screen.queryByText(/without an embedding/)).not.toBeInTheDocument();
  });

  it("an empty range says so", async () => {
    open({ store: sampleDashboard([]) });
    expect(
      await screen.findByText(/No problems were solved with a formula card/),
    ).toBeInTheDocument();
  });

  it("a failed load offers a retry that works", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    const good = sampleDashboard(ROWS);
    const mostAskedByCard = vi
      .fn<DashboardStore["mostAskedByCard"]>()
      .mockRejectedValueOnce(new DashboardError("failed", "down"))
      .mockImplementation((r, l) => good.mostAskedByCard(r, l));
    open({ store: { ...good, mostAskedByCard } });
    expect(await screen.findByRole("alert")).toHaveTextContent(/couldn’t be loaded/);
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await items()).toHaveLength(2);
  });
});
