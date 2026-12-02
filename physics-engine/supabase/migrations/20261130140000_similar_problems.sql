-- "Find similar problems" over problems_log embeddings (plan week 6).
--
-- Two ways in, both ADMINS ONLY (the results are other students' problem text, which may still
-- contain names; opening this to students is a separate privacy decision, Q6):
--   similar_problems(id)           -- "problems like this one", for the history page; no AI call,
--                                     the embeddings are already stored
--   match_problems(embedding)      -- "problems like this text"; the server embeds the typed text
--                                     and calls this with the admin's own sign-in
--
-- similarity = 1 - cosine distance: 1 means the same meaning, around 0.5 unrelated. The default
-- cutoff of 0.75 comes from the 13-14 Oct prototype and the 30 Nov re-check (a reworded problem
-- scored 0.904, an unrelated one 0.502). Ordering by `embedding <=> target` lets the HNSW index
-- find the nearest rows quickly; the cutoff is applied after.
-- Same security pattern as the dashboard functions: an is_admin() check that refuses everyone
-- else (42501), and security invoker, so the table's admin-only read rule applies too.

create function public.match_problems(
  p_embedding      extensions.vector,
  p_limit          integer default 5,
  p_min_similarity double precision default 0.75,
  p_exclude        uuid default null)
returns table (
  id uuid, problem_text text, topic text, subtopic text, verification text,
  created_at timestamptz, similarity double precision)
language plpgsql
stable
set search_path = ''
as $$
begin
  if not public.is_admin() then
    raise exception 'admins only' using errcode = '42501';
  end if;
  if p_embedding is null or extensions.vector_dims(p_embedding) <> 768 then
    raise exception 'p_embedding must have 768 numbers' using errcode = '22023';
  end if;
  if p_limit is null or p_limit < 1 or p_limit > 50 then
    raise exception 'p_limit must be between 1 and 50' using errcode = '22023';
  end if;
  if p_min_similarity is null or p_min_similarity < 0 or p_min_similarity > 1 then
    raise exception 'p_min_similarity must be between 0 and 1' using errcode = '22023';
  end if;
  return query
    select n.id, n.problem_text, n.topic, n.subtopic, n.verification, n.created_at, n.similarity
    from (
      select l.id, l.problem_text, l.topic, l.subtopic, l.verification, l.created_at,
             1 - (l.embedding operator(extensions.<=>) p_embedding) as similarity
      from public.problems_log l
      where l.embedding is not null
        and (p_exclude is null or l.id <> p_exclude)
      order by l.embedding operator(extensions.<=>) p_embedding
      limit p_limit
    ) n
    where n.similarity >= p_min_similarity
    order by n.similarity desc;
end;
$$;

create function public.similar_problems(
  p_id             uuid,
  p_limit          integer default 5,
  p_min_similarity double precision default 0.75)
returns table (
  id uuid, problem_text text, topic text, subtopic text, verification text,
  created_at timestamptz, similarity double precision)
language plpgsql
stable
set search_path = ''
as $$
declare
  v_embedding extensions.vector;
begin
  if not public.is_admin() then
    raise exception 'admins only' using errcode = '42501';
  end if;
  select l.embedding into v_embedding from public.problems_log l where l.id = p_id;
  if not found then
    raise exception 'no such problem' using errcode = '22023';
  end if;
  if v_embedding is null then
    raise exception 'this problem has no embedding yet (run backfill.py)' using errcode = '22023';
  end if;
  return query select * from public.match_problems(v_embedding, p_limit, p_min_similarity, p_id);
end;
$$;

revoke execute on function public.match_problems(extensions.vector, integer, double precision, uuid) from public, anon;
revoke execute on function public.similar_problems(uuid, integer, double precision) from public, anon;
grant execute on function public.match_problems(extensions.vector, integer, double precision, uuid) to authenticated;
grant execute on function public.similar_problems(uuid, integer, double precision) to authenticated;
