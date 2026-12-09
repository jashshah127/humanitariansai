-- Quality-signal alert: notice when the share of Unverified answers jumps (plan week 7).
--
-- A sudden rise in Unverified answers usually means something broke, not that students changed:
-- a parser model change, an AI outage, a bad deploy. So once an hour the database compares the
-- last 24 hours with the 14 days before them, and records an alert admins see on the dashboard.
--
-- When does it fire? All three must hold (starting values, easy to tune):
--   * at least p_min_problems (10) problems in the last 24 h -- one bad answer on a quiet day
--     must not set it off
--   * at least p_min_problems in the baseline too -- with no history there is no "normal" yet
--   * the recent Unverified share is at least p_jump (0.20 = 20 percentage points) above the
--     baseline share
-- Only one alert per spike: no new alert while one was raised within the last 24 h.
--
-- Security:
--   admin_alerts   admins read; admins may only ACKNOWLEDGE (two columns); nobody inserts or
--                  deletes from a browser -- alerts come only from the hourly check.
--   functions      the computation and the hourly check are not callable from the API (the
--                  scheduler runs as the database owner); admins get read-only numbers through
--                  dashboard_unverified_status(), which checks is_admin() first.

create table public.admin_alerts (
  id                uuid primary key default gen_random_uuid(),
  kind              text not null check (kind in ('unverified_spike')),
  created_at        timestamptz not null default now(),
  window_start      timestamptz not null,
  window_end        timestamptz not null,
  recent_total      integer not null,
  recent_unverified integer not null,
  recent_share      double precision not null,
  baseline_total    integer not null,
  baseline_share    double precision not null,
  message           text not null,
  acknowledged_at   timestamptz,
  acknowledged_by   uuid references auth.users (id) on delete set null
);

alter table public.admin_alerts enable row level security;

create policy "admins read alerts" on public.admin_alerts
  for select to authenticated using ((select public.is_admin()));
create policy "admins acknowledge alerts" on public.admin_alerts
  for update to authenticated using ((select public.is_admin())) with check ((select public.is_admin()));

revoke all on public.admin_alerts from anon, authenticated;
grant select on public.admin_alerts to authenticated;
grant update (acknowledged_at, acknowledged_by) on public.admin_alerts to authenticated;

create index admin_alerts_open_idx on public.admin_alerts (created_at desc) where acknowledged_at is null;

-- The numbers, with no permission check of its own: only the two functions below call it.
create function public.unverified_spike_compute(
  p_at            timestamptz,
  p_window        interval,
  p_baseline      interval,
  p_min_problems  integer,
  p_jump          double precision)
returns table (
  window_start timestamptz, window_end timestamptz,
  recent_total bigint, recent_unverified bigint, recent_share double precision,
  baseline_total bigint, baseline_share double precision, is_spike boolean)
language sql
stable
set search_path = ''
as $$
  with r as (
    select count(*) as total, count(*) filter (where verification = 'unverified') as unv
    from public.problems_log where created_at >= p_at - p_window and created_at < p_at),
  b as (
    select count(*) as total, count(*) filter (where verification = 'unverified') as unv
    from public.problems_log where created_at >= p_at - p_window - p_baseline and created_at < p_at - p_window)
  select p_at - p_window, p_at,
         r.total, r.unv, case when r.total > 0 then r.unv::double precision / r.total else 0 end,
         b.total, case when b.total > 0 then b.unv::double precision / b.total else 0 end,
         r.total >= p_min_problems and b.total >= p_min_problems
           and (r.unv::double precision / nullif(r.total, 0))
               - (b.unv::double precision / nullif(b.total, 0)) >= p_jump
  from r, b;
$$;

-- The hourly check: records at most one alert per spike. Returns true when it raised one.
create function public.check_unverified_spike(
  p_at            timestamptz default now(),
  p_window        interval default '24 hours',
  p_baseline      interval default '14 days',
  p_min_problems  integer default 10,
  p_jump          double precision default 0.20)
returns boolean
language plpgsql
set search_path = ''
as $$
declare
  s record;
begin
  select * into s from public.unverified_spike_compute(p_at, p_window, p_baseline, p_min_problems, p_jump);
  if not coalesce(s.is_spike, false) then
    return false;
  end if;
  if exists (select 1 from public.admin_alerts a
             where a.kind = 'unverified_spike' and a.window_end > p_at - p_window and a.window_end <= p_at) then
    return false;   -- already raised for this spike
  end if;
  insert into public.admin_alerts (kind, window_start, window_end, recent_total, recent_unverified,
                                   recent_share, baseline_total, baseline_share, message)
  values ('unverified_spike', s.window_start, s.window_end, s.recent_total, s.recent_unverified,
          s.recent_share, s.baseline_total, s.baseline_share,
          format('Unverified answers jumped to %s%% (%s of %s) in the last 24 hours, from %s%% over the '
                 'previous 14 days. Check the parser model, the AI provider and recent deploys.',
                 round((s.recent_share * 100)::numeric), s.recent_unverified, s.recent_total,
                 round((s.baseline_share * 100)::numeric)));
  return true;
end;
$$;

-- For the dashboard: the current numbers, admins only, read-only.
create function public.dashboard_unverified_status()
returns table (
  window_start timestamptz, window_end timestamptz,
  recent_total bigint, recent_unverified bigint, recent_share double precision,
  baseline_total bigint, baseline_share double precision, is_spike boolean)
language plpgsql
stable
security definer   -- reads all rows to compute shares; the admin check below guards it
set search_path = ''
as $$
begin
  if not public.is_admin() then
    raise exception 'admins only' using errcode = '42501';
  end if;
  return query select * from public.unverified_spike_compute(now(), '24 hours', '14 days', 10, 0.20);
end;
$$;

revoke execute on function public.unverified_spike_compute(timestamptz, interval, interval, integer, double precision) from public, anon, authenticated;
revoke execute on function public.check_unverified_spike(timestamptz, interval, interval, integer, double precision) from public, anon, authenticated;
revoke execute on function public.dashboard_unverified_status() from public, anon;
grant execute on function public.dashboard_unverified_status() to authenticated;

-- Every hour at :05 (problems_log times are rounded to the hour).
create extension if not exists pg_cron;
select cron.schedule('unverified-spike-check', '5 * * * *', $$ select public.check_unverified_spike(); $$);
