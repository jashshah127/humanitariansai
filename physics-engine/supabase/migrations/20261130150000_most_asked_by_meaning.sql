-- Most-asked problems, v2: grouped by MEANING (docs/admin-dashboard-design.md, section 4).
--
-- v1 (dashboard_most_asked) counts problems by the formula card that solved them, so it misses
-- every problem the engine couldn't solve. v2 groups problems whose embeddings are near-
-- duplicates -- "two masses over a pulley" and "Atwood machine, 4 kg and 6 kg" count together --
-- solved or not.
--
-- How (greedy grouping, no extra library):
--   1. for every problem in the range, find its near neighbours (similarity >= p_min_similarity,
--      default 0.85: stricter than the 0.75 search cutoff, because a group should be "the same
--      question", not merely related)
--   2. take the problem with the most neighbours as a group's representative; its group is it
--      plus its neighbours not already in an earlier group; repeat
-- Each problem is counted in at most one group. Returns one example text per group (admins can
-- read every row anyway), its topic, and the group size.
-- Cost: every problem is compared with every other in the range, so time grows with the SQUARE
-- of the count. Measured locally (30 Nov): 1,000 problems ~1.8 s. Hence p_max_rows (newest first)
-- defaults to 1,000 and is capped at 5,000. To scale past that, compute the groups in the batch run
-- and store them, or use the HNSW index with a fixed number of neighbours per problem.

create function public.dashboard_most_asked_by_meaning(
  p_from           timestamptz default now() - interval '30 days',
  p_to             timestamptz default now(),
  p_limit          integer default 10,
  p_min_similarity double precision default 0.85,
  p_max_rows       integer default 1000)
returns table (
  representative_id uuid, example_text text, topic text, subtopic text, group_size bigint)
language plpgsql
volatile   -- it builds a temporary working table (dropped at the end); stored data is never changed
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

  -- Problems in range with an embedding, each with its near-neighbour list (within the range).
  create temporary table if not exists pg_temp.most_asked_nbrs (
    id uuid primary key, problem_text text, topic text, subtopic text, created_at timestamptz,
    nbrs uuid[]) on commit drop;
  truncate pg_temp.most_asked_nbrs;
  insert into pg_temp.most_asked_nbrs
  select l.id, l.problem_text, l.topic, l.subtopic, l.created_at,
         array(select o.id from public.problems_log o
               where o.embedding is not null and o.id <> l.id
                 and o.created_at >= p_from and o.created_at < p_to
                 and 1 - (o.embedding operator(extensions.<=>) l.embedding) >= p_min_similarity)
  from (select * from public.problems_log x
        where x.embedding is not null and x.created_at >= p_from and x.created_at < p_to
        order by x.created_at desc limit p_max_rows) l;

  loop
    exit when v_groups >= p_limit;
    -- The untaken problem with the most untaken neighbours leads the next group
    -- (ties: the older problem, then the id, so results are stable).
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

revoke execute on function public.dashboard_most_asked_by_meaning(timestamptz, timestamptz, integer, double precision, integer) from public, anon;
grant execute on function public.dashboard_most_asked_by_meaning(timestamptz, timestamptz, integer, double precision, integer) to authenticated;
