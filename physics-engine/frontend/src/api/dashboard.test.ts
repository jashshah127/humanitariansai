import { describe, expect, it, vi } from "vitest";
import type { SupabaseClient } from "@supabase/supabase-js";
import {
  DashboardError,
  lastDays,
  MEANING_MAX_ROWS,
  MEANING_MIN_SIMILARITY,
  pickDashboardStore,
  sampleDashboard,
  supabaseDashboard,
  UNTAGGED_VALUE,
} from "./dashboard.ts";
import type { SampleRow } from "./dashboard.ts";

const RANGE = { from: "2026-11-01T00:00:00.000Z", to: "2026-12-01T00:00:00.000Z" };

/** A Supabase client whose rpc() answers with `reply`. */
function fakeClient(reply: { data?: unknown; error?: { code?: string; message: string } | null }) {
  const rpc = vi.fn().mockResolvedValue({ data: reply.data ?? null, error: reply.error ?? null });
  return { client: { rpc } as unknown as SupabaseClient, rpc };
}

async function errorFrom(p: Promise<unknown>): Promise<DashboardError> {
  try {
    await p;
  } catch (e) {
    if (e instanceof DashboardError) return e;
    throw e;
  }
  throw new Error("expected the call to fail");
}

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
    created_at: "2026-11-15T10:00:00Z",
    ...patch,
  };
}

describe("lastDays", () => {
  it("ends now and starts the given number of days earlier", () => {
    const now = new Date("2026-12-02T12:00:00Z");
    expect(lastDays(30, now)).toEqual({
      from: "2026-11-02T12:00:00.000Z",
      to: "2026-12-02T12:00:00.000Z",
    });
  });
});

describe("supabaseDashboard", () => {
  it("summary sends the range and turns the single row into numbers", async () => {
    const { client, rpc } = fakeClient({
      data: [
        {
          total: "7",
          verified: 4,
          needs_review: 1,
          unverified: 2,
          tagged: 6,
          untagged: 1,
          awaiting_review: 2,
          not_embedded: 0,
        },
      ],
    });
    const s = await supabaseDashboard(client).summary(RANGE);
    expect(rpc).toHaveBeenCalledWith("dashboard_summary", { p_from: RANGE.from, p_to: RANGE.to });
    expect(s).toEqual({
      total: 7,
      verified: 4,
      needs_review: 1,
      unverified: 2,
      tagged: 6,
      untagged: 1,
      awaiting_review: 2,
      not_embedded: 0,
    });
  });

  it("summary falls back to zeros when no row comes back", async () => {
    const { client } = fakeClient({ data: [] });
    const s = await supabaseDashboard(client).summary(RANGE);
    expect(s.total).toBe(0);
  });

  it("breakdown sends the dimension", async () => {
    const { client, rpc } = fakeClient({
      data: [{ value: "untagged", total: 1, verified: 0, needs_review: 0, unverified: 1 }],
    });
    const rows = await supabaseDashboard(client).breakdown("topic", RANGE);
    expect(rpc).toHaveBeenCalledWith("dashboard_breakdown", {
      p_dimension: "topic",
      p_from: RANGE.from,
      p_to: RANGE.to,
    });
    expect(rows[0]?.value).toBe(UNTAGGED_VALUE);
  });

  it("most-asked by meaning sends the fixed similarity and row cap", async () => {
    const { client, rpc } = fakeClient({ data: [] });
    await supabaseDashboard(client).mostAskedByMeaning(RANGE, 5);
    expect(rpc).toHaveBeenCalledWith("dashboard_most_asked_by_meaning", {
      p_from: RANGE.from,
      p_to: RANGE.to,
      p_limit: 5,
      p_min_similarity: MEANING_MIN_SIMILARITY,
      p_max_rows: MEANING_MAX_ROWS,
    });
  });

  it("maps 42501 to 'denied'", async () => {
    const { client } = fakeClient({ error: { code: "42501", message: "admins only" } });
    const e = await errorFrom(supabaseDashboard(client).summary(RANGE));
    expect(e.kind).toBe("denied");
  });

  it("maps 22023 to 'bad_request' and keeps the database's message", async () => {
    const { client } = fakeClient({
      error: { code: "22023", message: "p_from must be before p_to" },
    });
    const e = await errorFrom(supabaseDashboard(client).mostAskedByCard(RANGE));
    expect(e.kind).toBe("bad_request");
    expect(e.message).toBe("p_from must be before p_to");
  });

  it("maps anything else to 'failed'", async () => {
    const { client } = fakeClient({ error: { message: "network down" } });
    const e = await errorFrom(supabaseDashboard(client).breakdown("difficulty", RANGE));
    expect(e.kind).toBe("failed");
  });
});

describe("sampleDashboard", () => {
  const rows = [
    row(1, { matched_card: "ATWOOD", meaning: "atwood", created_at: "2026-11-10T10:00:00Z" }),
    row(2, { matched_card: "ATWOOD", meaning: "atwood", created_at: "2026-11-12T10:00:00Z" }),
    row(3, {
      topic: null,
      subtopic: null,
      verification: "unverified",
      meaning: "other",
      needs_review: true,
    }),
    row(4, { verification: "needs_review", meaning: null }),
    row(5, { created_at: "2026-10-01T10:00:00Z" }), // outside RANGE
  ];

  it("summary counts only rows in the range", async () => {
    const s = await sampleDashboard(rows).summary(RANGE);
    expect(s).toEqual({
      total: 4,
      verified: 2,
      needs_review: 1,
      unverified: 1,
      tagged: 3,
      untagged: 1,
      awaiting_review: 1,
      not_embedded: 1, // row 4 has no embedding
    });
  });

  it("the range end is excluded", async () => {
    const atEnd = [row(1, { created_at: RANGE.to })];
    expect((await sampleDashboard(atEnd).summary(RANGE)).total).toBe(0);
  });

  it("breakdown reports empty values as 'untagged', biggest first", async () => {
    const b = await sampleDashboard(rows).breakdown("subtopic", RANGE);
    expect(b.map((g) => [g.value, g.total])).toEqual([
      ["Mechanics / Dynamics", 3],
      [UNTAGGED_VALUE, 1],
    ]);
    expect(b[1]?.unverified).toBe(1);
  });

  it("most-asked by card skips problems with no card", async () => {
    const m = await sampleDashboard(rows).mostAskedByCard(RANGE);
    expect(m).toEqual([
      { matched_card: "ATWOOD", topic: "Mechanics", subtopic: "Dynamics", total: 2 },
    ]);
  });

  it("most-asked by meaning skips problems with no embedding and picks the oldest as example", async () => {
    const m = await sampleDashboard(rows).mostAskedByMeaning(RANGE);
    expect(m.map((g) => [g.group_size, g.example_text])).toEqual([
      [2, "problem 1"],
      [1, "problem 3"],
    ]);
  });

  it("refuses non-admins like the database", async () => {
    const e = await errorFrom(sampleDashboard(rows, { admin: false }).summary(RANGE));
    expect(e.kind).toBe("denied");
  });

  it("refuses a backwards range and a bad limit", async () => {
    const store = sampleDashboard(rows);
    const backwards = { from: RANGE.to, to: RANGE.from };
    expect((await errorFrom(store.summary(backwards))).kind).toBe("bad_request");
    expect((await errorFrom(store.mostAskedByCard(RANGE, 0))).kind).toBe("bad_request");
  });

  it("default sample rows fill the default 30-day range", async () => {
    const s = await sampleDashboard().summary(lastDays());
    expect(s.total).toBeGreaterThan(0);
    expect(s.untagged).toBeGreaterThan(0);
  });
});

describe("pickDashboardStore", () => {
  // The live dashboard once showed made-up numbers because sample data was the default.
  it("uses the real database when nothing is set", async () => {
    const { client, rpc } = fakeClient({ data: [{ total: 0 }] });
    await pickDashboardStore(undefined, client).summary(RANGE);
    await pickDashboardStore("", client).summary(RANGE);
    expect(rpc).toHaveBeenCalledTimes(2);
  });

  it("uses sample data only when asked for by name", async () => {
    const { client, rpc } = fakeClient({ data: [] });
    const s = await pickDashboardStore("sample", client).summary(lastDays(3650));
    expect(rpc).not.toHaveBeenCalled();
    expect(s.total).toBeGreaterThan(0);
  });

  it("fails plainly, never with sample data, when the build has no Supabase settings", async () => {
    const e = await errorFrom(pickDashboardStore(undefined, null).summary(RANGE));
    expect(e.message).toMatch(/isn’t connected/);
  });
});
