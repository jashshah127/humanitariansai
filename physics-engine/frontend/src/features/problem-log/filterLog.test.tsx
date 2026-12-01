import { describe, expect, it } from "vitest";
import { ALL, filtersFromParams, filtersToParams, NO_LOG_FILTERS, UNTAGGED } from "./filterLog.ts";
import type { LogFilters } from "./filterLog.ts";

const params = (s: string) => new URLSearchParams(s);

describe("filters in the URL", () => {
  it("an empty URL means no filters, and no filters means an empty URL", () => {
    expect(filtersFromParams(params(""))).toEqual(NO_LOG_FILTERS);
    expect(filtersToParams(NO_LOG_FILTERS).toString()).toBe("");
  });

  it("reads every filter, using the names the dashboard links use", () => {
    expect(
      filtersFromParams(params("q=pulley&review=needs_review&topic=E%26M&verification=unverified")),
    ).toEqual({
      search: "pulley",
      review: "needs_review",
      topic: "E&M",
      verification: "unverified",
    });
  });

  it("writes only the filters that are set", () => {
    const f: LogFilters = { ...NO_LOG_FILTERS, topic: "E&M", verification: "verified" };
    expect(filtersToParams(f).toString()).toBe("topic=E%26M&verification=verified");
  });

  it("survives a round trip", () => {
    const f: LogFilters = {
      search: "two blocks",
      review: "reviewed",
      topic: UNTAGGED,
      verification: "needs_review",
    };
    expect(filtersFromParams(filtersToParams(f))).toEqual(f);
  });

  it("ignores values it doesn't know instead of failing", () => {
    expect(filtersFromParams(params("review=maybe&verification=sorta&topic="))).toEqual({
      ...NO_LOG_FILTERS,
      topic: ALL,
    });
  });

  it("never turns an unknown verification value into 'verified'", () => {
    expect(filtersFromParams(params("verification=Verified")).verification).toBe("all");
  });
});
