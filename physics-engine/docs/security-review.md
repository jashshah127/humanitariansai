# Security review: backend, database and API

**Date:** 7 December 2026 · **Scope:** the hosted Supabase project (checked from a fresh schema dump of the live
database), `server.py` and its engine modules, the repository's full git history, and the staging website.
**Plan of action:** week 9, "Full security review: RLS policies, auth flows, API exposure".

## Summary

The core design holds: every table has row-level security, the database (not the website) decides who sees what,
no secrets are in the repository's history, and personal data is minimised. The review found **six issues, all
fixed and tested in this change**, and lists four recommendations that need a decision or a paid plan.

## 1. What was checked

| Area | Check | Result |
|---|---|---|
| Row-level security | Every public table has RLS on; policies match intent | ✅ All 8 tables. Tables with no policies (guest counters, prototype table) are deliberately closed |
| Table privileges | What browser roles (signed out / signed in) may do | ⚠️ Fixed: see 2.1 |
| Functions | Security-definer functions check permissions and pin `search_path`; who may execute what | ⚠️ Fixed: see 2.2–2.4 |
| Sign-in | Supabase tokens checked against Supabase on every request (sign-out works at once); 401 vs 503; minted tokens | ✅ As designed. Recommendation 3.2 |
| Admin features | Dashboard, history, search, alerts: admins only, enforced by the database | ✅ Tested for admin, user and signed-out on every function |
| API endpoints | Auth before the rate limiter; admin check before AI calls on `/similar`; input validation | ✅ Plus fixes 2.5–2.6 |
| Errors | No internal detail or student text in replies or logs | ⚠️ Fixed: see 2.6 (one path); database errors were already trimmed |
| Static files | No reading files outside the website folder | ✅ Paths resolved and checked against the folder |
| Browser protections | Security headers | ⚠️ Fixed: see 2.5 |
| Secrets | Keys, tokens or private keys anywhere in git history (all branches) | ✅ None found |
| Personal data | What is stored, who reads it, how long | ✅ See `docs/data-retention-policy.md` |
| Dependencies | Known-vulnerability scan | ✅ Runs in CI on every pull request (report only); server uses the standard library only |

## 2. Findings fixed

| # | Finding | Risk | Fix |
|---|---|---|---|
| 2.1 | Browser roles held **every** privilege (incl. DELETE, TRUNCATE) on `profiles`, `topics`, `guest_usage`, `guest_daily_usage`; RLS was the only barrier | Medium: one future policy mistake would expose or wipe a table | Revoked; signed-in users get SELECT on `profiles` (own row) and `topics` only. Migration `20261207160000` |
| 2.2 | The October prototype's `match_problems(query_embedding, match_count)` had no fixed `search_path` | Low–medium: a function without one can be tricked into using look-alike objects | `search_path` pinned; signed-out execute removed |
| 2.3 | Trigger functions `handle_new_user`, `problems_log_stamp_admin_edit` executable by everyone | Low: triggers can't be called through the API | Execute revoked (triggers keep firing) |
| 2.4 | A schema dump showed no grant for signed-in users on `match_problems`, which `similar_problems` depends on | Functional: "similar problems" could fail for admins | Grant restated in the migration |
| 2.5 | No browser security headers | Medium: the app could be framed by another site (clickjacking); browsers could guess file types | Every reply now sends `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Content-Security-Policy: frame-ancestors 'none'`, `Referrer-Policy` |
| 2.6 | No request size limit; a crash in a GET handler sent its error text; invalid text or a non-object body could crash a request | Medium: one huge request could exhaust memory; error text can reveal internals | Bodies over 64 KB refused (413) before reading; bad length, bad text and non-object bodies refused (400); crashes answer a generic message, details stay in the server log |

**Tests:** `eval/rls_tests.py` adds least-privilege checks read from the database catalog (some privileges, such
as TRUNCATE, can't even be attempted through the API) and every security-definer function is checked to pin its
`search_path`. `eval/ci_check.py` "server hardening" covers 2.5 and 2.6.

## 3. Recommendations (need a decision or a paid plan)

1. **Leaked-password protection** (Supabase Auth) is off; it rejects passwords known from data breaches.
   Available on Supabase's paid plans.
2. **Retire operator-minted tokens** (`JWT_SECRET`) once everyone signs in through Supabase. A minted token can't
   be revoked before it expires.
3. **Multi-factor sign-in for admin accounts.** Admins can read every saved problem.
4. **Paid AI plan** before real student use at scale: on the free tier, Google may use what it receives.

## 4. Not in scope

The frontend's own code (owned by the frontend lead), Render's hosting configuration (owned by the CI/CD lead), and
Supabase's platform itself.
