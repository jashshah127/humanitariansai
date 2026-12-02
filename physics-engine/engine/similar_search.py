"""
SIMILAR SEARCH -- "find logged problems like this text", for admins (POST /similar).

Steps for one search:
  1. clean the typed text (redact.py), so emails, phones, links and IDs are never sent to the AI
  2. embed it (embeddings.py; the embedding model's own quota)
  3. ask the database for the nearest logged problems: public.match_problems, called WITH THE
     ADMIN'S OWN SIGN-IN (publishable key + their token), never the server's secret key. So the
     database's admin-only rule decides who may search, not this server: a non-admin's token gets
     refused by the database (42501) even if this code had a bug.

"Problems like this logged one" needs no server at all: the page calls public.similar_problems
directly with the admin's token (stored embeddings, no AI call).
"""
import json
import os
import urllib.error
import urllib.request

from embeddings import EmbedError, GeminiEmbedder, to_pgvector
from redact import redact


class SearchError(Exception):
    """A search that couldn't be answered. `status` is the HTTP status for the caller."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def _urllib_post(url, body, headers, timeout):
    req = urllib.request.Request(url, data=body, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def search(token, text, limit=5, min_similarity=0.75, embedder=None, post=None, timeout=10):
    """Returns a list of {id, problem_text, topic, subtopic, verification, created_at,
    similarity}, nearest first. Raises SearchError with the status to send back."""
    if not isinstance(text, str) or not text.strip():
        raise SearchError(400, "query must be non-empty text")
    if len(text) > 1500:
        raise SearchError(400, "query is too long (1,500 characters at most)")
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 50:
        raise SearchError(400, "limit must be a whole number from 1 to 50")
    if not isinstance(min_similarity, (int, float)) or isinstance(min_similarity, bool) \
            or not 0 <= min_similarity <= 1:
        raise SearchError(400, "min_similarity must be a number from 0 to 1")
    url, key = os.environ.get("SUPABASE_URL", "").rstrip("/"), os.environ.get("SUPABASE_PUBLISHABLE_KEY", "")
    if not (url and key):
        raise SearchError(503, "Search isn't set up on this server.")

    clean, _ = redact(text)
    try:
        vector = (embedder or GeminiEmbedder())(clean)
    except EmbedError as e:
        print(f"[similar] embedding failed: {e}", flush=True)
        raise SearchError(503, "Search is unavailable right now. Try again in a minute.")

    body = json.dumps({"p_embedding": to_pgvector(vector), "p_limit": limit,
                       "p_min_similarity": float(min_similarity)}).encode()
    headers = {"apikey": key, "Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    try:
        status, raw = (post or _urllib_post)(f"{url}/rest/v1/rpc/match_problems", body, headers, timeout)
    except (TimeoutError, urllib.error.URLError, ConnectionError, OSError):
        raise SearchError(503, "Search is unavailable right now. Try again in a minute.")
    if status == 200:
        return json.loads(raw)
    try:
        code = json.loads(raw).get("code")
    except (ValueError, AttributeError):
        code = None
    if code == "42501" or status in (401, 403):
        raise SearchError(403, "Only admins can search the problem log.")
    if code == "22023" or status == 400:
        raise SearchError(400, "The search request wasn't valid.")
    raise SearchError(503, "Search is unavailable right now. Try again in a minute.")
