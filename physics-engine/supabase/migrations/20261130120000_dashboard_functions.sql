-- Admin dashboard: summary functions over problems_log (docs/admin-dashboard-design.md, section 5).
--
-- Why functions and not plain reads: the history page loads only the newest 500 rows, which is
-- right for browsing but wrong for totals. These functions count over ALL rows in a date range,
-- inside the database, and return only numbers -- never problem text.
--
-- Security, in two layers:
--   * each function first checks is_admin() and refuses anyone else (42501), so a non-admin gets
--     an error instead of a misleading "0 problems";
--   * they run as the CALLER (security invoker), so the table's own admin-only read rule applies
--     as well. Neither layer can be bypassed alone.
-- Dates: [p_from, p_to), default the last 30 days. created_at is rounded to the hour, so finer
-- ranges make no sense.

-- Shared guard: admin check + a sane date range. Returns nothing; raises on a bad call.
create function public.dashboard_check(p_from timestamptz, p_to timestamptz)
returns void
language plpgsql
stable
set search_path = ''
as $$
begin
  if not public.is_admin() then
    raise exception 'admins only' using errcode = '42501';
  end if;
  if p_from is null or p_to is null or p_from >= p_to then
    raise exception 'p_from must be before p_to' using errcode = '22023';
  end if;
end;
$$;

-- Section 1: headline numbers.
create function public.dashboard_summary(
  p_from timestamptz default now() - interval '30 days',
  p_to   timestamptz default now())
returns table (
  total bigint, verified bigint, needs_review bigint, unverified bigint,
  tagged bigint, untagged bigint, awaiting_review bigint)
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
           count(*) filter (where l.needs_review)
    from public.problems_log l
    where l.created_at >= p_from and l.created_at < p_to;
end;
$$;

-- Sections 3-5: counts per value of one column, split by verification badge. The column comes
-- from a fixed list (a CASE, not dynamic SQL), so no caller input ever becomes SQL.
-- Untagged rows are reported as 'untagged', never dropped.
create function public.dashboard_breakdown(
  p_dimension text,
  p_from timestamptz default now() - interval '30 days',
  p_to   timestamptz default now())
returns table (
  value text, total bigint, verified bigint, needs_review bigint, unverified bigint)
language plpgsql
stable
set search_path = ''
as $$
begin
  perform public.dashboard_check(p_from, p_to);
  if p_dimension is null or p_dimension not in ('topic', 'subtopic', 'grade_level', 'difficulty', 'verification') then
    raise exception 'p_dimension must be one of topic, subtopic, grade_level, difficulty, verification'
      using errcode = '22023';
  end if;
  return query
    select coalesce(case p_dimension
                      when 'topic'        then l.topic
                      when 'subtopic'     then l.topic || ' / ' || l.subtopic
                      when 'grade_level'  then l.grade_level
                      when 'difficulty'   then l.difficulty
                      when 'verification' then l.verification
                    end, 'untagged') as value,
           count(*),
           count(*) filter (where l.verification = 'verified'),
           count(*) filter (where l.verification = 'needs_review'),
           count(*) filter (where l.verification = 'unverified')
    from public.problems_log l
    where l.created_at >= p_from and l.created_at < p_to
    group by 1
    order by 2 desc, 1;
end;
$$;

-- Section 2, v1: most-asked problems by the formula card that solved them. Card names live in the
-- engine (GET /cards), so this returns the card id and its topic; the page looks up the name.
-- v2 (grouping by meaning with embeddings) comes with the similar-problems work.
create function public.dashboard_most_asked(
  p_from  timestamptz default now() - interval '30 days',
  p_to    timestamptz default now(),
  p_limit integer default 10)
returns table (matched_card text, topic text, subtopic text, total bigint)
language plpgsql
stable
set search_path = ''
as $$
begin
  perform public.dashboard_check(p_from, p_to);
  if p_limit is null or p_limit < 1 or p_limit > 100 then
    raise exception 'p_limit must be between 1 and 100' using errcode = '22023';
  end if;
  return query
    select l.matched_card, min(l.topic), min(l.subtopic), count(*)
    from public.problems_log l
    where l.created_at >= p_from and l.created_at < p_to
      and l.matched_card is not null
    group by l.matched_card
    order by 4 desc, 1
    limit p_limit;
end;
$$;

-- Only signed-in users may even call them (and only admins get past the check).
revoke execute on function public.dashboard_check(timestamptz, timestamptz) from public, anon;
revoke execute on function public.dashboard_summary(timestamptz, timestamptz) from public, anon;
revoke execute on function public.dashboard_breakdown(text, timestamptz, timestamptz) from public, anon;
revoke execute on function public.dashboard_most_asked(timestamptz, timestamptz, integer) from public, anon;
grant execute on function public.dashboard_check(timestamptz, timestamptz) to authenticated;
grant execute on function public.dashboard_summary(timestamptz, timestamptz) to authenticated;
grant execute on function public.dashboard_breakdown(text, timestamptz, timestamptz) to authenticated;
grant execute on function public.dashboard_most_asked(timestamptz, timestamptz, integer) to authenticated;
