import { describe, expect, it } from "vitest";
import type { BreakdownRow } from "../../api/dashboard.ts";
import { coverageGapRows, NOT_TAGGED_LABEL, orderedRows } from "./chartRows.ts";
import { historyLink } from "./links.ts";

const r = (
  value: string,
  verified: number,
  needs_review: number,
  unverified: number,
): BreakdownRow => ({
  value,
  verified,
  needs_review,
  unverified,
  total: verified + needs_review + unverified,
});

describe("coverageGapRows", () => {
  const topics = [
    r("Mechanics", 40, 2, 3),
    r("Other", 0, 0, 9),
    r("untagged", 0, 0, 3),
    r("E&M", 10, 0, 0),
  ];

  it("most unverified first, ties by total, topics with none left out", () => {
    expect(coverageGapRows(topics).map((g) => g.label)).toEqual([
      "Other",
      "Mechanics",
      NOT_TAGGED_LABEL,
    ]);
  });

  it("links each bar to that topic's unverified problems", () => {
    const [other, , untagged] = coverageGapRows(topics);
    expect(other?.href).toBe("/app/history?topic=Other&verification=unverified");
    expect(untagged?.href).toBe("/app/history?topic=untagged&verification=unverified");
  });

  it("keeps only the top few", () => {
    expect(coverageGapRows(topics, 1)).toHaveLength(1);
  });
});

describe("orderedRows", () => {
  it("follows the given order, unknown values after, 'Not tagged' last, labels applied", () => {
    const rows = [
      r("untagged", 0, 0, 1),
      r("hard", 1, 0, 0),
      r("weird", 1, 0, 0),
      r("easy", 5, 0, 0),
    ];
    const out = orderedRows(rows, ["easy", "medium", "hard"], { easy: "Easy", hard: "Hard" });
    expect(out.map((x) => x.label)).toEqual(["Easy", "Hard", "weird", NOT_TAGGED_LABEL]);
    expect(out.every((x) => x.href === undefined)).toBe(true);
  });
});

describe("historyLink", () => {
  it("encodes filters and gives the plain page when there are none", () => {
    expect(historyLink({})).toBe("/app/history");
    expect(historyLink({ topic: "E&M", verification: "unverified" })).toBe(
      "/app/history?topic=E%26M&verification=unverified",
    );
  });
});
