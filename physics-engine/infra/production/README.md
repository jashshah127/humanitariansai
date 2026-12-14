# Production: how it is built and how to recreate it

This is the record of what production consists of, so it can be rebuilt from nothing.
It lists names only. Secret values live in a password manager, in Render, and in GitHub
secrets, never in this repository.

## What production is

| Part | Where | Defined by |
|---|---|---|
| Engine and web page | Render web service `physics-engine` (free plan) | `physics-engine/render.yaml` |
| Staging copy | Render web service `physics-engine-staging` | set up by hand; not in a Blueprint |
| Status page | Render static site `physics-engine-status` | set up by hand |
| Database and sign-in | Supabase project (Free plan, Postgres 17) | `supabase/migrations/` |
| Daily database backup | GitHub Actions `.github/workflows/db-backup.yml` | the workflow file |
| Uptime monitor | UptimeRobot, pings the live `/health` every 5 minutes | dashboard only |
| Promotion with approval and rollback | `.github/workflows/promote.yml` | the workflow file, once merged |

## Recreate the engine service

1. Render: New, Blueprint, point at this repository. This creates `physics-engine` with the
   settings in `render.yaml`.
2. In the service's Environment tab set the four values the Blueprint leaves blank:
   `GEMINI_API_KEY`, `JWT_SECRET`, `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`.
   Use a new random `JWT_SECRET` of letters and digits. The model variables and
   `PYTHONUNBUFFERED` come from the Blueprint.
3. Do not set `SUPABASE_SECRET_KEY` unless the team has agreed to log student text.
   With it set the server also enforces the guest limits; without it, guests get a 503.
4. Open `/health`. It should return `status: ok`, the card count, provider `GeminiLLM` and the
   commit that is running.
5. Smoke test: a request to `/solve` with no token must return 401.

## Recreate the other pieces

- **Backups:** create the read-only database role `backup_job`; add GitHub secrets
  `SUPABASE_DB_PASSWORD` and `BACKUP_PASSPHRASE`; run the `db-backup` workflow once by hand and
  check it passes. Backups are kept 30 days, which is shorter than the 90-day data retention.
- **Promotion workflow:** add GitHub secrets `RENDER_LIVE_DEPLOY_HOOK` and
  `RENDER_STAGING_DEPLOY_HOOK` (the hook URLs from each Render service's Settings), and create a
  GitHub environment named `production` with a required reviewer.
- **Monitor:** UptimeRobot HTTP monitor on `https://<live-host>/health`, 5-minute interval.
- **Database:** apply `supabase/migrations/` to a new Supabase project, then set
  `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY` on the service.

## Checks after any rebuild

- `/health` shows the expected commit and provider `GeminiLLM`.
- No-token `/solve` returns 401, and a signed-in solve returns an answer.
- The backup workflow passes, and a restore from its artifact works.

## Known gaps

- Staging and the status page are not in a Blueprint.
- Free-plan limits: instance hours (the always-on live service uses about 744 of 750 in a
  31-day month), sleeping when idle, and Gemini's free quota.
- Frontend files in `frontend/dist` are committed, so a frontend change only ships once the
  rebuilt `dist` is committed.
