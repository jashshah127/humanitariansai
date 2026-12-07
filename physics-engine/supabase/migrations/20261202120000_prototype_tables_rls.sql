-- Row-level security on the 13-14 Oct prototype tables (requested in review of PR #14).
--
-- The semantic-search prototype ran on the hosted project and left two tables the migrations
-- never created: vector_playground (a toy similarity test) and problem_history (the per-user
-- history prototype; the frontend's parked per-user-history branch reads it). Neither may be
-- open to the API.
--
--   vector_playground  RLS on with NO policies, and browser privileges revoked: nobody can read
--                      or write it through the API. Kept, not dropped, so nothing is lost; it
--                      can be dropped later once nobody needs it.
--   problem_history    RLS on (its own-row policies from the prototype keep applying), so the
--                      parked branch still works for a user's own rows and nothing else.
--
-- Only acts where a table exists: on a fresh database (local, CI) this does nothing.

do $$
begin
  if to_regclass('public.vector_playground') is not null then
    execute 'alter table public.vector_playground enable row level security';
    execute 'revoke all on public.vector_playground from anon, authenticated';
  end if;
  if to_regclass('public.problem_history') is not null then
    execute 'alter table public.problem_history enable row level security';
    execute 'revoke all on public.problem_history from anon';
  end if;
end;
$$;
