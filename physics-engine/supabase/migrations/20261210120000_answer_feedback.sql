-- "Was this helpful?" on answers (co-op plan task 4).
--
-- What is stored, per click: helpful yes/no, an optional reason picked from a fixed list,
-- the answer's label, the mode (Answer or Hints) and the formula card used. Nothing else.
--
-- Design decisions (2026-12-10):
--   1. No user id and no problem text, the same identity scope as problems_log: the table can
--      say "answers from card X were marked unhelpful", never who said so or what they typed.
--      No free-text comment either: free text would need the server's name/email cleaning
--      (redact.py), and a fixed reason list answers the question admins actually have.
--   2. created_at is rounded to the hour, like problems_log, and the database enforces it.
--   3. Browsers can't insert directly. They call submit_answer_feedback(), which checks the
--      caller is signed in (guests count) and caps clicks per account per day. The cap lives
--      in a separate table keyed by user, so the feedback rows themselves stay anonymous.
--   4. Admins read the table (RLS). Nobody can change or delete a row from a browser.

-- 1. The feedback itself.
create table public.answer_feedback (
  id           uuid primary key default gen_random_uuid(),
  helpful      boolean not null,
  -- Only for "not helpful", and only from this list (same values as the frontend's REASONS).
  reason       text check (reason in ('wrong_answer', 'misread_problem', 'hard_to_follow', 'not_covered')),
  verification text not null check (verification in ('verified', 'needs_review', 'unverified')),
  mode         text not null check (mode in ('solve', 'tutor')),
  card_id      text check (char_length(card_id) between 1 and 100),
  created_at   timestamptz not null default (date_trunc('hour', now() at time zone 'utc') at time zone 'utc'),

  constraint answer_feedback_created_at_whole_hour
    check (created_at = date_trunc('hour', created_at at time zone 'utc') at time zone 'utc'),
  constraint answer_feedback_reason_only_when_unhelpful
    check (reason is null or not helpful)
);

alter table public.answer_feedback enable row level security;

create policy "answer_feedback: admins read" on public.answer_feedback
  for select to authenticated
  using ((select public.is_admin()));

-- Least privilege (see 20261207160000_security_hardening.sql): admins read through RLS; every
-- write goes through submit_answer_feedback().
revoke all on public.answer_feedback from anon, authenticated;
grant select on public.answer_feedback to authenticated;

create index answer_feedback_created_at_idx on public.answer_feedback (created_at);
create index answer_feedback_card_idx       on public.answer_feedback (card_id, helpful);

-- 2. Clicks per account per UTC day. No policies and no browser privileges: only
--    submit_answer_feedback() (definer) touches it. Deleted with the account.
create table public.answer_feedback_usage (
  user_id uuid primary key references auth.users (id) on delete cascade,
  day     date not null,
  used    int not null default 0 check (used >= 0)
);
alter table public.answer_feedback_usage enable row level security;
revoke all on public.answer_feedback_usage from anon, authenticated;

-- 3. The only way in. Returns nothing on success; raises on a bad value or the daily cap.
--    Error codes, so the browser can tell them apart:
--      28000  not signed in
--      22023  a value outside the allowed list
--      P0001  daily cap reached (message 'feedback_limit')
create function public.submit_answer_feedback(
  p_helpful      boolean,
  p_reason       text,
  p_verification text,
  p_mode         text,
  p_card_id      text
)
returns void
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_user  uuid := (select auth.uid());
  v_today date := (now() at time zone 'utc')::date;
  v_used  int;
  -- Generous for real use (one click per answer), small enough to stop a script filling
  -- the table. One fixed number, like the guest limits; change it here if it ever bites.
  v_cap   constant int := 100;
begin
  if v_user is null then
    raise exception 'sign in to send feedback' using errcode = '28000';
  end if;
  if p_helpful is null
     or (p_reason is not null and p_reason not in ('wrong_answer', 'misread_problem', 'hard_to_follow', 'not_covered'))
     or (p_reason is not null and p_helpful)
     or p_verification is null or p_verification not in ('verified', 'needs_review', 'unverified')
     or p_mode is null or p_mode not in ('solve', 'tutor')
     or (p_card_id is not null and char_length(p_card_id) not between 1 and 100) then
    raise exception 'invalid feedback' using errcode = '22023';
  end if;

  -- Count first, with a row lock, so two tabs can't both take the last click of the day.
  insert into public.answer_feedback_usage (user_id, day, used) values (v_user, v_today, 0)
    on conflict (user_id) do nothing;
  select used into v_used from public.answer_feedback_usage where user_id = v_user for update;
  update public.answer_feedback_usage
     set used = case when day = v_today then used + 1 else 1 end,
         day  = v_today
   where user_id = v_user
   returning used into v_used;
  if v_used > v_cap then
    raise exception 'feedback_limit' using errcode = 'P0001';
  end if;

  insert into public.answer_feedback (helpful, reason, verification, mode, card_id)
  values (p_helpful, p_reason, p_verification, p_mode, p_card_id);
end;
$$;

-- Supabase lets every role run new public functions by default. Signed-in users (including
-- guests) may call this one; signed-out visitors may not.
revoke execute on function public.submit_answer_feedback(boolean, text, text, text, text) from public, anon;
grant execute on function public.submit_answer_feedback(boolean, text, text, text, text) to authenticated;