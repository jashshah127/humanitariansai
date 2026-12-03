// Turns dashboard_breakdown rows into what the bar charts draw.
import { UNTAGGED_VALUE } from "../../api/dashboard.ts";
import type { BreakdownRow } from "../../api/dashboard.ts";
import { historyLink } from "./links.ts";

export interface ChartRow {
  label: string;
  verified: number;
  needs_review: number;
  unverified: number;
  total: number;
  /** Where clicking the bar (or the table link) goes. No link when the logs page can't filter by it. */
  href?: string;
}

export const COVERAGE_GAP_LIMIT = 8;
export const NOT_TAGGED_LABEL = "Not tagged";

const counts = (r: BreakdownRow) => ({
  verified: r.verified,
  needs_review: r.needs_review,
  unverified: r.unverified,
  total: r.total,
});

/**
 * Coverage gaps: topics with the most unverified answers first (usually no formula card covers
 * them, so that's where new cards help most). Topics with none are left out. Each bar links to
 * that topic's unverified problems.
 */
export function coverageGapRows(topics: BreakdownRow[], limit = COVERAGE_GAP_LIMIT): ChartRow[] {
  return topics
    .filter((t) => t.unverified > 0)
    .sort(
      (a, b) =>
        b.unverified - a.unverified || b.total - a.total || a.value.localeCompare(b.value),
    )
    .slice(0, limit)
    .map((t) => ({
      label: t.value === UNTAGGED_VALUE ? NOT_TAGGED_LABEL : t.value,
      ...counts(t),
      // "untagged" is also the logs page's own value for its "Not tagged" topic filter.
      href: historyLink({ topic: t.value, verification: "unverified" }),
    }));
}

/**
 * Rows in a fixed order (e.g. high school → graduate) rather than by size, so the chart reads
 * left to right like a scale. Values the order doesn't know go after it, "Not tagged" last.
 */
export function orderedRows(
  rows: BreakdownRow[],
  order: readonly string[],
  labels: Record<string, string>,
): ChartRow[] {
  const rank = (v: string) => {
    if (v === UNTAGGED_VALUE) return order.length + 1;
    const i = order.indexOf(v);
    return i === -1 ? order.length : i;
  };
  return [...rows]
    .sort((a, b) => rank(a.value) - rank(b.value) || a.value.localeCompare(b.value))
    .map((r) => ({
      label: r.value === UNTAGGED_VALUE ? NOT_TAGGED_LABEL : (labels[r.value] ?? r.value),
      ...counts(r),
    }));
}