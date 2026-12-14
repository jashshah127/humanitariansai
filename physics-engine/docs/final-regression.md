# Final regression pass: backend, database and AI layer

**Date:** 14 December 2026 · **Code:** `main` at `c76d07a` (the same commit the live site reports on `/health`)
**Plan of action:** week 11, "Final regression pass across auth, classification, dashboard, and search".

## 1. Automated tests (local, fresh database)

The local database was rebuilt from scratch with all 21 migrations, including the frontend lead's
`answer_feedback`.

| Suite | Result |
|---|---|
| `eval/ci_check.py` (offline: sign-in rules, tagging, redaction, logging, embeddings, search, hardening, digest) | **42 / 42** |
| `eval/rls_tests.py` (database through the real API: security rules, dashboard, search, alerts, retention, digest) | **196 / 196** |
| `eval/demo.py` golden set | **16 / 16** |
| Frontend tests (`vitest`) | **530 / 530**, type check clean |

## 2. Live site (`physics-engine-hr0x.onrender.com`)

| Check | Result |
|---|---|
| `/health` | ok, commit `c76d07a` = `main` |
| `/`, `/login`, `/signup`, `/reset-password`, `/dashboard` opened directly | all 200 |
| Security headers (frame, content type, referrer) | present |
| 70 KB request body | refused (413) before reading |
| `/similar` signed out | refused (401) |

## 3. Live database

| Check | Result |
|---|---|
| Migrations | all 21 applied |
| Row-level security | on for every public table |
| Security-definer functions without a fixed `search_path` | none |
| Signed-out API calls to 6 admin functions and 6 tables | all refused (401) |
| Scheduled jobs | 4 active (retention purge, spike alert, 2 guest clean-ups); last run of each **succeeded** |

### Supabase security advisor

| Warning | Verdict |
|---|---|
| Signed-in users can run `is_admin`, `admin_list_users`, `set_user_role`, `dashboard_unverified_status`, `submit_answer_feedback` | **Intended.** Each one checks the caller inside; `rls_tests` proves a normal user is refused. `submit_answer_feedback` is meant for every user |
| `is_admin()` can be run signed out | Harmless: it returns `false` for a signed-out caller. Optional tidy-up later |
| "Anonymous access" on admin tables | Guests sign in anonymously, so they count as "signed in". The policies still require `is_admin()`, so guests see nothing (tested) |
| `cron` tables | Supabase's own scheduler tables |
| Leaked-password protection off | Known: recommendation 3.1 in `docs/security-review.md` (paid plan) |

**No new issues found.**

## 4. Open items (not regressions)

- **`backfill.py` and `digest.py` are not scheduled yet** (CI/CD lead). On the live database, 18 of 23 saved
  problems have no embedding (so they don't appear in similar search or "most asked by meaning"), and no weekly
  digest exists yet.
- **PR #26** (engine cards, external contributor) is open. If it is merged, rerun section 1.
- **A manual click-through** on the live site as admin, user and guest is still to do (checklist below).

## 5. Manual click-through (live site)

- [ ] Admin: sign in → dashboard numbers load → history page → similar problems on one row → sign out
- [ ] User: sign in → solve one problem → no admin menu → sign out
- [ ] Guest: solve one problem → guest limit message after the limit
- [ ] Reset-password email link opens the right page
