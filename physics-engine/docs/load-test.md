# Load test: problem logging and admin functions

**Date:** 7 December 2026 · **Plan of action:** week 9, "Load test" · **Script:** `eval/load_test.py`

## Summary

The load test found **two problems, both fixed and tested in this change**:

1. When many students solved at once, **a third of the records were lost**. Now none are.
2. The "most asked, by meaning" dashboard panel **failed with a server error** once there were 10,000 saved
   problems. It now answers in under 2 seconds at 50,000.

Every other admin function stayed under 0.2 seconds at 50,000 problems.

## How it was run

- **Local Supabase only.** The script refuses any other target. It adds tens of thousands of rows and removes
  them all when it finishes.
- **No AI quota spent.** Stand-ins replace the AI calls with realistic delays: 0.3 s to tag a problem and 0.15 s
  to embed it.
- **Part 1: a burst.** 150 solves arrive at once, like a class submitting together, and go through the real
  logging code into the real database.
- **Part 2: volume.** 10,000 and then 50,000 tagged and embedded problems are spread over 60 days. Each admin
  function is called through the real API as a signed-in admin over the last 30 days. Each figure is the best
  of 3 runs after a warm-up.

## Finding 1: a burst lost records

**Before:** one background worker saved, tagged and embedded each problem in turn. Its queue held 100. The AI
calls take about half a second per problem, so a burst of 150 filled the queue and **50 problems were never
saved**.

**Fix** (`engine/problem_log.py`): the work is split into two queues.

| Queue | Size | Work | If full |
|---|---|---|---|
| Save | 1,000 | Clean and insert the row (milliseconds) | Dropped (counted). Needs more than 1,000 waiting at once |
| Tag + embed | 100 | AI calls (~0.5 s each) | The row stays saved but untagged. `backfill.py` tags and embeds it later ("deferred") |

**After:** the same burst of 150 saved 150 and dropped none. 101 were tagged straight away and 49 were deferred
to backfill. Submitting still takes about 0.1 ms, so students never wait.

**Test:** `eval/ci_check.py`, "problem logging". 30 solves arrive while tagging is held shut, and all 30 must be
saved. With the old single-queue design planted back in, only 1 was saved and 25 were dropped, so the check
failed as it should.

## Finding 2: "most asked, by meaning" timed out

**Before:** the function grouped the newest 1,000 problems (`p_max_rows`), but it compared each of them with
**every** problem in the date range. At 10,000 problems that is about 10 million comparisons. That went past
the API's 8-second limit, and the dashboard received a server error (500).

**Fix** (migration `20261207170000_most_asked_by_meaning_bounded.sql`): both sides of the comparison use the
same sample, the newest `p_max_rows` problems. The work now has a fixed ceiling however many problems exist.
The result means "the most-asked questions among the newest 1,000", which is what the parameter always said.
The function's inputs and outputs are unchanged, so the dashboard needs no change.

**Test:** `eval/rls_tests.py` gains "p_max_rows 3: only the newest 3 are compared". With the old function
planted back in, it returned `[3, 2, 1]` instead of `[1, 1, 1]` and the check failed. The existing grouping
checks still pass.

## Results

Times are in milliseconds.

| Function | 10,000 problems | 50,000 problems |
|---|---:|---:|
| `dashboard_summary` | 2 | 7 |
| `dashboard_breakdown` | 2 | 9 |
| `dashboard_most_asked` | 2 | 3 |
| `dashboard_trend` | 3 | 9 |
| `dashboard_export` (CSV) | 14 | 64 |
| `similar_problems` | 2 | 156 |
| `dashboard_most_asked_by_meaning` | **500 error → 1,631** | **1,777** |

| Burst of 150 solves | Before | After |
|---|---|---|
| Saved | 100 | **150** |
| Dropped | 50 | **0** |
| Deferred to backfill (saved, tagged later) | n/a | 49 |
| Time to catch up | 48 s | 48 s |

## Limits and notes

- **Local machine figures.** The hosted Free plan has less CPU, so expect it to be slower, but not ten times
  slower. The functions that matter all have room under the 8-second limit.
- **Catch-up time is set by the AI calls**, at about 0.5 s per problem one after another. A bigger class means
  more problems are deferred to backfill, but no more are lost. The paid AI plan's higher rate limits would allow
  parallel tagging if that is ever needed.
- **The server runs one process.** If it is restarted with problems still queued, those problems are lost.
  That was true before this change too. At the current scale this is acceptable.
- **Re-run** the test after any change to logging or the dashboard functions:
  `python3 eval/load_test.py` (or `--rows 10000` for a quicker run).
