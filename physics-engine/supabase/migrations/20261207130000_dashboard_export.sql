-- Admin dashboard: CSV export for the manager (plan week 7; docs/admin-dashboard-design.md, 3.6).
--
-- dashboard_export(from, to) returns every dashboard number for a date range as ONE table with
-- the same columns on every row, so it becomes one clean spreadsheet:
--   section, value, total, verified, needs_review, unverified
--   summary | all problems | 6 | 3 | 1 | 2      (also tagged, untagged, awaiting review, not embedded)
--   topic   | Mechanics    | 3 | 2 | 1 | 0     ...and the same for subtopic, grade_level, difficulty
--
-- The CSV itself needs no extra code: the database API returns any function's rows as CSV when
-- the request asks for it (header `Accept: text/csv`).
--
-- Counts only, never problem text. Every `value` comes from a fixed list (topics table, the
-- classifier's grade/difficulty values, 'untagged'), never from free text a student typed, so
-- the file can't carry spreadsheet formula injection (a cell starting with "=").
-- Admins only (dashboard_check, and dashboard_breakdown checks again).

create function public.dashboard_export(
  p_from timestamptz default now() - interval '30 days',
  p_to   timestamptz default now())
returns table (
  section text, value text, total bigint, verified bigint, needs_review bigint, unverified bigint)
language plpgsql
stable
set search_path = ''
as $$
declare
  v_dim text;
begin
  perform public.dashboard_check(p_from, p_to);

  -- Headline rows, each split by badge like the breakdowns.
  return query
    select 'summary'::text, s.label,
           count(*) filter (where s.hit),
           count(*) filter (where s.hit and l.verification = 'verified'),
           count(*) filter (where s.hit and l.verification = 'needs_review'),
           count(*) filter (where s.hit and l.verification = 'unverified')
    from public.problems_log l
    cross join lateral (values (1, 'all problems', true),
                               (2, 'tagged', l.topic is not null),
                               (3, 'untagged', l.topic is null),
                               (4, 'awaiting review', l.needs_review),
                               (5, 'not embedded', l.embedding is null)) as s(ord, label, hit)
    where l.created_at >= p_from and l.created_at < p_to
    group by s.ord, s.label
    order by s.ord;

  foreach v_dim in array array['topic', 'subtopic', 'grade_level', 'difficulty'] loop
    return query
      select v_dim, b.value, b.total, b.verified, b.needs_review, b.unverified
      from public.dashboard_breakdown(v_dim, p_from, p_to) b;
  end loop;
end;
$$;

revoke execute on function public.dashboard_export(timestamptz, timestamptz) from public, anon;
grant execute on function public.dashboard_export(timestamptz, timestamptz) to authenticated;
