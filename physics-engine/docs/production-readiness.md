# Production readiness: database connections, backups, jobs

**Plan of action:** week 10, "Production readiness: Supabase connection pooling, backup configuration".
**Checked on the live project:** 9 December 2026.

## 1. Connection pooling

**Nothing to configure: the app never opens a database connection of its own.**

- The server (`server.py` and `engine/`), `backfill.py` and `digest.py` talk to Supabase only through its web API
  (HTTPS). Supabase's API layer keeps a small pool of database connections and shares it across every request.
- The React app talks to Supabase the same way (sign-in, and admin pages under the row rules).
- Direct database connections are used only by people running the Supabase command-line tool for migrations and
  backups, a few times a week.

| Measured (9 Dec) | Value |
|---|---|
| Connection limit on the free plan | 60 |
| Open connections (all Supabase services) | 14 |
| Connections used by the web API | 1 |
| Database size | 12 MB (free plan allows 500 MB) |

**Load test** (`docs/load-test.md`): 150 solves at once and 50,000 saved problems, with every dashboard function
under 2 seconds. No connection errors were seen.

**If a future part of the app needs a direct database connection** (for example a worker using a database
library), use Supabase's **pooler** connection string (Project Settings, then Database, then Connection pooling,
"transaction" mode), not the direct one.

## 2. Backups

| Copy | Who | Kept | Notes |
|---|---|---|---|
| Backup routine | Harsh (CI/CD) | **30 days** | First backup restored and checked by Harsh (8 Dec) |
| Before every live database change | Backend (`supabase db dump`: schema + data) | Until the change is confirmed | Stored privately (owner-only file permissions), never in git |

- The free plan has **no automatic backups** of its own, which is why the backup routine above exists.
- 30 days is shorter than the 90-day retention period, as `docs/data-retention-policy.md` requires: a deleted
  problem is gone from every copy within 120 days of being saved.
- **Restore:** load the schema file, then the data file, into an empty project with `psql`. Harsh has done this once to check it.

## 3. Scheduled jobs

| Job | Where | When (UTC) | What |
|---|---|---|---|
| `purge-expired-problems` | Database (pg_cron) | Daily 03:30 | Deletes saved problems older than 90 days, with their embeddings |
| `unverified-spike-check` | Database (pg_cron) | Hourly at :05 | Raises an admin alert when Unverified answers jump |
| `delete-old-guests`, `trim-guest-daily-usage` | Database (pg_cron) | Daily 03:00 | Guest-access clean-up (frontend lead) |
| `backfill.py` | Render cron (Harsh) | To schedule | Fills missing tags and embeddings |
| `digest.py` | Render cron (Harsh) | To schedule: weekly, Mondays | Weekly admin digest (`docs/weekly-digest.md`) |

## 4. Environment variables (server and scripts)

`SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_SECRET_KEY` (server and scripts only, never the browser),
`GEMINI_API_KEY`, `GEMINI_TAG_MODELS`, `JWT_SECRET` (only while operator-minted tokens are still used; see
`docs/security-review.md`). Keys are set in Render's settings, never in the repository.

## 5. Changing the live database (the routine we follow)

1. Test locally: `eval/rls_tests.py` and `eval/ci_check.py`.
2. Back up the live database.
3. `supabase db push --linked --dry-run`, and check that it lists only the expected migrations.
4. Push, then check the result on the live database (jobs, permissions, row counts, signed-out calls refused).

## 6. Before real students use it

- **Paid AI plan.** On the free tier, Google may use what it receives, and the daily limits are small.
- **Leaked-password protection and admin two-step sign-in** (`docs/security-review.md`).
- Consider the Supabase Pro plan for its own daily backups and higher limits.

## 7. Known issues

- **Live-site address in `DEPLOY.md` is out of date.** `physics-engine-2inp.onrender.com` returns 404; the live
  site is `physics-engine-hr0x.onrender.com`. To be updated by the CI/CD lead.
