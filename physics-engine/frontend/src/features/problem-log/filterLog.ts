import type { LogEntry } from "../../api/problemLog.ts";
import {
  normalizeVerification,
  VERIFICATION_STATES,
} from "../../design/components/verification.ts";
import type { VerificationState } from "../../design/components/verification.ts";

export const ALL = "all";
/** Topic filter value for rows the tagger hasn't tagged yet. */
export const UNTAGGED = "untagged";

export interface LogFilters {
  search: string;
  review: "all" | "needs_review" | "reviewed";
  /** ALL, UNTAGGED, or a topic name. */
  topic: string;
  verification: VerificationState | "all";
}

export const NO_LOG_FILTERS: LogFilters = {
  search: "",
  review: "all",
  topic: ALL,
  verification: "all",
};

/** URL parameter names for the filters. The admin dashboard's chart links use the same names. */
export const FILTER_PARAMS = {
  search: "q",
  review: "review",
  topic: "topic",
  verification: "verification",
} as const;

/** Filters from the address bar. Unknown or broken values fall back to "all", never an error. */
export function filtersFromParams(params: URLSearchParams): LogFilters {
  const review = params.get(FILTER_PARAMS.review);
  const verification = params.get(FILTER_PARAMS.verification) ?? "";
  return {
    search: params.get(FILTER_PARAMS.search) ?? "",
    review: review === "needs_review" || review === "reviewed" ? review : "all",
    topic: params.get(FILTER_PARAMS.topic) || ALL,
    verification: (VERIFICATION_STATES as readonly string[]).includes(verification)
      ? (verification as VerificationState)
      : "all",
  };
}

/** Filters for the address bar. Only filters that are set are written: no filters, clean URL. */
export function filtersToParams(f: LogFilters): URLSearchParams {
  const p = new URLSearchParams();
  if (f.search) p.set(FILTER_PARAMS.search, f.search);
  if (f.review !== "all") p.set(FILTER_PARAMS.review, f.review);
  if (f.topic !== ALL) p.set(FILTER_PARAMS.topic, f.topic);
  if (f.verification !== "all") p.set(FILTER_PARAMS.verification, f.verification);
  return p;
}

export function filterLog(rows: LogEntry[], f: LogFilters): LogEntry[] {
  const q = f.search.trim().toLowerCase();
  return rows.filter(
    (r) =>
      (f.review === "all" || r.needs_review === (f.review === "needs_review")) &&
      (f.topic === ALL || (f.topic === UNTAGGED ? !r.topic : r.topic === f.topic)) &&
      (f.verification === "all" || normalizeVerification(r.verification) === f.verification) &&
      (!q || r.problem_text.toLowerCase().includes(q)),
  );
}
