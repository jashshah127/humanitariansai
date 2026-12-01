# Admin dashboard: design

What the admin dashboard shows, where each number comes from, and who builds what.

**Status (2026-11-30):** proposal, to agree with the frontend before building. Plan of action weeks 5–7.

---

## 1. Two screens, one table

Both screens read `problems_log` (de-identified: no user or session id, time rounded to the hour) and both are
**admins only**, enforced by the database.

| | Problem-history page (built, frontend) | Admin dashboard (this design) |
|---|---|---|
| Question it answers | "What exactly was asked?" | "What is being asked, overall, and how well does the engine cope?" |
| Shows | Individual rows: text, tags, badge; edit tags; clear the review flag | Totals, breakdowns, rankings, trends |
| Data | Latest 500 rows, filtered in the browser | **All rows, summarised inside the database** |
| Edits | Yes (tags and review flag only) | No: read-only |

The dashboard links into the history page: clicking a bar or a ranked item opens the history page with that filter
(topic, verification) applied, so the two screens never duplicate each other.

## 2. Why the numbers are calculated in the database

The history page's approach (download 500 rows, filter in the browser) is right for browsing but wrong for totals:
after 500 problems the counts would silently cover only the newest ones. Every dashboard number is therefore an
**admin-only database function** that returns the summary, never the raw rows:

- correct over any number of rows, and fast (the database counts; only a few numbers travel to the browser)
- the same admin rule as the table: the functions run with the caller's own permissions, so a non-admin gets nothing
- callable from the frontend with `supabase.rpc(...)`, the same way the history page calls `is_admin`

## 3. What the dashboard shows

Every section takes a date range (default: last 30 days).

| # | Section | Shows | Plan week |
|---|---|---|---|
| 1 | **Headline numbers** | Problems logged; share Verified / Needs review / Unverified; share tagged; rows waiting for review | 5 |
| 2 | **Most-asked problems** | Ranked list of what students ask most (see §4) | 5 (v1), 6 (v2) |
| 3 | **Grade and difficulty breakdown** | Bar charts of problems by grade level and by difficulty, split by verification badge | 5 |
| 4 | **Coverage gaps** | Topics with the most Unverified answers: where the engine has no formula card, so where new cards would help most | 5 |
| 5 | **Topic breakdown and trends** | Problems per topic; problems per day or week over time | 7 |
| 6 | **CSV export** | The summaries above as a file, for the manager | 7 |
| 7 | **Unverified-spike alert** | Notify admins when the Unverified share jumps above normal | 7 |

## 4. "Most-asked" without knowing who asked

The log has no user id, so "most asked" can't mean "asked by the most students". It means **the same problem, or the
same kind of problem, appearing most often**:

- **v1 (week 5), by formula card:** count verified problems by the card that solved them (`matched_card`), for
  example "Atwood machine: 42". Exact and cheap, but covers only problems the engine solved.
- **v2 (week 6), by meaning:** each problem gets an embedding (a list of numbers that captures its meaning; model
  and cutoff chosen in the 13–14 Oct prototype). Near-identical problems are grouped, so "two masses on a pulley"
  and "Atwood machine, 4 kg and 6 kg" count together, solved or not. The same embeddings power "find similar
  problems".

## 5. Database functions (backend)

| Function | Returns | Used by |
|---|---|---|
| `dashboard_summary(from, to)` | Headline numbers (§3.1) | Section 1 |
| `dashboard_breakdown(dimension, from, to)` | Counts per value of `topic`, `grade_level`, `difficulty` or `verification`, each split by badge | Sections 3, 4, 5 |
| `dashboard_most_asked(from, to, limit)` | Top problems by formula card (v1) | Section 2 |
| `dashboard_most_asked_by_meaning(from, to, limit, min_similarity, max_rows)` | Top groups of near-duplicate problems (v2): each problem in one group, one example per group | Section 2 |
| `dashboard_trend(bucket, from, to)` | Counts per day or week, split by badge | Section 5 |
| `dashboard_export(from, to)` | Every number above as one table; CSV with `Accept: text/csv` | Section 6 |
| `admin_alerts` + hourly `check_unverified_spike()`; `dashboard_unverified_status()` | Unverified-spike alerts (24 h vs 14 days, +20 points, at least 10 problems) | Section 7 |

Rules for all of them: admins only; return counts, never problem text (the history page is where text is read);
validated inputs (a fixed list of dimensions and buckets); tests through the real API as admin, user and signed-out
visitor, like `eval/rls_tests.py`.

## 6. Who builds what (to agree)

| Part | Proposed owner |
|---|---|
| Database functions, tests, embeddings, similar-problem search and its API | Shailly (backend) |
| Dashboard page in the app (layout, charts, links into the history page) | **To agree.** Proposal: Shailly builds it with the existing design system and components; the frontend owner reviews. Alternative: the frontend owner builds it on top of the functions |
| History page | Frontend (done) |

A chart library is needed; none is in the frontend yet. The choice is the frontend owner's call, since it affects
bundle size and the design system.

## 7. Limits to know

- **The live site isn't saving problems yet:** the server's secret key isn't set on Render. Until then the dashboard
  works on test data only.
- **Grade and difficulty have no agreed definitions** (open decision), so those charts show the AI's own judgement.
- **Hour-rounded times:** trends can't go finer than an hour.
- **Tags may lag** behind rows on the free AI plan (2 AI calls per solve). Untagged rows are counted separately,
  never silently dropped.
- **Names may remain** in problem text; the dashboard never shows text, but the history page does.

## 8. To agree before building

1. The split in §1 and the owner of the dashboard page (§6).
2. The sections and their order in §3.
3. The chart library.
