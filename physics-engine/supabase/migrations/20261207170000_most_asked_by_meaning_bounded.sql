-- Fix: dashboard_most_asked_by_meaning compared its sample against ALL problems (found by the load test).
--
-- p_max_rows limited only the problems being grouped (the newest 1,000), but each of them was compared
-- with EVERY problem in the date range. With 10,000 problems in range that is ~10 million comparisons of
-- 768 numbers, past the API's 8-second statement limit, so the dashboard got a server error (500).
--
-- Now both sides use the same sample: the newest p_max_rows problems with an embedding. The work is at
-- most p_max_rows squared (1,000 -> about 1 million comparisons, ~2 s), however many problems exist.
-- The result is "the most-asked questions among the newest p_max_rows", which is what the parameter
-- always promised. Same signature, so the dashboard needs no change.

create or replace function public.dashboard_most_asked_by_meaning(
  p_from           timestamptz default now() - interval '30 days',
  p_to             timestamptz default now(),
  p_limit          integer default 10,
  p_min_similarity double precision default 0.85,
  p_max_rows       integer default 1000)
returns table (
  representative_id uuid, example_text text, topic text, subtopic text, group_size bigint)
language plpgsql
volatile   -- it builds temporary working tables (dropped at the end); stored data is never changed
set search_path = ''
as $$
declare
  v_taken uuid[] := '{}';
  v_rep record;
  v_members uuid[];
  v_groups integer := 0;
begin
  perform public.dashboard_check(p_from, p_to);
  if p_limit is null or p_limit < 1 or p_limit > 100 then
    raise exception 'p_limit must be between 1 and 100' using errcode = '22023';
  end if;
  if p_min_similarity is null or p_min_similarity < 0.5 or p_min_similarity > 1 then
    raise exception 'p_min_similarity must be between 0.5 and 1' using errcode = '22023';
  end if;
  if p_max_rows is null or p_max_rows < 1 or p_max_rows > 5000 then
    raise exception 'p_max_rows must be between 1 and 5000' using errcode = '22023';
  end if;

  -- 1. The sample: the newest p_max_rows problems in range that have an embedding.
  create temporary table if not exists pg_temp.most_asked_sample (
    id uuid primary key, problem_text text, topic text, subtopic text, created_at timestamptz,
    embedding extensions.vector) on commit drop;
  truncate pg_temp.most_asked_sample;
  insert into pg_temp.most_asked_sample
  select x.id, x.problem_text, x.topic, x.subtopic, x.created_at, x.embedding
  from public.problems_log x
  where x.embedding is not null and x.created_at >= p_from and x.created_at < p_to
  order by x.created_at desc
  limit p_max_rows;

  -- 2. Each sampled problem's near neighbours, looked for WITHIN the sample only.
  create temporary table if not exists pg_temp.most_asked_nbrs (
    id uuid primary key, problem_text text, topic text, subtopic text, created_at timestamptz,
    nbrs uuid[]) on commit drop;
  truncate pg_temp.most_asked_nbrs;
  insert into pg_temp.most_asked_nbrs
  select l.id, l.problem_text, l.topic, l.subtopic, l.created_at,
         array(select o.id from pg_temp.most_asked_sample o
               where o.id <> l.id
                 and 1 - (o.embedding operator(extensions.<=>) l.embedding) >= p_min_similarity)
  from pg_temp.most_asked_sample l;

  -- 3. Greedy grouping, as before.
  loop
    exit when v_groups >= p_limit;
    select n.id, n.problem_text, n.topic, n.subtopic,
           array(select m from unnest(n.nbrs) m where m <> all (v_taken)) as free_nbrs
      into v_rep
      from pg_temp.most_asked_nbrs n
     where n.id <> all (v_taken)
     order by cardinality(array(select m from unnest(n.nbrs) m where m <> all (v_taken))) desc,
              n.created_at, n.id
     limit 1;
    exit when not found;
    v_members := v_rep.free_nbrs || v_rep.id;
    v_taken := v_taken || v_members;
    v_groups := v_groups + 1;
    representative_id := v_rep.id;
    example_text := v_rep.problem_text;
    topic := v_rep.topic;
    subtopic := v_rep.subtopic;
    group_size := cardinality(v_members);
    return next;
  end loop;
end;
$$;
