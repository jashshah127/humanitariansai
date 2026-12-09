# Backend guide: where things are and how to change them

For whoever maintains the Physics Engine backend (sign-in, database, AI tagging, admin data). Last updated
9 December 2026. The solver engine itself is described in `README.md`. This guide covers the layer around it.

## 1. The pieces

| Piece | What it does | Where |
|---|---|---|
| Sign-in | Supabase Auth; the server checks the token on every request | `engine/supabase_auth.py`, `docs/auth-architecture.md` |
| Roles | `admin` / `user` in `profiles`; admins change roles in the app; the last admin can't be removed | migration `20261103224949` |
| Saving problems | After each solve, in the background: clean the text, save it, then tag and embed it | `engine/problem_log.py`, `engine/redact.py` |
| AI tags | Topic, subtopic, grade, difficulty (the formula card's topic when there is one) | `engine/classifier.py` |
| Embeddings | 768-number "meaning fingerprint" per problem | `engine/embeddings.py` |
| Catch-up | Fills missing tags and embeddings | `backfill.py` |
| Admin data | History, similar problems, dashboard, trends, CSV export, alerts | migrations `202611301*`, `202612071*`; `docs/admin-dashboard-design.md` |
| Weekly digest | AI summary of last week's numbers | `digest.py`, `docs/weekly-digest.md` |
| Data retention | Saved problems deleted after 90 days, nightly | `docs/data-retention-policy.md` |
| Security rules | Row rules and least privilege on every table | `docs/security-review.md` |

**How the frontend uses it:** `docs/api-contract.md`. It lists every call, who may make it, and the error codes.

## 2. Rules that keep it safe

- **The database decides who sees what.** Every table has row rules; browser roles hold only the permissions the
  app uses. Hiding a button is never the only lock.
- **No student identity is stored.** No user id on saved problems; times are rounded to the hour; emails, phones,
  links, ID numbers and self-introduced names are removed before saving.
- **The AI never decides an answer**, and for the digest it only sees numbers.
- **Secret keys** live in Render's settings and the local `.env` only, never in git or chat.

## 3. Running the tests

```
python3 eval/ci_check.py        # offline: no keys, no network
python3 eval/rls_tests.py       # against LOCAL Supabase only (refuses anything else); cleans up after itself
python3 eval/load_test.py       # local only; ~10 min; see docs/load-test.md
cd frontend && npm test         # frontend (owned by the frontend lead)
```

At the last update: `ci_check` all pass, `rls_tests` 173/173, frontend 487/487.

Local Supabase: `npx supabase@2.121.0 start` (Docker). Pin the CLI version; a newer major version changes behaviour.

## 4. Changing the database

1. Add a migration in `supabase/migrations/`, dated **after** the newest one already on the live project (the CLI
   refuses older-dated ones).
2. Apply it locally and add tests to `eval/rls_tests.py`. Check that each test fails when the change is removed.
3. Before touching the live project, follow the routine in `docs/production-readiness.md`, section 5: back up,
   dry run, push, check.
4. `db push` applies **every** pending migration. Keep a change that isn't agreed yet on its own branch.

**Never reset the live database.** A reset deletes all data.

## 5. Live project facts

- 20 migrations, all applied (9 Dec 2026).
- Scheduled jobs, connections and backups: `docs/production-readiness.md`.
- Live site: `physics-engine-hr0x.onrender.com`. Staging: `physics-engine-staging.onrender.com`.

## 6. Open items

- Paid AI plan before real student use (privacy and daily limits).
- Leaked-password protection and admin two-step sign-in (`docs/security-review.md`).
- Grade and difficulty have no agreed definitions; they are the AI's own judgement.
- Names are removed only when a student introduces themselves.
- Schedule `backfill.py` and `digest.py` on Render (CI/CD lead).
