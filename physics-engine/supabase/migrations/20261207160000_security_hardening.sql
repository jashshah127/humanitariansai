-- Security review hardening (plan week 9; docs/security-review.md).
--
-- 1. Least privilege on tables. Supabase grants browser roles (anon = signed out, authenticated
--    = signed in) EVERY table privilege by default -- including DELETE and TRUNCATE -- and relies
--    on row-level security alone. RLS already blocks them here, but it was the only barrier.
--    Take everything back and grant only what the app actually uses from a browser:
--      profiles           signed-in users read their own row (RLS); every write goes through the
--                         sign-up trigger or set_user_role(), which run as definer
--      topics             signed-in users read the list
--      guest_usage, guest_daily_usage
--                         nothing: only the server's use_guest_problem() (definer) touches them
revoke all on public.profiles from anon, authenticated;
grant select on public.profiles to authenticated;

revoke all on public.topics from anon, authenticated;
grant select on public.topics to authenticated;

revoke all on public.guest_usage, public.guest_daily_usage from anon, authenticated;

-- 2. Trigger functions are never called directly; nobody needs to be able to "execute" them.
--    (Triggers keep firing: that permission is checked when the trigger is created, not run.)
revoke execute on function public.handle_new_user() from public, anon, authenticated;
revoke execute on function public.problems_log_stamp_admin_edit() from public, anon, authenticated;

-- 3. The 13-14 Oct prototype's match_problems(query_embedding, match_count) exists only on the
--    hosted project and had no fixed search_path (Supabase's advisor flags this: a function
--    without one can be tricked into using look-alike objects). Pin it. Does nothing where the
--    prototype function doesn't exist.
do $$
begin
  if to_regprocedure('public.match_problems(extensions.vector, integer)') is not null then
    execute 'alter function public.match_problems(extensions.vector, integer) set search_path = extensions, public';
    execute 'revoke execute on function public.match_problems(extensions.vector, integer) from public, anon';
  end if;
end;
$$;

-- 4. similar_problems() calls match_problems() as the caller, so signed-in admins need EXECUTE on
--    it. Granted in 20261130140000; restated so a fresh check of the live database can't miss it.
grant execute on function public.match_problems(extensions.vector, integer, double precision, uuid) to authenticated;
