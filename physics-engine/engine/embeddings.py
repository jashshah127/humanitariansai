"""
EMBEDDINGS -- turns a problem's (already cleaned) text into a list of 768 numbers that captures
its meaning, for "find similar problems" and for grouping most-asked problems by meaning.

Choices from the 13-14 Oct prototype (office doc 04): gemini-embedding-001, 768 numbers (the full
3,072 don't fit pgvector's indexes), cosine distance. Numbers from different models can't be
compared, so every stored embedding records its model (problems_log.embedding_model).

Failure rules are the classifier's (classifier.py), for the same reasons:
  503 / timeout / connection error -> retry with short waits
  429 (quota used) / 404 (model gone) -> give up at once; retrying burns quota or can't work
  any other error -> give up: the request itself is wrong
Embedding happens in the background after the answer is sent, and a failure only leaves the
row without an embedding; the batch run (backfill.py) fills it in later.
"""
import json
import os
import time
import urllib.error
import urllib.request

MODEL = "gemini-embedding-001"
DIMENSIONS = 768


class EmbedError(Exception):
    """No embedding could be made. The caller leaves the row without one."""


class GeminiEmbedder:
    """Callable as embedder(text) -> list of DIMENSIONS floats. `post` and `sleep` are
    injectable so tests run with no network."""

    def __init__(self, model=MODEL, dimensions=DIMENSIONS, waits=(2, 5), timeout=30,
                 post=None, sleep=time.sleep):
        self.model, self.dimensions, self.waits, self.timeout = model, dimensions, waits, timeout
        self._post, self._sleep = post or self._urllib_post, sleep

    @staticmethod
    def _urllib_post(url, body, headers, timeout):
        req = urllib.request.Request(url, data=body, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def __call__(self, text):
        key = os.environ.get("GEMINI_API_KEY")
        if not key:
            raise EmbedError("GEMINI_API_KEY not set")
        if not (text or "").strip():
            raise EmbedError("empty text")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:embedContent"
        body = json.dumps({"content": {"parts": [{"text": text}]},
                           "outputDimensionality": self.dimensions}).encode()
        headers = {"Content-Type": "application/json", "X-goog-api-key": key}
        for attempt in range(len(self.waits) + 1):
            try:
                status, raw = self._post(url, body, headers, self.timeout)
            except (TimeoutError, urllib.error.URLError, ConnectionError, OSError):
                status = None
            if status == 200:
                try:
                    values = json.loads(raw)["embedding"]["values"]
                except (ValueError, KeyError, TypeError):
                    raise EmbedError(f"{self.model}: unreadable reply")
                if len(values) != self.dimensions:
                    raise EmbedError(f"{self.model}: got {len(values)} numbers, expected {self.dimensions}")
                return [float(v) for v in values]
            if status in (404, 429):
                raise EmbedError(f"{self.model}: HTTP {status}")
            if status is not None and status != 503:
                raise EmbedError(f"{self.model}: HTTP {status} (not retryable)")
            if attempt < len(self.waits):
                self._sleep(self.waits[attempt])
        raise EmbedError(f"{self.model}: unavailable after retries")


def to_pgvector(values):
    """The text form pgvector accepts over the REST API: '[0.1,0.2,...]'."""
    return "[" + ",".join(repr(float(v)) for v in values) + "]"
