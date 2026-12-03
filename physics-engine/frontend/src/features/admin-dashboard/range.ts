// The dashboard's date range, kept in the address bar (?days=7|30|90) like the history page's
// filters, so a view can be bookmarked or shared. Anything else in the URL means the default.
import { DEFAULT_RANGE_DAYS } from "../../api/dashboard.ts";

export const RANGE_OPTIONS = [7, 30, 90] as const;
export type RangeDays = (typeof RANGE_OPTIONS)[number];

export function daysFromParams(p: URLSearchParams): RangeDays {
  const n = Number(p.get("days"));
  return (RANGE_OPTIONS as readonly number[]).includes(n) ? (n as RangeDays) : DEFAULT_DAYS;
}

/** The default is left out, so the plain page has a plain URL. */
export function daysToParams(days: RangeDays): URLSearchParams {
  const p = new URLSearchParams();
  if (days !== DEFAULT_DAYS) p.set("days", String(days));
  return p;
}

const DEFAULT_DAYS = DEFAULT_RANGE_DAYS as RangeDays;
