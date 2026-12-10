-- Data retention for problems_log (plan week 9; docs/data-retention-policy.md).
--
-- Saved problems are kept for a fixed number of days, then deleted automatically every night.
-- 90 days, agreed by the CI/CD lead on 2026-12-08 (conditions: embeddings deleted too; names, emails and phones
-- removed before saving; backups kept 30 days). See docs/data-retention-policy.md.
--
--   data_retention     one row per table: how many days to keep (7 to 3650). Changing the period
--                      is a one-line update, no code change. Admins can read it; nobody can change
--                      it from a browser.
--   purge_expired_problems(p_now)
--                      deletes problems_log rows older than the period and returns how many. Not
--                      callable from the API; only the nightly job (database owner) runs it.
--                      p_now exists so tests can run it at a fixed time; the job uses now().
--   cron job           'purge-expired-problems', daily at 03:30 UTC (next to the guest clean-up).

create table public.data_retention (
  table_name  text primary key check (table_name in ('problems_log')),
  keep_days   integer not null check (keep_days between 7 and 3650),
  updated_at  timestamptz not null default now()
);

insert into public.data_retention (table_name, keep_days) values ('problems_log', 90);

alter table public.data_retention enable row level security;
create policy "admins read retention" on public.data_retention
  for select to authenticated using ((select public.is_admin()));
revoke all on public.data_retention from anon, authenticated;
grant select on public.data_retention to authenticated;

create function public.purge_expired_problems(p_now timestamptz default now())
returns integer
language plpgsql
set search_path = ''
as $$
declare
  v_days integer;
  v_deleted integer;
begin
  select keep_days into v_days from public.data_retention where table_name = 'problems_log';
  if v_days is null then
    raise exception 'no retention period set for problems_log' using errcode = '22023';
  end if;
  delete from public.problems_log where created_at < p_now - make_interval(days => v_days);
  get diagnostics v_deleted = row_count;
  return v_deleted;
end;
$$;

revoke execute on function public.purge_expired_problems(timestamptz) from public, anon, authenticated;

create extension if not exists pg_cron;
select cron.schedule('purge-expired-problems', '30 3 * * *', $$ select public.purge_expired_problems(); $$);
