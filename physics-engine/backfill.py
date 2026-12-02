"""
BACKFILL -- fills in what the live worker couldn't: missing tags and missing embeddings on
problems_log rows (for example rows saved while the AI was down or its free quota was used up,
and rows saved before embeddings existed).

Run by the server operator, by hand or on a schedule:
    export SUPABASE_URL=...  SUPABASE_SECRET_KEY=...  GEMINI_API_KEY=...
    python3 backfill.py --dry-run          # only count what is missing; no AI calls, no writes
    python3 backfill.py                    # fill up to 20 tags and 20 embeddings
    python3 backfill.py --only embeddings --limit 50

SAFE TO RUN ANY TIME, ANY NUMBER OF TIMES:
  * it only touches rows that are still missing something (topic IS NULL / embedding IS NULL);
  * every write is conditional on that still being true, so a tag an admin corrected a moment
    ago -- even on the same row -- is never overwritten, and two runs never fight;
  * it stops a job at the first "quota used up" reply (429): retrying would only burn quota;
  * it prints ids and counts only, never problem text.
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "engine"))

# engine/ imports -- must come AFTER the sys.path insert above.
from classifier import ClassifyError, GeminiClassifierLLM, classify   # noqa: E402
from embeddings import EmbedError, GeminiEmbedder, to_pgvector         # noqa: E402
from problem_log import LogError, SupabaseLogStore, tag_fields         # noqa: E402


def _card_solution(matched_card):
    """Rebuild the part of the engine's solution that classify() reads, so a row the engine
    solved with a formula card gets that card's trusted topic, as it would have live."""
    if not matched_card:
        return None
    return {"route": "deterministic_script", "retrieve": {"matched": matched_card}}


def _quota(err):
    return "429" in str(err)


def fill_tags(store, llm, limit, pause=0.0, sleep=time.sleep, extra=""):
    """Tag up to `limit` untagged rows, oldest first. Returns a dict of counts.
    `extra` narrows the rows with more REST filters (tests use it to stay on their own rows)."""
    counts = {"tagged": 0, "failed": 0, "skipped": 0, "stopped_on_quota": False}
    rows = store.select(f"select=id,problem_text,matched_card&topic=is.null&order=created_at.asc&limit={limit}"
                        + (f"&{extra}" if extra else ""))
    for n, r in enumerate(rows):
        if n and pause:
            sleep(pause)
        try:
            c = classify(r["problem_text"], solution=_card_solution(r.get("matched_card")), llm=llm)
        except ClassifyError as e:
            print(f"[backfill] row {r['id']} not tagged: {e}", file=sys.stderr)
            counts["failed"] += 1
            if _quota(e):
                counts["stopped_on_quota"] = True
                break
            continue
        # Only while still untagged: never overwrite a tag set meanwhile (admin or another run).
        if store.update(r["id"], tag_fields(c), only_if="topic=is.null"):
            counts["tagged"] += 1
        else:
            counts["skipped"] += 1
    return counts


def fill_embeddings(store, embedder, limit, pause=0.0, sleep=time.sleep, extra=""):
    """Embed up to `limit` rows that have no embedding, oldest first. Returns a dict of counts."""
    counts = {"embedded": 0, "failed": 0, "skipped": 0, "stopped_on_quota": False}
    rows = store.select(f"select=id,problem_text&embedding=is.null&order=created_at.asc&limit={limit}"
                        + (f"&{extra}" if extra else ""))
    for n, r in enumerate(rows):
        if n and pause:
            sleep(pause)
        try:
            values = embedder(r["problem_text"])
        except EmbedError as e:
            print(f"[backfill] row {r['id']} not embedded: {e}", file=sys.stderr)
            counts["failed"] += 1
            if _quota(e):
                counts["stopped_on_quota"] = True
                break
            continue
        if store.update(r["id"], {"embedding": to_pgvector(values), "embedding_model": embedder.model},
                        only_if="embedding=is.null"):
            counts["embedded"] += 1
        else:
            counts["skipped"] += 1
    return counts


def count_missing(store):
    """How many rows lack tags / embeddings (ids only are read; capped at 1000 per kind)."""
    return {"untagged": len(store.select("select=id&topic=is.null&limit=1000")),
            "unembedded": len(store.select("select=id&embedding=is.null&limit=1000"))}


def _tag_llm():
    models = [m.strip() for m in os.environ.get("GEMINI_TAG_MODELS", "").split(",") if m.strip()]
    return GeminiClassifierLLM(models=models) if models else GeminiClassifierLLM()


def main(argv=None):
    ap = argparse.ArgumentParser(description="Fill missing tags and embeddings in problems_log.")
    ap.add_argument("--only", choices=["tags", "embeddings"], help="run just one of the two jobs")
    ap.add_argument("--limit", type=int, default=20, help="rows per job (default 20: the free AI tier is small)")
    ap.add_argument("--pause", type=float, default=4.0, help="seconds between AI calls (free-tier pacing)")
    ap.add_argument("--dry-run", action="store_true", help="only count what is missing")
    args = ap.parse_args(argv)
    if not (os.environ.get("SUPABASE_URL") and os.environ.get("SUPABASE_SECRET_KEY")):
        sys.exit("Set SUPABASE_URL and SUPABASE_SECRET_KEY (the server's secret key).")
    if not 1 <= args.limit <= 1000:
        sys.exit("--limit must be between 1 and 1000")
    store = SupabaseLogStore()
    try:
        print("missing:", count_missing(store))
        if args.dry_run:
            return 0
        if args.only in (None, "tags"):
            print("tags:", fill_tags(store, _tag_llm(), args.limit, args.pause))
        if args.only in (None, "embeddings"):
            print("embeddings:", fill_embeddings(store, GeminiEmbedder(), args.limit, args.pause))
    except LogError as e:
        sys.exit(f"Supabase: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
