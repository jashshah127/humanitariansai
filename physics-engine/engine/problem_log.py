"""
PROBLEM LOG -- writes every solved problem to Supabase's problems_log, then tags it.

Flow for one /solve (classification plan, doc 09 section 2):
  1. clean the text (redact.py) -- only the stored copy; the solver had the original
  2. insert the row UNTAGGED, so the problem is counted even if tagging fails later
  3. classify the cleaned text (card-first, see classifier.py)
  4. update the row with the tags
If the model is down, the row simply stays untagged; a later run can tag it.

WHY A BACKGROUND WORKER: tagging is a model call (seconds, sometimes a timeout), and the
student must never wait for it. ProblemLogger hands each solve to ONE worker thread
through a BOUNDED queue:
  - one worker  -> model calls go one at a time, which also spares the shared quota
  - bounded     -> under a burst the queue cannot grow without limit; when it is full,
                   new entries are dropped and counted (`dropped`), never blocking /solve
  - one shared GeminiClassifierLLM -> its circuit breaker remembers a failing model
                   across requests (a fresh client per call would forget every time)

WHY THE SECRET KEY: problems_log has no insert or update policy, so browsers (publishable
key) cannot write to it at all. Only the server, holding SUPABASE_SECRET_KEY, can. That
key bypasses RLS, so it must live only in server environment variables -- never in the
browser, never in the repo. Without it, logging is simply off.
"""
import json
import os
import queue
import sys
import threading
import traceback
import urllib.error
import urllib.request

from classifier import ClassifyError, GeminiClassifierLLM, classify
from embeddings import EmbedError, to_pgvector
from redact import redact


class LogError(Exception):
    """Supabase refused or could not be reached."""


def configured():
    """Logging is on only when the server has both the project URL and the secret key."""
    return bool(os.environ.get("SUPABASE_URL") and os.environ.get("SUPABASE_SECRET_KEY"))


def _urllib_fetch(method, url, headers, body, timeout):
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


class SupabaseLogStore:
    """insert/update rows in problems_log through the REST API. `fetch` is injectable so
    tests run with no network; defaults to urllib."""

    def __init__(self, url=None, key=None, fetch=None, timeout=10):
        self.url = (url or os.environ.get("SUPABASE_URL", "")).rstrip("/")
        self.key = key or os.environ.get("SUPABASE_SECRET_KEY", "")
        self._fetch, self.timeout = fetch or _urllib_fetch, timeout

    def _call(self, method, path, row, prefer):
        headers = {"apikey": self.key, "Content-Type": "application/json", "Prefer": prefer}
        try:
            status, raw = self._fetch(method, f"{self.url}/rest/v1/{path}", headers,
                                      None if row is None else json.dumps(row).encode(), self.timeout)
        except (TimeoutError, urllib.error.URLError, ConnectionError, OSError) as e:
            raise LogError(f"{method} problems_log: {type(e).__name__}")
        if not 200 <= status < 300:
            # Keep only the error code and short message. The body's "details" can quote
            # the whole failing row -- problem text included -- and this ends up in logs.
            try:
                err = json.loads(raw)
                why = f"{err.get('code')} {err.get('message', '')}"[:200]
            except (ValueError, AttributeError):
                why = "unreadable error body"
            raise LogError(f"{method} problems_log: HTTP {status} {why}")
        return raw

    def insert(self, row):
        """Insert one row; returns its id."""
        raw = self._call("POST", "problems_log?select=id", row, "return=representation")
        return json.loads(raw)[0]["id"]

    def update(self, row_id, fields, only_if=""):
        """Update one row. `only_if` adds REST filters (e.g. "topic=is.null") so the update
        applies only while they still hold; returns how many rows changed (0 or 1)."""
        path = f"problems_log?id=eq.{row_id}" + (f"&{only_if}" if only_if else "") + "&select=id"
        return len(json.loads(self._call("PATCH", path, fields, "return=representation") or b"[]"))

    def select(self, query):
        """Read rows with a REST query string (e.g. "select=id,problem_text&topic=is.null")."""
        return json.loads(self._call("GET", f"problems_log?{query}", None, "") or b"[]")


def build_row(query, result):
    """The untagged row for one solve, and the cleaned text the tagger will see."""
    clean, count = redact(query)
    row = {"problem_text": clean, "redactions": count, "verification": result["verification"]}
    solution = result.get("trace") or {}
    if solution.get("route") == "deterministic_script":
        row["matched_card"] = (solution.get("retrieve") or {}).get("matched")
    return row, clean


def tag_fields(c):
    """Classification -> the columns the tagger fills in."""
    return {"topic": c.topic, "subtopic": c.subtopic, "grade_level": c.grade_level,
            "difficulty": c.difficulty, "tag_model": c.model, "tag_source": c.source,
            "needs_review": c.needs_review, "review_reason": c.review_reason}


def embed_row(row_id, clean, store, embedder):
    """Store the row's embedding. Returns "embedded" or "not_embedded"; never raises for an
    embedding failure (the batch run fills it in later)."""
    try:
        values = embedder(clean)
    except EmbedError as e:
        print(f"[problem_log] row {row_id} left without embedding: {e}", file=sys.stderr)  # no text
        return "not_embedded"
    store.update(row_id, {"embedding": to_pgvector(values), "embedding_model": embedder.model})
    return "embedded"


def save_row(query, result, store):
    """Step 1-2: clean and insert the untagged row. Returns (row_id, clean_text, solution), or None
    for an empty query. A store failure raises LogError."""
    if not (query or "").strip():
        return None
    row, clean = build_row(query, result)
    return store.insert(row), clean, result.get("trace")


def enrich_row(row_id, clean, solution, store, llm=None, embedder=None, outcomes=None, lock=None):
    """Steps 3-4 plus the embedding. Returns "tagged" or "untagged"; the embedding result is counted
    in `outcomes` when given. Tagging and embedding are independent: either can fail alone."""
    try:
        c = classify(clean, solution=solution, llm=llm)
        store.update(row_id, tag_fields(c))
        tag_outcome = "tagged"
    except ClassifyError as e:   # counted, just not tagged; a later run can fill it in
        print(f"[problem_log] row {row_id} left untagged: {e}", file=sys.stderr)  # no text
        tag_outcome = "untagged"
    if embedder is not None:
        e = embed_row(row_id, clean, store, embedder)
        if outcomes is not None:
            if lock:
                with lock:
                    outcomes[e] = outcomes.get(e, 0) + 1
            else:
                outcomes[e] = outcomes.get(e, 0) + 1
    return tag_outcome


def log_and_tag(query, result, store, llm=None, embedder=None, outcomes=None):
    """Save, then tag and embed, in one go (used by tests and one-off callers; the live worker runs
    the two halves on separate queues). Returns "skipped", "untagged" or "tagged"."""
    saved = save_row(query, result, store)
    if saved is None:
        return "skipped"
    row_id, clean, solution = saved
    return enrich_row(row_id, clean, solution, store, llm, embedder, outcomes)


class ProblemLogger:
    """Two background workers behind bounded queues. submit() never blocks or raises.

    Found by the load test (Dec 2026): with ONE queue for saving and tagging together, a burst of
    150 solves lost 50 records -- the queue filled with problems waiting for the slow AI calls, so new
    problems were turned away before they were even saved. Now:
      save queue (default 1,000)  -> insert the row, cleaned and untagged (~10 ms each). This is what
                                     must never be lost.
      enrich queue (default 100)  -> tag and embed it (~0.5 s of AI calls). If this queue is full, the
                                     row simply stays untagged and backfill.py fills it in later
                                     (counted as "deferred").
    Only if the SAVE queue is full is a problem dropped (counted in `dropped`)."""

    def __init__(self, store, llm=None, maxsize=1000, embedder=None, enrich_maxsize=100):
        self.store, self.llm = store, llm or GeminiClassifierLLM()
        self.embedder = embedder     # None = don't embed
        self._q = queue.Queue(maxsize=maxsize)                  # save queue
        self._enrich = queue.Queue(maxsize=enrich_maxsize)      # tag + embed queue
        self.dropped = 0
        self.outcomes = {}       # "tagged"/"untagged"/"skipped"/"failed"/"deferred"/... -> count
        self._lock = threading.Lock()
        threading.Thread(target=self._run, name="problem-log", daemon=True).start()
        threading.Thread(target=self._run_enrich, name="problem-log-enrich", daemon=True).start()

    def _count(self, outcome):
        with self._lock:
            self.outcomes[outcome] = self.outcomes.get(outcome, 0) + 1

    def submit(self, query, result):
        try:
            self._q.put_nowait((query, result))
        except queue.Full:
            self.dropped += 1

    def _run(self):
        while True:
            query, result = self._q.get()
            try:
                saved = save_row(query, result, self.store)
                if saved is None:
                    self._count("skipped")
                else:
                    try:
                        self._enrich.put_nowait(saved)
                    except queue.Full:
                        self._count("deferred")     # saved, untagged; backfill.py tags it later
            except Exception:    # one bad entry must never stop the worker
                traceback.print_exc()
                self._count("failed")
            self._q.task_done()

    def _run_enrich(self):
        while True:
            row_id, clean, solution = self._enrich.get()
            try:
                self._count(enrich_row(row_id, clean, solution, self.store, self.llm,
                                       self.embedder, self.outcomes, self._lock))
            except Exception:
                traceback.print_exc()
                self._count("failed")
            self._enrich.task_done()

    def wait(self):
        """Block until every submitted entry is saved and enriched (tests and shutdown only)."""
        self._q.join()
        self._enrich.join()

    def pending(self):
        """Entries queued or in progress -- lets an operator see the worker has caught up."""
        return self._q.unfinished_tasks + self._enrich.unfinished_tasks
