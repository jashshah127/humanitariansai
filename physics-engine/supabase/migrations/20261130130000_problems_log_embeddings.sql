-- Embeddings for problems_log: the base for "find similar problems" and for grouping
-- most-asked problems by meaning (plan week 6; docs/admin-dashboard-design.md, section 4).
--
-- An embedding is a list of numbers that captures what a problem means, so problems worded
-- differently but asking the same thing land close together. Choices tested in the 13-14 Oct
-- prototype (office doc 04):
--   model   gemini-embedding-001, asked for 768 numbers (the full 3,072 are too many for
--           pgvector's indexes, which stop at 2,000; 768 ranked the golden set just as well)
--   measure cosine distance, with an HNSW index built for that same distance
--
-- The server fills the column once, when a problem is saved (secret key). Browsers can't write
-- it: the admin-edit migration grants browsers only six tag columns.

create extension if not exists vector with schema extensions;

-- The hosted project already had pgvector, installed in `public` by the 13-14 Oct prototype
-- (tables vector_playground and problem_history use it). Move it to `extensions`, where Supabase
-- recommends extensions live (its security advisor flags ones in public) and where this project's
-- functions look for it. Existing columns keep working: they refer to the type itself, not to its
-- schema name. Rehearsed on a scratch copy (30 Nov): old rows and similarity scores unchanged.
-- Where pgvector is already in `extensions` (a fresh database), this does nothing.
do $$
begin
  if exists (select 1 from pg_extension e join pg_namespace n on n.oid = e.extnamespace
             where e.extname = 'vector' and n.nspname <> 'extensions') then
    alter extension vector set schema extensions;
  end if;
end;
$$;

alter table public.problems_log
  add column embedding       extensions.vector(768),
  add column embedding_model text;

-- An embedding always records which model made it (numbers from different models can't be
-- compared), and a model name never sits on a row without an embedding.
alter table public.problems_log
  add constraint problems_log_embedding_with_model
    check ((embedding is null) = (embedding_model is null));

-- HNSW: fast nearest-neighbour search. It must use the same distance as the queries (<=>).
create index problems_log_embedding_idx
  on public.problems_log using hnsw (embedding extensions.vector_cosine_ops);
