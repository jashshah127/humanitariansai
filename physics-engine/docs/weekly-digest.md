# Weekly admin digest

**Plan of action:** week 10. **Script:** `digest.py` · **Database:** migration `20261209120000_weekly_digest.sql`

Once a week, a short summary of last week's dashboard numbers is saved for admins. For example:

> Last week from November 30 to December 7, total problem volume increased to 40 compared to 25 the previous
> week. The system verified 30 answers, while 6 remained unverified and 2 were untagged.
> - Mechanics had 5 unverified answers out of 22 total counts.
> - There are 4 items that need review and 1 alert requiring attention.

## How it works

1. `digest_numbers(week_start)` counts one Monday-to-Sunday week (UTC): totals by badge, untagged, the week
   before, the top 5 topics (with their unverified counts), the top 5 formula cards, and alerts raised.
2. The AI writes 2–4 plain sentences and up to 3 highlights from those numbers.
3. The digest is saved in `admin_digests`, one row per week. Running it again for the same week replaces it.

## Safety

- **The AI never sees student text.** It is sent the numbers and topic / formula-card names only.
- **No invented figures.** If the AI's reply contains a number that isn't in the data, it is thrown away.
- **Never fails.** If the AI is down, out of quota, or replies in the wrong shape, a plain summary built from
  the numbers is saved instead (`source = plain`). An empty week makes no AI call at all.
- **Admins only.** Admins read digests in the app. Nobody can write one, or run `digest_numbers`, from a
  browser. Only the server key (the script) can.

## Running it

Needs `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, and `GEMINI_API_KEY` for the AI summary. It uses the same tagging
models as the rest of the server (`GEMINI_TAG_MODELS`).

```
python3 digest.py                     # last full week
python3 digest.py --week 2026-11-30   # a given week (a Monday)
python3 digest.py --dry-run           # print only
python3 digest.py --plain             # no AI call
```

**Schedule:** once a week, for example Mondays at 06:00 UTC, as a Render cron job next to `backfill.py`. That
costs one AI request per week.

## For the frontend

Read the newest digest as a signed-in admin:

```
GET /rest/v1/admin_digests?select=week_start,week_end,summary,source,numbers&order=week_start.desc&limit=1
```

`summary` is plain text: sentences first, then highlight lines starting with `- `.

## Tests

- `eval/ci_check.py`, "weekly digest": the week chosen, the plain summary, the AI sent numbers only, and the
  fallback when the AI is down, replies badly or invents a number.
- `eval/rls_tests.py`, "weekly digest": exact counts on known rows; the week must start on a Monday; admins
  only; saving twice keeps one row; no writes from a browser.
