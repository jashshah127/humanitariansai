// Admin dashboard data: the summary functions in
//   supabase/migrations/20261130120000_dashboard_functions.sql
//   supabase/migrations/20261130150000_most_asked_by_meaning.sql
// (docs/admin-dashboard-design.md, section 5).
//
// The database does all the counting, over EVERY row in the date range (unlike the history page,
// which loads only the newest 500), and enforces the rules:
//   - only admins get past the check; anyone else, signed-out included, gets error 42501
//   - bad inputs are refused with 22023: a bug on our side, not something the admin can fix
// Ranges are [from, to). created_at is rounded to the hour, so finer ranges mean nothing.
// Functions return numbers only, except most-asked-by-meaning, which returns one example text
// per group (admins can read every row anyway).
import type { SupabaseClient } from "@supabase/supabase-js";
import { supabase } from "./supabase.ts";

// ---------------------------------------------------------------- types

export interface DateRange {
  /** ISO timestamp, included. */
  from: string;
  /** ISO timestamp, excluded. */
  to: string;
}

export const DEFAULT_RANGE_DAYS = 30;

/** The last `days` days, ending now. The database's own default is the same 30 days. */
export function lastDays(days: number = DEFAULT_RANGE_DAYS, now: Date = new Date()): DateRange {
  const from = new Date(now.getTime() - days * 24 * 60 * 60 * 1000);
  return { from: from.toISOString(), to: now.toISOString() };
}

/** dashboard_summary: section 1, headline numbers. */
export interface DashboardSummary {
  total: number;
  verified: number;
  needs_review: number;
  unverified: number;
  /** Rows with a topic. tagged + untagged = total. */
  tagged: number;
  untagged: number;
  /** Rows with the review flag set (the history page's "needs review" filter). */
  awaiting_review: number;
  /** No embedding yet: left out of "most asked by meaning" until backfilled. */
  not_embedded: number;
}

/** The columns dashboard_breakdown can group by. Same list as the function's own check. */
export const BREAKDOWN_DIMENSIONS = [
  "topic",
  "subtopic",
  "grade_level",
  "difficulty",
  "verification",
] as const;
export type BreakdownDimension = (typeof BREAKDOWN_DIMENSIONS)[number];

/** The value the database gives rows with nothing in the chosen column. Counted, never dropped. */
export const UNTAGGED_VALUE = "untagged";

/** dashboard_breakdown: one bar. For "subtopic", value is "Topic / Subtopic". */
export interface BreakdownRow {
  value: string;
  total: number;
  verified: number;
  needs_review: number;
  unverified: number;
}

/** dashboard_most_asked: section 2 v1. Card names come from GET /cards; the page looks them up. */
export interface MostAskedByCard {
  matched_card: string;
  topic: string | null;
  subtopic: string | null;
  total: number;
}

/** dashboard_most_asked_by_meaning: section 2 v2. One group of near-identical problems. */
export interface MostAskedByMeaning {
  representative_id: string; // uuid; links to /app/history/:id
  example_text: string;
  topic: string | null;
  subtopic: string | null;
  group_size: number;
}

export const MOST_ASKED_LIMIT = 10;
/** Stricter than the 0.75 used by "find similar": a group should be the same question. */
export const MEANING_MIN_SIMILARITY = 0.85;
/**
 * The by-meaning grouping compares every pair of problems, so its time grows with the square of
 * the count (about 1.8 s for 1,000). It reads at most this many, newest first. When the range
 * holds more, the ranking covers only the newest MEANING_MAX_ROWS: the page must say so.
 * Don't raise it casually: Supabase stops slow requests after a few seconds.
 */
export const MEANING_MAX_ROWS = 1000;

export type DashboardErrorKind = "denied" | "bad_request" | "failed";

/** A refused or failed dashboard call. `kind` decides what the page shows. */
export class DashboardError extends Error {
  readonly kind: DashboardErrorKind;
  constructor(kind: DashboardErrorKind, message: string) {
    super(message);
    this.name = "DashboardError";
    this.kind = kind;
  }
}

export interface DashboardStore {
  summary(range: DateRange): Promise<DashboardSummary>;
  /** Biggest first, then by value. */
  breakdown(dimension: BreakdownDimension, range: DateRange): Promise<BreakdownRow[]>;
  /** Most-used formula cards, biggest first. Only problems the engine solved. */
  mostAskedByCard(range: DateRange, limit?: number): Promise<MostAskedByCard[]>;
  /** Biggest group first. Only problems that have an embedding. */
  mostAskedByMeaning(range: DateRange, limit?: number): Promise<MostAskedByMeaning[]>;
}

// ---------------------------------------------------------------- Supabase

function toError(error: { code?: string; message: string }): DashboardError {
  // 42501: not an admin, or not signed in (the functions aren't granted to signed-out visitors).
  if (error.code === "42501")
    return new DashboardError("denied", "Only admins can see the dashboard.");
  // 22023: the function refused our input (range, dimension, limit). A bug, so keep the detail.
  if (error.code === "22023") return new DashboardError("bad_request", error.message);
  return new DashboardError("failed", error.message);
}

/** bigint columns can arrive as strings depending on the client; make them numbers either way. */
const num = (v: unknown): number => Number(v ?? 0);

const ZERO_SUMMARY: DashboardSummary = {
  total: 0,
  verified: 0,
  needs_review: 0,
  unverified: 0,
  tagged: 0,
  untagged: 0,
  awaiting_review: 0,
  not_embedded: 0,
};

type Row = Record<string, unknown>;

export function supabaseDashboard(client: SupabaseClient): DashboardStore {
  async function call(fn: string, args: Record<string, unknown>): Promise<Row[]> {
    const { data, error } = await client.rpc(fn, args);
    if (error) throw toError(error);
    return (data ?? []) as Row[];
  }
  const dates = (r: DateRange) => ({ p_from: r.from, p_to: r.to });

  return {
    async summary(range) {
      // A count always returns one row, even over no problems; zeros are the safe fallback.
      const [row] = await call("dashboard_summary", dates(range));
      if (!row) return { ...ZERO_SUMMARY };
      return {
        total: num(row.total),
        verified: num(row.verified),
        needs_review: num(row.needs_review),
        unverified: num(row.unverified),
        tagged: num(row.tagged),
        untagged: num(row.untagged),
        awaiting_review: num(row.awaiting_review),
        not_embedded: num(row.not_embedded),
      };
    },
    async breakdown(dimension, range) {
      const rows = await call("dashboard_breakdown", { p_dimension: dimension, ...dates(range) });
      return rows.map((r) => ({
        value: String(r.value),
        total: num(r.total),
        verified: num(r.verified),
        needs_review: num(r.needs_review),
        unverified: num(r.unverified),
      }));
    },
    async mostAskedByCard(range, limit = MOST_ASKED_LIMIT) {
      const rows = await call("dashboard_most_asked", { ...dates(range), p_limit: limit });
      return rows.map((r) => ({
        matched_card: String(r.matched_card),
        topic: (r.topic as string | null) ?? null,
        subtopic: (r.subtopic as string | null) ?? null,
        total: num(r.total),
      }));
    },
    async mostAskedByMeaning(range, limit = MOST_ASKED_LIMIT) {
      const rows = await call("dashboard_most_asked_by_meaning", {
        ...dates(range),
        p_limit: limit,
        p_min_similarity: MEANING_MIN_SIMILARITY,
        p_max_rows: MEANING_MAX_ROWS,
      });
      return rows.map((r) => ({
        representative_id: String(r.representative_id),
        example_text: String(r.example_text),
        topic: (r.topic as string | null) ?? null,
        subtopic: (r.subtopic as string | null) ?? null,
        group_size: num(r.group_size),
      }));
    },
  };
}

// ---------------------------------------------------------------- sample data

/** The columns the sample store counts over. `meaning` stands in for the embedding: same key, same group. */
export interface SampleRow {
  id: string;
  problem_text: string;
  topic: string | null;
  subtopic: string | null;
  grade_level: string | null;
  difficulty: string | null;
  verification: "verified" | "needs_review" | "unverified";
  needs_review: boolean;
  matched_card: string | null;
  /** null: no embedding yet, so left out of the by-meaning groups (as in the database). */
  meaning: string | null;
  created_at: string;
}

/** An hour `hoursAgo` before now, rounded down to the hour like the real log. */
function hoursAgo(hours: number, now: Date = new Date()): string {
  const d = new Date(now.getTime() - hours * 60 * 60 * 1000);
  d.setUTCMinutes(0, 0, 0);
  return d.toISOString();
}

function sampleRows(now: Date = new Date()): SampleRow[] {
  const base = { needs_review: false, matched_card: null, meaning: null };
  const id = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
  return [
    {
      ...base,
      id: id(1),
      problem_text:
        "Two blocks of 4 kg and 6 kg hang over a frictionless pulley. Find the acceleration.",
      topic: "Mechanics",
      subtopic: "Dynamics",
      grade_level: "intro_undergrad",
      difficulty: "easy",
      verification: "verified",
      matched_card: "MECH-DYN-ATWOOD",
      meaning: "atwood",
      created_at: hoursAgo(5, now),
    },
    {
      ...base,
      id: id(2),
      problem_text: "Atwood machine with masses 3 kg and 5 kg. What is a?",
      topic: "Mechanics",
      subtopic: "Dynamics",
      grade_level: "high_school",
      difficulty: "easy",
      verification: "verified",
      matched_card: "MECH-DYN-ATWOOD",
      meaning: "atwood",
      created_at: hoursAgo(30, now),
    },
    {
      ...base,
      id: id(3),
      problem_text: "Masses of 2 kg and 7 kg on a pulley. Find the tension.",
      topic: "Mechanics",
      subtopic: "Dynamics",
      grade_level: "high_school",
      difficulty: "easy",
      verification: "verified",
      matched_card: "MECH-DYN-ATWOOD",
      meaning: "atwood",
      created_at: hoursAgo(70, now),
    },
    {
      ...base,
      id: id(4),
      problem_text: "A ball is thrown at 20 m/s at 30 degrees. How far does it go?",
      topic: "Mechanics",
      subtopic: "Kinematics",
      grade_level: "high_school",
      difficulty: "easy",
      verification: "verified",
      matched_card: "MECH-KIN-PROJECTILE",
      meaning: "projectile",
      created_at: hoursAgo(12, now),
    },
    {
      ...base,
      id: id(5),
      problem_text: "Projectile launched at 15 m/s, 45 degrees. Find the range.",
      topic: "Mechanics",
      subtopic: "Kinematics",
      grade_level: "high_school",
      difficulty: "easy",
      verification: "verified",
      matched_card: "MECH-KIN-PROJECTILE",
      meaning: "projectile",
      created_at: hoursAgo(100, now),
    },
    {
      ...base,
      id: id(6),
      problem_text: "Two point charges of 3 microcoulombs are 0.05 m apart. Find the force.",
      topic: "E&M",
      subtopic: "Electrostatics",
      grade_level: "intro_undergrad",
      difficulty: "easy",
      verification: "verified",
      matched_card: "EM-ES-COULOMB",
      meaning: "coulomb",
      created_at: hoursAgo(48, now),
    },
    {
      ...base,
      id: id(7),
      problem_text: "A 0.5 kg mass on a spring with damping 1.2 kg/s. Find the damped frequency.",
      topic: "Mechanics",
      subtopic: "Vibrations and Waves",
      grade_level: "upper_undergrad",
      difficulty: "medium",
      verification: "needs_review",
      needs_review: true,
      meaning: "damped",
      created_at: hoursAgo(20, now),
    },
    {
      ...base,
      id: id(8),
      problem_text: "Find the energy levels of an electron in a 1D infinite well of width 1 nm.",
      topic: "Other",
      subtopic: "Other",
      grade_level: "upper_undergrad",
      difficulty: "medium",
      verification: "unverified",
      needs_review: true,
      meaning: "well",
      created_at: hoursAgo(60, now),
    },
    {
      ...base,
      id: id(9),
      problem_text: "Particle in a box, L = 2 nm. What is the ground-state energy?",
      topic: "Other",
      subtopic: "Other",
      grade_level: "upper_undergrad",
      difficulty: "medium",
      verification: "unverified",
      meaning: "well",
      created_at: hoursAgo(150, now),
    },
    {
      ...base,
      id: id(10),
      problem_text: "A gas expands at constant pressure from 2 L to 5 L. Find the work done.",
      topic: "Thermodynamics",
      subtopic: "Laws",
      grade_level: "intro_undergrad",
      difficulty: "easy",
      verification: "unverified",
      meaning: "gas-work",
      created_at: hoursAgo(200, now),
    },
    {
      ...base,
      id: id(11),
      problem_text: "A solenoid has 500 turns per metre and carries 2 A. Find B inside.",
      topic: null,
      subtopic: null,
      grade_level: null,
      difficulty: null,
      verification: "unverified",
      created_at: hoursAgo(2, now),
    },
    // Older than 30 days: inside a wider range only.
    {
      ...base,
      id: id(12),
      problem_text: "A car accelerates from rest at 3 m/s² for 4 s. How far does it go?",
      topic: "Mechanics",
      subtopic: "Kinematics",
      grade_level: "high_school",
      difficulty: "easy",
      verification: "verified",
      matched_card: "MECH-KIN-SUVAT",
      meaning: "suvat",
      created_at: hoursAgo(24 * 40, now),
    },
  ];
}

const byCountThenValue =
  <T>(count: (x: T) => number, key: (x: T) => string) =>
  (a: T, b: T) =>
    count(b) - count(a) || key(a).localeCompare(key(b));

/**
 * In-memory store for building and testing the page. Mimics the database: the admin check,
 * the range and input checks, "untagged" for empty values, and the same ordering.
 * Default rows are dated relative to now, so the default 30-day range always has data.
 */
export function sampleDashboard(
  rows: SampleRow[] = sampleRows(),
  { admin = true }: { admin?: boolean } = {},
): DashboardStore {
  function inRange(range: DateRange): SampleRow[] {
    if (!admin) throw new DashboardError("denied", "Only admins can see the dashboard.");
    if (!(range.from < range.to)) {
      throw new DashboardError("bad_request", "p_from must be before p_to");
    }
    const from = Date.parse(range.from);
    const to = Date.parse(range.to);
    return rows.filter((r) => {
      const t = Date.parse(r.created_at);
      return t >= from && t < to;
    });
  }
  function checkLimit(limit: number) {
    if (!Number.isInteger(limit) || limit < 1 || limit > 100) {
      throw new DashboardError("bad_request", "p_limit must be between 1 and 100");
    }
  }
  const run = <T>(f: () => T): Promise<T> => {
    try {
      return Promise.resolve(f());
    } catch (e) {
      return Promise.reject(e instanceof Error ? e : new Error(String(e)));
    }
  };

  return {
    summary: (range) =>
      run(() => {
        const rs = inRange(range);
        const count = (p: (r: SampleRow) => boolean) => rs.filter(p).length;
        return {
          total: rs.length,
          verified: count((r) => r.verification === "verified"),
          needs_review: count((r) => r.verification === "needs_review"),
          unverified: count((r) => r.verification === "unverified"),
          tagged: count((r) => r.topic !== null),
          untagged: count((r) => r.topic === null),
          awaiting_review: count((r) => r.needs_review),
          not_embedded: count((r) => r.meaning === null),
        };
      }),

    breakdown: (dimension, range) =>
      run(() => {
        if (!BREAKDOWN_DIMENSIONS.includes(dimension)) {
          throw new DashboardError("bad_request", "p_dimension is not an allowed column");
        }
        const valueOf = (r: SampleRow): string | null =>
          dimension === "subtopic"
            ? r.topic !== null && r.subtopic !== null
              ? `${r.topic} / ${r.subtopic}`
              : null
            : r[dimension];
        const groups = new Map<string, BreakdownRow>();
        for (const r of inRange(range)) {
          const value = valueOf(r) ?? UNTAGGED_VALUE;
          const g = groups.get(value) ?? {
            value,
            total: 0,
            verified: 0,
            needs_review: 0,
            unverified: 0,
          };
          g.total += 1;
          g[r.verification] += 1;
          groups.set(value, g);
        }
        return [...groups.values()].sort(
          byCountThenValue(
            (g) => g.total,
            (g) => g.value,
          ),
        );
      }),

    mostAskedByCard: (range, limit = MOST_ASKED_LIMIT) =>
      run(() => {
        checkLimit(limit);
        const groups = new Map<string, MostAskedByCard>();
        for (const r of inRange(range)) {
          if (r.matched_card === null) continue;
          const g = groups.get(r.matched_card) ?? {
            matched_card: r.matched_card,
            topic: r.topic,
            subtopic: r.subtopic,
            total: 0,
          };
          g.total += 1;
          groups.set(r.matched_card, g);
        }
        return [...groups.values()]
          .sort(
            byCountThenValue(
              (g) => g.total,
              (g) => g.matched_card,
            ),
          )
          .slice(0, limit);
      }),

    mostAskedByMeaning: (range, limit = MOST_ASKED_LIMIT) =>
      run(() => {
        checkLimit(limit);
        const embedded = inRange(range)
          .filter((r) => r.meaning !== null)
          .sort((a, b) => b.created_at.localeCompare(a.created_at))
          .slice(0, MEANING_MAX_ROWS);
        const groups = new Map<string, SampleRow[]>();
        for (const r of embedded) {
          const key = r.meaning as string;
          groups.set(key, [...(groups.get(key) ?? []), r]);
        }
        // Biggest group first; ties go to the group whose oldest problem came first (as in the SQL).
        const oldest = (g: SampleRow[]) =>
          g.reduce((a, b) => (a.created_at <= b.created_at ? a : b));
        return [...groups.values()]
          .sort(
            (a, b) =>
              b.length - a.length || oldest(a).created_at.localeCompare(oldest(b).created_at),
          )
          .slice(0, limit)
          .map((g) => {
            const rep = oldest(g);
            return {
              representative_id: rep.id,
              example_text: rep.problem_text,
              topic: rep.topic,
              subtopic: rep.subtopic,
              group_size: g.length,
            };
          });
      }),
  };
}

/** No Supabase settings in this build: every call fails with a plain message. */
function unavailableDashboard(): DashboardStore {
  const fail = () =>
    Promise.reject(new DashboardError("failed", "The dashboard isn’t connected to a database."));
  return { summary: fail, breakdown: fail, mostAskedByCard: fail, mostAskedByMeaning: fail };
}

/**
 * Which store the app uses: the same rule as pickProblemLogStore. The REAL database is the
 * default; sample data only when VITE_HISTORY_SOURCE=sample is set on purpose.
 * It used to be the other way round here, so the live dashboard showed made-up numbers
 * (with no "sample data" note, because that note follows the problem-log store).
 */
export function pickDashboardStore(
  source: string | undefined,
  client: SupabaseClient | null,
): DashboardStore {
  if (source === "sample") return sampleDashboard();
  return client ? supabaseDashboard(client) : unavailableDashboard();
}

export const dashboardStore: DashboardStore = pickDashboardStore(
  import.meta.env.VITE_HISTORY_SOURCE,
  supabase,
);
