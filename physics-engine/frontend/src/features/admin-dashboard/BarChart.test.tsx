import { act, render, screen, within } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { BarChart } from "./BarChart.tsx";
import type { BarConfig } from "./chartjs.ts";
import type { ChartRow } from "./chartRows.ts";

// jsdom has no canvas: replace Chart.js and check what it is asked to draw.
const mocks = vi.hoisted(() => ({ createBarChart: vi.fn(), destroy: vi.fn() }));
vi.mock("./chartjs.ts", () => ({ createBarChart: mocks.createBarChart }));

beforeEach(() => {
  mocks.destroy.mockReset();
  mocks.createBarChart.mockReset();
  mocks.createBarChart.mockImplementation(() => ({ destroy: mocks.destroy }));
});

const ROWS: ChartRow[] = [
  {
    label: "Other",
    verified: 0,
    needs_review: 1,
    unverified: 9,
    total: 10,
    href: "/app/history?topic=Other",
  },
  { label: "Mechanics", verified: 40, needs_review: 2, unverified: 3, total: 45 },
];

function open(rows: ChartRow[] = ROWS) {
  const router = createMemoryRouter(
    [
      { path: "/app/admin", element: <BarChart title="Coverage gaps" rows={rows} /> },
      { path: "/app/history", element: <p>history</p> },
    ],
    { initialEntries: ["/app/admin"] },
  );
  const view = render(<RouterProvider router={router} />);
  return { router, view };
}

const lastConfig = () => mocks.createBarChart.mock.calls.at(-1)?.[1] as BarConfig;

describe("BarChart", () => {
  it("asks Chart.js for stacked horizontal bars with one series per badge", () => {
    open();
    const config = lastConfig();
    expect(config.data.labels).toEqual(["Other", "Mechanics"]);
    expect(config.data.datasets.map((d) => d.label)).toEqual([
      "Verified",
      "Needs review",
      "Unverified",
    ]);
    expect(config.data.datasets[2]?.data).toEqual([9, 3]);
    expect(config.options?.indexAxis).toBe("y");
  });

  it("describes the canvas for screen readers and points to the table", () => {
    open();
    expect(
      screen.getByRole("img", { name: /Coverage gaps\. The same numbers are in the table/ }),
    ).toBeInTheDocument();
  });

  it("has a table with the same numbers, linking rows that have an href", () => {
    open();
    const table = screen.getByRole("table", { hidden: true });
    expect(within(table).getByRole("link", { name: "Other", hidden: true })).toHaveAttribute(
      "href",
      "/app/history?topic=Other",
    );
    expect(within(table).queryByRole("link", { name: "Mechanics", hidden: true })).toBeNull();
    expect(within(table).getByText("45")).toBeInTheDocument();
  });

  it("clicking a bar with an href opens it; a bar without one does nothing", () => {
    const { router } = open();
    const onClick = lastConfig().options?.onClick as unknown as (
      e: unknown,
      elements: { index: number }[],
    ) => void;
    act(() => onClick({}, [{ index: 1 }]));
    expect(router.state.location.pathname).toBe("/app/admin");
    act(() => onClick({}, [{ index: 0 }]));
    expect(router.state.location.pathname).toBe("/app/history");
    expect(router.state.location.search).toBe("?topic=Other");
  });

  it("frees the chart when it goes away", () => {
    const { view } = open();
    view.unmount();
    expect(mocks.destroy).toHaveBeenCalled();
  });

  it("still shows the table when the browser can't draw", () => {
    mocks.createBarChart.mockImplementation(() => null);
    open();
    expect(screen.getByRole("table", { hidden: true })).toBeInTheDocument();
  });
});
