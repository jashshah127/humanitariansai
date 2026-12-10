-- Weekly admin digest (plan week 10).
--
-- Once a week digest.py reads last week's numbers with digest_numbers(), asks the AI for a short summary,
-- and saves both here. The AI only ever sees these NUMBERS and topic / formula-card names: never a
-- student's problem text (the free AI tier may keep what it is sent).
--
-- Admins read digests from the app; nobody writes them from a browser. Only the server key (the
-- digest script) can run digest_numbers() and save a digest.

create table public.admin_digests (
  week_start  date primary key check (extract(isodow from week_start) = 1),   -- a Monday (UTC)
  week_end    date not null,
  numbers     jsonb not null,
  summary     text not null check (length(summary) between 1 and 2000),
  source      text not null check (source in ('ai', 'plain')),   -- plain = AI unavailable or rejected
  model       text,
  created_at  timestamptz not null default now(),
  check (week_end = week_start + 7)
);

alter table public.admin_digests enable row level security;

create policy "admins read digests" on public.admin_digests
  for select to authenticated using ((select public.is_admin()));

revoke all on public.admin_digests from anon, authenticated;
grant select on public.admin_digests to authenticated;

-- One week's numbers, [p_week_start, p_week_start + 7 days) in UTC. Counts and names only.
create function public.digest_numbers(p_week_start date)
returns jsonb
language plpgsql
stable
set search_path = ''
as $$
declare
  v_from timestamptz;
  v_to   timestamptz;
  v      jsonb;
begin
  if p_week_start is null or extract(isodow from p_week_start) <> 1 then
    raise exception 'p_week_start must be a Monday' using errcode = '22023';
  end if;
  v_from := p_week_start::timestamp at time zone 'UTC';
  v_to   := v_from + interval '7 days';

  select jsonb_build_object(
    'week_start',   p_week_start,
    'week_end',     p_week_start + 7,
    'total',        count(*),
    'verified',     count(*) filter (where l.verification = 'verified'),
    'needs_review', count(*) filter (where l.verification = 'needs_review'),
    'unverified',   count(*) filter (where l.verification = 'unverified'),
    'untagged',     count(*) filter (where l.topic is null),
    'previous_week_total',
      (select count(*) from public.problems_log p
        where p.created_at >= v_from - interval '7 days' and p.created_at < v_from),
    'top_topics', coalesce((
      select jsonb_agg(jsonb_build_object('topic', t.topic, 'count', t.n, 'unverified', t.u) order by t.n desc, t.topic)
      from (select x.topic, count(*) as n, count(*) filter (where x.verification = 'unverified') as u
              from public.problems_log x
             where x.created_at >= v_from and x.created_at < v_to and x.topic is not null
             group by x.topic order by count(*) desc, x.topic limit 5) t), '[]'::jsonb),
    'top_cards', coalesce((
      select jsonb_agg(jsonb_build_object('card', c.matched_card, 'count', c.n) order by c.n desc, c.matched_card)
      from (select x.matched_card, count(*) as n
              from public.problems_log x
             where x.created_at >= v_from and x.created_at < v_to and x.matched_card is not null
             group by x.matched_card order by count(*) desc, x.matched_card limit 5) c), '[]'::jsonb),
    'alerts',
      (select count(*) from public.admin_alerts a where a.window_end >= v_from and a.window_end < v_to)
  )
  into v
  from public.problems_log l
  where l.created_at >= v_from and l.created_at < v_to;

  return v;
end;
$$;

revoke execute on function public.digest_numbers(date) from public, anon, authenticated;
grant execute on function public.digest_numbers(date) to service_role;
