# Physics Engine

A physics problem solver, built for Medhavy, that says whether each answer was checked. A student types a problem; an AI model reads it and picks
out the values; a symbolic solver (SymPy) computes the answer from a library of formula
cards; and the answer is checked against the equations and basic physics. The AI never
does the arithmetic.

**Live:** https://physics-engine-hr0x.onrender.com (Render free tier: the first request
after 15 idle minutes takes about 30 seconds while the server wakes up).

## What a student sees

Every answer carries one of three labels:

| Label | Meaning |
|---|---|
| **Verified** | One formula card fits, the solver computed the answer, and it passed the checks. |
| **Needs review** | More than one principle fits, or something didn't fit cleanly. Every candidate is shown with the condition it assumes. |
| **Unverified** | No card covers the problem. The engine says so instead of guessing. |

Three modes: **Answer** (the full answer and how it was worked out), **Hints** (one hint at
a time, answer last) and **Grade** (the student enters their own answers and they are
checked against the verified one).

Coverage: 33 formula cards (18 mechanics, 9 electricity and magnetism, 6 heat and
thermodynamics). `GET /cards` lists them. There is no single accuracy figure; what has been
measured, and on what, is in [`MEASUREMENT.md`](MEASUREMENT.md) and
[`COVERAGE.md`](COVERAGE.md).

## How it fits together

```
browser (React, frontend/)  ──>  server.py (Python standard library only)  ──>  engine/
        │                               │                                        ├─ parse: Gemini reads the problem
        │                               │                                        ├─ formula_kb: 33 cards
        └── sign-in ──> Supabase <──────┘ problem log, admin data                └─ SymPy solves, checks run
```

- **`server.py`**: the HTTP service. No web framework: nothing to install beyond
  `requirements.txt`. It serves the built frontend from `frontend/dist/`.
- **`engine/`**: parsing, the formula library, solving, grading, rate limiting, logging.
- **`frontend/`**: React 18 + TypeScript + Vite.
- **`supabase/`**: database migrations (accounts, roles, problem log, feedback, guests).
- **`eval/`**: `ci_check.py` (engine checks run in CI), benchmarks, RLS tests.
- **`tests/battery/`**: the manual test battery for the live app (62 cases).

## Run it locally

You need Python 3.12 and Node 22 (the versions CI uses). Commands are for PowerShell on Windows; on macOS or
Linux use `export NAME=value` instead of `$env:NAME = "value"`.

**Engine and server**, from `physics-engine`:

```
pip install -r requirements.txt
$env:GEMINI_API_KEY = "..."              # free key: aistudio.google.com/apikey
$env:SUPABASE_URL = "..."                # sign-in; or JWT_SECRET for minted tokens
$env:SUPABASE_PUBLISHABLE_KEY = "..."
python server.py
```

Optional: `SUPABASE_SECRET_KEY` turns on guest mode and the problem log;
`GUEST_PROBLEM_LIMIT` (default 3) and `GUEST_DAILY_CAP` (default 10) set guest limits.
The full list is at the top of `server.py`.

**Frontend with live reload**, from `physics-engine\frontend`, in a second terminal:

```
npm ci
npm run dev
```

Open http://localhost:5173. Vite forwards API calls to `server.py` on port 8000. Put
`VITE_SUPABASE_URL` and `VITE_SUPABASE_PUBLISHABLE_KEY` in `frontend\.env.local` (never
committed).

## Checks

Run all of these before opening a PR. CI runs the same ones on every PR.

| What | Where | Command |
|---|---|---|
| Engine checks | `physics-engine` | `python eval/ci_check.py` |
| Types, lint, format | `physics-engine\frontend` | `npm run typecheck` · `npm run lint` · `npm run format:check` |
| Unit tests | `physics-engine\frontend` | `npm test` |
| End-to-end (Playwright) | `physics-engine\frontend` | see below |

**End-to-end tests** run the real `server.py` against a local Supabase; only the AI parse
is faked. From `physics-engine`, then `physics-engine\frontend`:

```
npx supabase@2.121.0 start
npx supabase@2.121.0 db reset
npm run e2e
```

`db reset` rebuilds the local database from every migration and never touches the live
one. The suite includes:

- **Flows:** sign-in, solve, hints, grade, history, guest limits, failure and recovery.
- **Layout checks** (`e2e/layout.spec.ts`): every screen at desktop and phone width, for
  overflow, text size, tap-target size, link colour, console errors and accessibility.
- **Visual regression** (`e2e/visual.spec.ts`): each screen compared with a saved
  screenshot in `e2e/__screenshots__/visual/`. Runs on Linux (CI) only. To accept an
  intended change: Actions → "physics-engine E2E" → Run workflow → tick "Update saved
  screenshots", then commit the images from the `visual-screenshots` artifact into
  `e2e/__screenshots__/visual/`.

If the engine's reply shape changes, regenerate the mocked replies with
`python frontend/e2e/make_fixtures.py` from `physics-engine`.

## Deploy

Render deploys `main` automatically once its checks pass (`render.yaml`). Render does not
build the frontend: it runs `pip install` and `python server.py`, which serves the
committed `frontend/dist/`. So:

1. Merge the code changes.
2. Rebuild the frontend (`npm run build` in `frontend`) and commit `frontend/dist/` as the
   **last** commit of the PR, from a clean build.
3. Tell whoever owns deploys before merging into `main`.
4. Check `/health`: it reports the deployed commit.

Database changes are migrations in `supabase/migrations/`. Test them locally with
`db reset` and `python eval/rls_tests.py`, back up the live database, then
`npx supabase@2.121.0 db push --linked` (steps in
[`docs/production-readiness.md`](docs/production-readiness.md)).

## Data

The problem text a student types is sent to Google's Gemini model to be read. When the
problem log is on, a cleaned copy is stored: emails, phone numbers, links and ID numbers
removed, no account or session id, time rounded to the hour, deleted after 90 days, readable
by admins only. "Was this helpful?" feedback stores no user id and no problem text. Details
in [`docs/data-retention-policy.md`](docs/data-retention-policy.md).

## Docs

| Doc | What's in it |
|---|---|
| [`docs/api-contract.md`](docs/api-contract.md) | Every endpoint, request and reply |
| [`docs/backend-guide.md`](docs/backend-guide.md) | How the server and engine are organised |
| [`docs/auth-architecture.md`](docs/auth-architecture.md) | Sign-in, roles, tokens, guests |
| [`docs/frontend-ia.md`](docs/frontend-ia.md) | Screens and navigation |
| [`docs/admin-dashboard-design.md`](docs/admin-dashboard-design.md) | The admin dashboard |
| [`docs/production-readiness.md`](docs/production-readiness.md) | Deploy, backups, database changes |
| [`docs/security-review.md`](docs/security-review.md) | Security review and fixes |
| [`docs/load-test.md`](docs/load-test.md) | Load test results |
| [`docs/data-retention-policy.md`](docs/data-retention-policy.md) | What is stored and for how long |
| [`docs/weekly-digest.md`](docs/weekly-digest.md) | The weekly admin email |
| [`MEASUREMENT.md`](MEASUREMENT.md), [`COVERAGE.md`](COVERAGE.md), [`EVALUATION.md`](EVALUATION.md) | What has been measured and what is covered |
| [`tests/battery/README.md`](tests/battery/README.md) | The manual test battery |
