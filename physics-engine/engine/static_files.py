"""
Serve the built React frontend (frontend/dist) from server.py. Stdlib only.

Content types are hardcoded, not taken from `mimetypes`: on Windows, mimetypes
reads the registry and can return text/plain for .js, and browsers refuse to
run a module script served as text/plain.
"""
import gzip
import os
import threading

DIST = os.path.realpath(os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend", "dist"))

_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
    ".txt": "text/plain; charset=utf-8",  # robots.txt
    ".xml": "application/xml",  # sitemap.xml
}


# Text files worth compressing. Images and fonts are already compressed.
_COMPRESSIBLE = {".html", ".js", ".css", ".svg", ".json", ".txt", ".xml"}
_MIN_GZIP_BYTES = 1024          # below this, gzip's own overhead isn't worth it
_gzip_cache = {}                # full path -> (mtime, gzipped bytes); built files rarely change
_gzip_lock = threading.Lock()   # server.py is threaded


def _accepts_gzip(accept_encoding):
    """True if the browser's Accept-Encoding allows gzip (and doesn't say gzip;q=0)."""
    for part in (accept_encoding or "").split(","):
        name, _, params = part.strip().partition(";")
        if name.strip().lower() == "gzip":
            return params.replace(" ", "").lower() not in ("q=0", "q=0.0", "q=0.00", "q=0.000")
    return False


def _gzipped(full, data):
    """gzip `data` once per file version and keep it, so each request doesn't recompress."""
    mtime = os.path.getmtime(full)
    with _gzip_lock:
        hit = _gzip_cache.get(full)
        if hit and hit[0] == mtime:
            return hit[1]
    body = gzip.compress(data, compresslevel=6, mtime=0)
    with _gzip_lock:
        _gzip_cache[full] = (mtime, body)
    return body


def cache_control(rel, ext):
    """Vite gives every file in assets/ a content hash in its name, so it never changes:
    cache it for a year. index.html must always be rechecked, or a deploy wouldn't show.
    Other root files (favicon, og-image, robots.txt) keep their name across deploys: an hour."""
    if rel.startswith("assets/"):
        return "public, max-age=31536000, immutable"
    if ext == ".html":
        return "no-cache"
    return "public, max-age=3600"


def serve(url_path, accept_encoding=""):
    """Return (bytes, content_type, headers) for a file inside DIST, else None.
    Text is gzipped when the browser accepts it; every file gets a cache policy.
    Rejects anything that resolves outside DIST (path traversal)."""
    rel = url_path.split("?")[0].lstrip("/") or "index.html"
    full = os.path.realpath(os.path.join(DIST, rel))
    if not full.startswith(DIST + os.sep) or not os.path.isfile(full):
        return None
    ext = os.path.splitext(full)[1].lower()
    ctype = _TYPES.get(ext, "application/octet-stream")
    with open(full, "rb") as f:
        data = f.read()
    headers = {"Cache-Control": cache_control(os.path.relpath(full, DIST).replace(os.sep, "/"), ext)}
    if ext in _COMPRESSIBLE:
        headers["Vary"] = "Accept-Encoding"   # caches must keep gzip and plain copies apart
        if len(data) >= _MIN_GZIP_BYTES and _accepts_gzip(accept_encoding):
            data = _gzipped(full, data)
            headers["Content-Encoding"] = "gzip"
    return data, ctype, headers


def built():
    return os.path.isfile(os.path.join(DIST, "index.html"))


def resolve(url_path):
    """Return (bytes, content_type) for a file inside DIST, else None.
    Rejects anything that resolves outside DIST (path traversal)."""
    rel = url_path.split("?")[0].lstrip("/") or "index.html"
    full = os.path.realpath(os.path.join(DIST, rel))
    if not full.startswith(DIST + os.sep) or not os.path.isfile(full):
        return None
    ctype = _TYPES.get(os.path.splitext(full)[1].lower(), "application/octet-stream")
    with open(full, "rb") as f:
        return f.read(), ctype