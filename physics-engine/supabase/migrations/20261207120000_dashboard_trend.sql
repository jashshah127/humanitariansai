-- Admin dashboard: problems over time (plan week 7; docs/admin-dashboard-design.md, section 3.5).
--
-- dashboard_trend(bucket, from, to) returns one row per day or week in the range, split by the
-- verification badge, INCLUDING EMPTY periods (zeros). Without them a line chart would join
-- Monday straight to Thursday and hide the quiet days in between.
--
-- Periods are in UTC, like created_at (which is rounded to the hour, so nothing finer than a day
-- or a week is offered). Weeks start on Monday (ISO). Same guard as the other dashboard
-- functions: admins only (42501), valid range (22023); the range is capped at 400 days so a
-- chart can't ask for millions of empty buckets.

create function public.dashboard_trend(
  p_bucket text default 'day',
  p_from   timestamptz default now() - interval '30 days',
  p_to     timestamptz default now())
returns table (
  period_start timestamptz, total bigint, verified bigint, needs_review bigint, unverified bigint)
language plpgsql
stable
set search_path = ''
as $$
declare
  v_step interval;
begin
  perform public.dashboard_check(p_from, p_to);
  if p_bucket is null or p_bucket not in ('day', 'week') then
    raise exception 'p_bucket must be day or week' using errcode = '22023';
  end if;
  if p_to - p_from > interval '400 days' then
    raise exception 'range must be at most 400 days' using errcode = '22023';
  end if;
  v_step := case p_bucket when 'day' then interval '1 day' else interval '1 week' end;
  return query
    with periods as (
      select gs as period_start
      from generate_series(
             date_trunc(p_bucket, p_from at time zone 'utc') at time zone 'utc',
             p_to - interval '1 microsecond',
             v_step) gs
    ),
    counts as (
      select date_trunc(p_bucket, l.created_at at time zone 'utc') at time zone 'utc' as period_start,
             count(*) as total,
             count(*) filter (where l.verification = 'verified') as verified,
             count(*) filter (where l.verification = 'needs_review') as needs_review,
             count(*) filter (where l.verification = 'unverified') as unverified
      from public.problems_log l
      where l.created_at >= p_from and l.created_at < p_to
      group by 1
    )
    select p.period_start,
           coalesce(c.total, 0), coalesce(c.verified, 0),
           coalesce(c.needs_review, 0), coalesce(c.unverified, 0)
    from periods p left join counts c using (period_start)
    order by p.period_start;
end;
$$;

revoke execute on function public.dashboard_trend(text, timestamptz, timestamptz) from public, anon;
grant execute on function public.dashboard_trend(text, timestamptz, timestamptz) to authenticated;
