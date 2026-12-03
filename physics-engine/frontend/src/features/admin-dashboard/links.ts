// Links from the dashboard into the problem logs page, already filtered. The parameter names are
// the history page's own (?q=&review=&topic=&verification=). If filterLog.ts gains a helper
// for this, use that instead, so the two can't drift apart.

export function historyLink(filters: {
  topic?: string;
  verification?: string;
  review?: string;
}): string {
  const p = new URLSearchParams();
  if (filters.review) p.set("review", filters.review);
  if (filters.topic) p.set("topic", filters.topic);
  if (filters.verification) p.set("verification", filters.verification);
  const qs = p.toString();
  return qs ? `/app/history?${qs}` : "/app/history";
}
