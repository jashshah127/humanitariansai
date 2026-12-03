-- dashboard_summary gains not_embedded: problems in the range with no embedding yet. Those are left
-- out of "most asked by meaning" and "find similar" until backfilled, and the dashboard must say how
-- many, so a partial ranking isn't read as complete.
-- Adding a returned column needs drop + create (create or replace can't change the columns).

drop function public.dashboard_summary(timestamptz, timestamptz);

create function public.dashboard_summary(
  p_from timestamptz default now() - interval '30 days',
  p_to   timestamptz default now())
returns table (
  total bigint, verified bigint, needs_review bigint, unverified bigint,
  tagged bigint, untagged bigint, awaiting_review bigint, not_embedded bigint)
language plpgsql
stable
set search_path = ''
as $$
begin
  perform public.dashboard_check(p_from, p_to);
  return query
    select count(*),
           count(*) filter (where l.verification = 'verified'),
           count(*) filter (where l.verification = 'needs_review'),
           count(*) filter (where l.verification = 'unverified'),
           count(*) filter (where l.topic is not null),
           count(*) filter (where l.topic is null),
           count(*) filter (where l.needs_review),
           count(*) filter (where l.embedding is null)
    from public.problems_log l
    where l.created_at >= p_from and l.created_at < p_to;
end;
$$;

revoke execute on function public.dashboard_summary(timestamptz, timestamptz) from public, anon;
grant execute on function public.dashboard_summary(timestamptz, timestamptz) to authenticated;