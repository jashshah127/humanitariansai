"""
WEEKLY DIGEST -- a short summary of last week's dashboard numbers, saved for admins (plan week 10).

    python3 digest.py                       # last full week (Monday to Sunday, UTC)
    python3 digest.py --week 2026-11-30     # a given week (must be a Monday)
    python3 digest.py --dry-run             # print it; save nothing
    python3 digest.py --plain               # skip the AI; plain summary only

Run once a week (for example Mondays at 06:00 UTC, next to backfill.py). Needs SUPABASE_URL and
SUPABASE_SECRET_KEY; GEMINI_API_KEY for the AI summary.

PRIVACY: the AI is sent the week's NUMBERS and topic / formula-card names only, never a student's
problem text. The database function that supplies them (digest_numbers) returns nothing else.

NEVER FAILS: if the AI is unavailable, out of quota, replies in the wrong shape, or writes a number
that isn't in the data, a plain summary built from the numbers is saved instead (source = "plain").
Running it twice for the same week replaces that week's digest.
"""
import argparse
import datetime as dt
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "engine"))

from classifier import ClassifyError, GeminiClassifierLLM     # noqa: E402
from problem_log import LogError, SupabaseLogStore             # noqa: E402

SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "summary": {"type": "STRING", "description": "Two to four plain sentences for a busy admin."},
        "highlights": {"type": "ARRAY", "items": {"type": "STRING"}, "maxItems": 3},
    },
    "required": ["summary", "highlights"],
}

PROMPT = """You write a short weekly summary for the admins of a physics problem solver for students.
Below are last week's numbers as JSON. Use ONLY these numbers; do not estimate or invent any figure.
"verified" = the engine checked its answer; "unverified" = it could not; "untagged" = no topic yet.
Write 2-4 plain sentences (no jargon, no markdown) and up to 3 short highlights an admin should act on,
for example a topic with many unverified answers, a big change from the previous week, or alerts.

{numbers}"""


class DigestStore(SupabaseLogStore):
    """The log store's REST client, pointed at the digest function and table."""

    def numbers(self, week_start):
        raw = self._call("POST", "rpc/digest_numbers", {"p_week_start": week_start.isoformat()}, "")
        return json.loads(raw)

    def save(self, row):
        self._call("POST", "admin_digests?on_conflict=week_start", row, "resolution=merge-duplicates,return=minimal")


def last_full_week(today=None):
    """Monday of the most recent full week (Mon-Sun) before `today` (UTC)."""
    today = today or dt.datetime.now(dt.timezone.utc).date()
    return today - dt.timedelta(days=today.weekday() + 7)


def plain_summary(n):
    """A summary built from the numbers alone: always works, used whenever the AI can't be."""
    if not n["total"]:
        return f"No problems were saved in the week of {n['week_start']}."
    share = round(100 * n["verified"] / n["total"])
    change = n["total"] - n["previous_week_total"]
    trend = (f"up {change} from the week before" if change > 0 else
             f"down {-change} from the week before" if change < 0 else "the same as the week before")
    parts = [f"{n['total']} problems were saved in the week of {n['week_start']}, {trend}.",
             f"{n['verified']} were verified ({share}%), {n['needs_review']} need review and {n['unverified']} were unverified."]
    if n["top_topics"]:
        t = n["top_topics"][0]
        parts.append(f"The most common topic was {t['topic']} ({t['count']}).")
    if n["alerts"]:
        parts.append(f"{n['alerts']} unverified-spike alert(s) were raised.")
    if n["untagged"]:
        parts.append(f"{n['untagged']} problem(s) are still untagged.")
    return " ".join(parts)


def _numbers_in(value):
    """Every number that appears anywhere in the data, as text (so "12" and "12.0" both match 12)."""
    found = set()
    for x in re.findall(r"\d+(?:\.\d+)?", json.dumps(value)):
        found.add(x)
        if "." in x:
            found.add(x.rstrip("0").rstrip("."))
    return found


def ai_summary(n, llm):
    """(text, model) from the AI, or raise ValueError/ClassifyError so the caller falls back.
    Rejects any reply that states a number not present in the data (no invented figures),
    except small counting words written as digits 1-3 (e.g. "3 highlights") and percentages
    that match a share computed from the data."""
    reply, model = llm(PROMPT.format(numbers=json.dumps(n, sort_keys=True)), SCHEMA)
    d = json.loads(reply)
    summary = str(d.get("summary", "")).strip()
    highlights = [str(h).strip() for h in (d.get("highlights") or []) if str(h).strip()][:3]
    if not summary:
        raise ValueError("empty summary")
    text = summary + ("\n" + "\n".join(f"- {h}" for h in highlights) if highlights else "")
    # Dates are checked as whole dates, so their parts ("12" in 2026-12-07) can't hide an invented count.
    dates = {n["week_start"], n["week_end"]}
    days = {str(int(d[-2:])) for d in dates}                     # "30 November" is fine
    allowed = _numbers_in({k: v for k, v in n.items() if k not in ("week_start", "week_end")}) | days | {"1", "2", "3"}
    if n["total"]:
        for k in ("verified", "needs_review", "unverified"):
            allowed.add(str(round(100 * n[k] / n["total"])))
    stripped = re.sub(r"\d{4}-\d{2}-\d{2}", lambda m: " " if m.group() in dates else m.group(), text)
    stated = set(re.findall(r"\d+(?:\.\d+)?", stripped))
    invented = sorted(stated - allowed)
    if invented:
        raise ValueError(f"reply states numbers not in the data: {invented}")
    if len(text) > 2000:
        raise ValueError("reply too long")
    return text, model


def build(week_start, store, llm=None, use_ai=True):
    """Return the digest row for the week. Never raises because of the AI."""
    n = store.numbers(week_start)
    row = {"week_start": week_start.isoformat(), "week_end": (week_start + dt.timedelta(days=7)).isoformat(),
           "numbers": n, "summary": plain_summary(n), "source": "plain", "model": None}
    if use_ai and n["total"]:            # an empty week needs no AI call
        try:
            row["summary"], row["model"] = ai_summary(n, llm or _llm())
            row["source"] = "ai"
        except (ClassifyError, ValueError, KeyError, TypeError) as e:
            print(f"[digest] AI summary not used ({type(e).__name__}: {str(e)[:120]}); saving the plain one",
                  file=sys.stderr)
    return row


def _llm():
    models = [m.strip() for m in os.environ.get("GEMINI_TAG_MODELS", "").split(",") if m.strip()]
    return GeminiClassifierLLM(models=models) if models else GeminiClassifierLLM()


def main(argv=None):
    ap = argparse.ArgumentParser(description="Write the weekly admin digest.")
    ap.add_argument("--week", help="week start, a Monday (YYYY-MM-DD); default: last full week")
    ap.add_argument("--dry-run", action="store_true", help="print the digest; save nothing")
    ap.add_argument("--plain", action="store_true", help="don't call the AI")
    args = ap.parse_args(argv)
    if not (os.environ.get("SUPABASE_URL") and os.environ.get("SUPABASE_SECRET_KEY")):
        sys.exit("Set SUPABASE_URL and SUPABASE_SECRET_KEY (the server's secret key).")
    try:
        week = dt.date.fromisoformat(args.week) if args.week else last_full_week()
    except ValueError:
        sys.exit("--week must be a date like 2026-11-30")
    if week.weekday() != 0:
        sys.exit("--week must be a Monday")
    store = DigestStore()
    try:
        row = build(week, store, use_ai=not args.plain)
        print(f"week of {row['week_start']} ({row['source']}):\n{row['summary']}")
        if not args.dry_run:
            store.save(row)
            print("saved")
    except LogError as e:
        sys.exit(f"Supabase: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
