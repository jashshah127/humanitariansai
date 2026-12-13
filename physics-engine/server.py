"""
HTTP service. This is the deployable artifact.

ZERO DEPENDENCIES -- standard library only. No FastAPI, no uvicorn, nothing to install.
That is deliberate: a demo that needs a working pip install before anyone can see it is
a demo that does not get seen.

Run:
    export GEMINI_API_KEY=...          # free key from aistudio.google.com/apikey
    export SUPABASE_URL=...            # Supabase sign-in (see AUTH below), and/or
    export SUPABASE_PUBLISHABLE_KEY=...
    export JWT_SECRET=...              # operator-minted tokens (mint_token.py)
    python3 server.py

Then open http://localhost:8000

Deploy free (Render / Railway / Fly):
    build:  pip install -r requirements.txt
    start:  python3 server.py
    env:    GEMINI_API_KEY, SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, JWT_SECRET, PORT
            optional SUPABASE_SECRET_KEY -- turns on problem logging (below)
            optional GEMINI_PARSE_MODEL, GEMINI_TAG_MODELS -- override the pinned models
            optional GUEST_PROBLEM_LIMIT (default 3), GUEST_DAILY_CAP (default 10) -- guests

FRONTEND: if frontend/dist/ exists (built with `npm run build` in frontend/), it is
served at / and its asset paths. If it does not exist, the inline INDEX page below is
served instead. Node is a build-time tool only; the running server stays stdlib-only.

AUTH: /solve, /parse and /grade require `Authorization: Bearer <token>`, where the token is
either a Supabase session token (users sign up and sign in with Supabase Auth directly from
the browser; this server only checks the token -- see supabase_auth.py) or an operator-
minted token from mint_token.py (see jwt_auth.py). There is still no token-issuing endpoint
here, deliberately. GET /me (also token-gated) reports who the caller is and, for Supabase
users, their role. /health, /cards, /stats stay open: they leak nothing sensitive and gating
them would break the ability to sanity-check a deploy without already holding a token.

PROBLEM LOG: when SUPABASE_SECRET_KEY is set, every /solve is also written to Supabase's
problems_log -- text cleaned of emails/phones/links/IDs first, no user or session id, time
rounded to the hour -- and tagged in a background worker (see problem_log.py). The student's
answer never waits for it. Without the secret key, nothing is stored.

WHAT IS AND IS NOT SAFE HERE: A minted token proves someone
was handed one, not who they are, and a leaked one stays valid until it expires -- there is
no revocation. A Supabase token does identify a user, and signing out revokes it at once,
because every request asks Supabase whether the session still exists. No student-identified data should be sent to this service until Q6
(data processing agreement / IRB) is answered, regardless of auth being in place --
auth changes who can call the endpoint, not what governance applies to what flows through it.
"""
import json
import math
import os
import sys
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "engine"))

# engine/ imports -- must come AFTER the sys.path insert above.
from parse import GeminiLLM, ClaudeLLM, OllamaLLM, FallbackLLM, StubLLM, parse_problem
from physics_mode import (PhysicsEngineMode, grounding_blockers, card_unused_knowns,
                          card_unused_text, chain_reason)
from pipeline import solve_physics_problem
from grade_mode import grade, GradeResult, Assessment
from grounding import (check_grounding, engine_provenance, reason_text, unused_quantities,
                       unused_reason, question_mismatch, question_reason, unused_ratios,
                       ratio_reason)
from variable_glossary import GLOSSARY
from event_log import EventLog
from formula_kb import ALL_CARDS
from jwt_auth import verify_token, bearer_token_from_header, TokenError
import supabase_auth
import problem_log
import similar_search
import guest_limits
from classifier import GeminiClassifierLLM
from embeddings import GeminiEmbedder
from rate_limit import RateLimiter
import static_files
import sanity

# Global, not per-caller -- see rate_limit.py's docstring for why. 8/min stays under
# GeminiLLM's own documented ~9-10 RPM free-tier floor with margin, since this limiter
# is now the ONLY thing actually enforcing pacing: _llm() constructs a fresh GeminiLLM
# per request (see api_solve/api_grade below), so that class's own self._last pacing
# never persists across requests and has never been active here. Burst=8 as well --
# no extra slack banked up, since the quota this protects is shared across everyone
# hitting the deploy, not personal to one caller.
_gemini_limiter = RateLimiter(rate_per_minute=8, burst=8)

_log = EventLog()

def _tag_llm():
    """The tagger's model chain: GEMINI_TAG_MODELS (comma-separated) if set, else the
    classifier's default. Pinned names only -- '-latest' aliases change without notice."""
    models = [m.strip() for m in os.environ.get("GEMINI_TAG_MODELS", "").split(",") if m.strip()]
    return GeminiClassifierLLM(models=models) if models else GeminiClassifierLLM()


# Off unless the server holds the Supabase secret key (problem_log.py explains why).
# Each saved problem also gets an embedding (for "find similar problems"), from the embedding
# model's own quota, separate from the parse and tag models.
_problem_log = (problem_log.ProblemLogger(problem_log.SupabaseLogStore(), llm=_tag_llm(),
                                          embedder=GeminiEmbedder())
                if problem_log.configured() else None)

API_GET = ("/health", "/cards", "/stats")


# E2E TEST MODE -- never on in production.
# E2E_FAKE_PARSE=<path to a canned-parses JSON file> swaps the LLM parse for parse.StubLLM,
# so Playwright can drive the real server with no API key and no quota. Only parsing is
# faked: solving, verification, guest limits and the problem log all run for real.
# Render sets RENDER=true on every deploy, so the server refuses to start there.
_FAKE_PARSE_PATH = os.environ.get("E2E_FAKE_PARSE")
if _FAKE_PARSE_PATH and os.environ.get("RENDER"):
    raise SystemExit("E2E_FAKE_PARSE is set on Render. Refusing to start: it fakes every parse.")
_fake_parses = None
if _FAKE_PARSE_PATH:
    with open(_FAKE_PARSE_PATH, encoding="utf-8") as _f:
        _fake_parses = json.load(_f)


def _llm():
    """Use every provider that has a key, in order: Gemini, then Claude.
    Falls back to the next one if a call fails. Ollama only if no keys are set.
    GEMINI_PARSE_MODEL overrides the Gemini model (e.g. when the default's quota is used up)."""
    if _fake_parses is not None:      # E2E test mode (see _FAKE_PARSE_PATH above)
        return StubLLM(_fake_parses)
    chain = []
    if os.environ.get("GEMINI_API_KEY"):
        model = os.environ.get("GEMINI_PARSE_MODEL")
        chain.append(GeminiLLM(model=model) if model else GeminiLLM())
    if os.environ.get("ANTHROPIC_API_KEY"):
        chain.append(ClaudeLLM())
    if not chain:
        return OllamaLLM()
    return chain[0] if len(chain) == 1 else FallbackLLM(*chain)


def api_health():
    # commit: the deployed git SHA. Render sets RENDER_GIT_COMMIT on every deploy, so test
    # runs can record exactly which build they tested. None when running locally.
    return {"status": "ok", "cards": len(ALL_CARDS), "provider": type(_llm()).__name__,
            "frontend": "react" if static_files.built() else "inline",
            "commit": os.environ.get("RENDER_GIT_COMMIT") or None}


def api_cards():
    """What the engine can actually solve -- useful for setting expectations before
    someone types a problem it will decline."""
    return {"count": len(ALL_CARDS), "cards": [
        {"id": c.id, "name": c.name, "topic": c.topic, "subtopic": c.subtopic,
         "solves_for": c.solves_for, "applies_when": c.applicability}
        for c in ALL_CARDS]}


def api_stats():
    stats = {"routes": _log.route_split(), "latency": _log.latency_summary(),
             "coverage_gaps": len(_log.coverage_gaps())}
    if _problem_log:         # counts only -- no problem text
        stats["problem_log"] = {"pending": _problem_log.pending(), "dropped": _problem_log.dropped,
                                "outcomes": dict(_problem_log.outcomes)}
    return stats


def api_solve(body):
    mode = PhysicsEngineMode(_llm(), event_log=_log)
    result = mode.solve(body.get("query", ""),
                        session_id=body.get("session_id", "web"),
                        render=body.get("render", "solve"))
    d = result.to_dict()
    if _problem_log:         # queued, not awaited: the answer goes back right away
        _problem_log.submit(body.get("query", ""), dict(d))
    d.pop("trace", None)     # too large for a UI response; still in the event log
    return d


# Sent on every response (security review, Dec 2026):
#   nosniff         the browser must not guess a file's type (a text reply can't run as script)
#   frame-ancestors / X-Frame-Options   no other site may show the app inside a frame
#                   (stops "clickjacking": tricking a user into clicking through an invisible page)
#   Referrer-Policy other sites see only our domain, never a full page address
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": "frame-ancestors 'none'",
    "Referrer-Policy": "strict-origin-when-cross-origin",
}

# Largest request body accepted. The biggest real body is a /grade with a parsed problem
# (a few KB); without a cap, one request could make the server read gigabytes into memory.
MAX_BODY_BYTES = 64 * 1024


def _rate_limited(handler):
    """Checks the global Gemini quota limiter. Returns True on success; sends a
    429 with Retry-After and returns False on failure. Runs AFTER auth (see do_POST),
    so a request with a bad or missing token never spends limiter budget."""
    if _fake_parses is not None:      # E2E test mode: no model quota to protect
        return True
    ok, wait = _gemini_limiter.allow()
    if not ok:
        handler.send_response(429)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Retry-After", str(int(wait) + 1))
        handler.send_header("Access-Control-Allow-Origin", "*")
        for name, value in SECURITY_HEADERS.items():
            handler.send_header(name, value)
        body = json.dumps({
            "error": "rate limit exceeded -- protecting shared Gemini free-tier quota",
            "retry_after_seconds": round(wait, 1),
        }).encode()
        handler.send_header("Content-Length", str(len(body)))
        handler.end_headers()
        handler.wfile.write(body)
        return False
    return True


def _authenticate(handler):
    """Checks the Authorization header on `handler`. Returns True on success; sends an
    error and returns False on failure, so callers can `if not _authenticate(self): return`.

    Two kinds of token are accepted while sign-in moves to Supabase:
      1. an operator-minted HS256 token (mint_token.py) -- kept so CI, demos and existing
         developer setups keep working; checked first because it needs no network call;
      2. a Supabase session token (a signed-in user) -- checked by supabase_auth, only
         when SUPABASE_URL / SUPABASE_PUBLISHABLE_KEY are set.
    A refused token is a 401. Supabase being unreachable is a 503 -- the caller's session
    may be fine, so telling them it isn't would be wrong.

    On success, who called is left on `handler.caller` for endpoints that need it:
    {"kind": "minted", "sub": ...} or {"kind": "supabase", "id": ..., "email": ...}, plus
    the raw token (used only to look up the role -- never logged or returned)."""
    try:
        token = bearer_token_from_header(handler.headers.get("Authorization", ""))
    except TokenError as e:
        handler._send(401, {"error": f"unauthorized: {e}"})
        return False
    try:
        claims = verify_token(token)
        handler.caller = {"kind": "minted", "sub": claims.get("sub"), "token": token}
        return True
    except TokenError as e:
        if not supabase_auth.configured():
            handler._send(401, {"error": f"unauthorized: {e}"})
            return False
    try:
        user = supabase_auth.verify_supabase_token(token)
        handler.caller = {"kind": "supabase", **user, "token": token}
        return True
    except TokenError as e:
        handler._send(401, {"error": f"unauthorized: {e}"})
        return False
    except supabase_auth.AuthUnavailable as e:
        print(f"[auth] Supabase check failed: {e}", file=sys.stderr)
        handler._send(503, {"error": "Sign-in can't be checked right now. Try again in a minute."})
        return False

def _env_int(name, default):
    try:
        value = int(os.environ.get(name, ""))
    except ValueError:
        return default
    return value if value >= 0 else default


_GUEST_REFUSALS = {
    "guest_limit": "You’ve used all your guest problems. Sign up to keep solving.",
    "daily_limit": "Guest problems are used up for today. Sign up to keep solving, or try again tomorrow.",
}
_GUEST_UNAVAILABLE = "Guest access can’t be checked right now. Try again in a minute, or sign up."


def _guest_gate(handler):
    """Counts one problem for a guest before a model call is spent.

    Returns (True, remaining) for a guest who may go on, (True, None) for everyone else
    (real users and minted tokens are never counted), or (False, None) after sending the
    refusal. Fails CLOSED: if the count can't be checked, guests are refused with a 503."""
    caller = getattr(handler, "caller", None) or {}
    if caller.get("kind") != "supabase" or not caller.get("is_anonymous"):
        return True, None
    try:
        reply = guest_limits.use_guest_problem(caller["id"], _env_int("GUEST_PROBLEM_LIMIT", 3),
                                               _env_int("GUEST_DAILY_CAP", 10))
    except guest_limits.GuestCheckUnavailable as e:
        print(f"[guest] limit check failed: {e}", file=sys.stderr)
        handler._send(503, {"error": _GUEST_UNAVAILABLE})
        return False, None
    status = reply.get("status")
    if status == "ok":
        return True, reply.get("remaining")
    if status in _GUEST_REFUSALS:
        handler._send(403, {"error": _GUEST_REFUSALS[status], "guest_limit": status})
        return False, None
    print(f"[guest] unexpected limit reply: {status!r}", file=sys.stderr)
    handler._send(503, {"error": _GUEST_UNAVAILABLE})
    return False, None


def _with_guest(payload, remaining):
    """Tell a guest how many problems they have left, so the UI can show it."""
    if remaining is not None:
        payload["guest_remaining"] = remaining
    return payload


def api_me(caller):
    """GET /me: who the caller is, their role, and whether they're a guest. Minted tokens
    and guests have no role (guests skip the lookup). Raises supabase_auth.AuthUnavailable
    if a real user's role can't be looked up."""
    if caller["kind"] == "minted":
        return {"kind": "minted", "sub": caller["sub"], "role": None, "guest": False}
    if caller.get("is_anonymous"):
        return {"kind": "supabase", "id": caller["id"], "email": None, "role": None, "guest": True}
    return {"kind": "supabase", "id": caller["id"], "email": caller["email"],
            "role": supabase_auth.fetch_role(caller["token"]), "guest": False}


class BadRequest(Exception):
    """The request body is wrong. Sent back as a 400 with this message."""


# Student-facing names for the few glossary entries whose description covers two
# different quantities. Keyed by the matched card's unit, which says which one it is.
_AMBIGUOUS_LABELS = {
    "T": {"N": "tension in the string", "s": "period"},
    "I": {"kg*m^2": "moment of inertia", "A": "current in the wire"},
}

_NOT_GRADABLE = {
    "no_card": "This problem isn't covered by the verified formula library yet, so it "
               "can't be graded automatically.",
    "ambiguous": "More than one physics principle fits this problem, so there is no single "
                 "verified answer to grade against.",
    "unverified": "The engine solved this problem but couldn't verify its own answer, so "
                  "it won't grade against it.",
    "symbolic": "This problem is written with symbols, not numbers, so its answer is a "
                "formula. Only numeric answers can be graded for now.",
    "no_unknowns": "The engine couldn't tell what this problem asks you to find.",
    # Filled in with grounding.reason_text(), which names the quantity.
    "ungrounded": "The engine won't grade this problem because {reason}.",
    # Filled in with grounding.unused_reason(), which names the value left out.
    "unused": "The engine won't grade this problem because {reason}.",
    # Filled in with physics_mode.chain_reason(), which names both cards and the value
    # one handed to the other: a two-step answer is never Verified, so never graded.
    "chain": "The engine won't grade this problem because {reason}.",
    # The three below are filled in with physics_mode.card_unused_text(),
    # grounding.question_reason() and grounding.ratio_reason().
    "card_unused": "The engine won't grade this problem because {reason}.",
    "question": "The engine won't grade this problem because {reason}.",
    "ratio": "The engine won't grade this problem because {reason}.",
}


def _ungrounded_reason(names, grounding=None):
    return _NOT_GRADABLE["ungrounded"].format(reason=reason_text(names, grounding))


def _unused_reason(texts):
    return _NOT_GRADABLE["unused"].format(reason=unused_reason(texts))


def _setup_reasons(solution, knowns, unknowns, grounding, query):
    """The three setup checks /solve's Needs review also runs, worked out from the text,
    the knowns and the card, in the order /solve lists them: a known the card left out,
    a question word no asked unknown fits, a stated ratio no known uses. Returns
    [(key, student-facing sentence)], empty when all three pass."""
    out = []
    left = card_unused_knowns(solution, knowns, grounding)
    if left:
        out.append(("card_unused", _NOT_GRADABLE["card_unused"].format(
            reason=card_unused_text(solution, knowns, left))))
    mismatch = question_mismatch(query, unknowns)
    if mismatch:
        out.append(("question", _NOT_GRADABLE["question"].format(
            reason=question_reason(mismatch))))
    ratios = unused_ratios(query, knowns)
    if ratios:
        out.append(("ratio", _NOT_GRADABLE["ratio"].format(reason=ratio_reason(ratios))))
    return out


# Units for the constants the parser injects (they are not in GLOSSARY).
_CONSTANT_UNITS = {"g": "m/s^2", "G": "N m^2/kg^2", "k_e": "N m^2/C^2", "epsilon_0": "F/m",
                   "mu_0": "H/m", "e_charge": "C", "m_proton": "kg", "m_electron": "kg"}


def _unit_of(name):
    return (GLOSSARY.get(name) or {}).get("unit") or _CONSTANT_UNITS.get(name, "")


def _label(name, unit):
    by_unit = _AMBIGUOUS_LABELS.get(name)
    if by_unit and unit in by_unit:
        return by_unit[unit]
    entry = GLOSSARY.get(name)
    return entry["desc"] if entry else name


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def api_parse(body):
    """Grade mode, step 1: read the problem and say what the student must answer.

    Runs the same deterministic solve grading will run, so the UI can say "this can't
    be graded" BEFORE the student does the work. Returns names, labels and units for
    the asked-for quantities -- never the answer. `parsed` is handed back to /grade so
    the problem is parsed once: a second parse can name a quantity differently and make
    the student's answer miss (parses vary between runs; see the benchmark notes).
    """
    query = body.get("query", "")
    parsed = parse_problem(query, _llm())
    solution = solve_physics_problem("web", query, parsed["knowns"], parsed["unknowns"],
                                     topic_hint=parsed.get("topic_hint"))
    grounding = parsed.get("grounding") or {}

    def no(reason, text=None):
        return {"gradable": False, "reason": text or _NOT_GRADABLE[reason],
                "unknowns": [], "given": [], "parsed": None, "grounding": grounding}

    if solution["route"] == "ambiguous_multiple_deterministic_paths":
        return no("ambiguous")
    if solution["route"] != "deterministic_script":
        return no("no_card")
    if solution["status"] != "solved":
        return no("unverified")
    chained = chain_reason(solution)
    if chained:
        # Answered in two steps: shown under Needs review in /solve, so no reference to
        # grade against.
        return no("chain", _NOT_GRADABLE["chain"].format(reason=chained))
    if (parsed.get("normalization") or {}).get("unrecognized"):
        # The parse found quantities it could not place, so the engine's answer may be for
        # a different problem; grading a student against it could mark them wrong unfairly.
        return no("unverified")
    blockers = grounding_blockers(solution, grounding)
    if blockers:
        # A value the card uses isn't written in the problem (V-05): the reference may be
        # for different numbers, so grading against it could mark the student wrong.
        return no("ungrounded", _ungrounded_reason(blockers, grounding))
    if parsed.get("unused_given"):
        # The problem gives a value the parse left out (a second ball's speed): the
        # reference may answer a different problem, as in /solve's Needs review.
        return no("unused", _unused_reason(parsed["unused_given"]))
    # A known the card left out, a question word no asked unknown fits, or a stated ratio
    # no known uses: /solve shows these under Needs review, so the reference may answer a
    # different question. Same rules, from the same parse.
    setup = _setup_reasons(solution, parsed["knowns"], parsed["unknowns"], grounding, query)
    if setup:
        return no(setup[0][0], setup[0][1])
    if not all(_is_number(v) for v in parsed["knowns"].values()):
        return no("symbolic")

    card = next(c for c in ALL_CARDS if c.id == solution["retrieve"]["matched"])
    # Never grade against an answer to a problem that doesn't make physical sense, or
    # whose numbers came without units (engine/sanity.py; battery V003-V005, V012).
    problems = sanity.problems(card, parsed, solution.get("final_answer"))
    if problems:
        return {"gradable": False,
                "reason": "This problem can't be graded: " + "; ".join(problems) + ".",
                "unknowns": [], "given": [], "parsed": None}
    asked = [u for u in parsed["unknowns"] if u in solution["final_answer"]]
    if not asked:
        return no("no_unknowns")

    injected = parsed.get("injected") or {}
    return {
        "gradable": True,
        "reason": None,
        "unknowns": [{"name": u, "label": _label(u, card.output_units.get(u, "")),
                      "unit": card.output_units.get(u, "")} for u in asked],
        # Shown so the student can catch a misread problem before grading. Injected
        # constants the matched card doesn't use (G on a pulley problem) are left out:
        # they would only confuse. `parsed` below still carries every known.
        "given": [{"name": k, "value": v, "unit": _unit_of(k), "added": k in injected}
                  for k, v in parsed["knowns"].items()
                  if k not in injected or k in card.required_knowns],
        "parsed": {"knowns": parsed["knowns"], "unknowns": asked,
                   "topic_hint": parsed.get("topic_hint")},
        "grounding": grounding,
    }


def _read_grade_body(body):
    """Checks a /grade body. Returns (parsed_or_None, student_answer). Raises BadRequest."""
    answer = body.get("student_answer")
    if not isinstance(answer, dict) or not answer:
        raise BadRequest("student_answer must be a non-empty object of name -> number")
    for k, v in answer.items():
        if not _is_number(v):
            raise BadRequest(f"student_answer[{k!r}] must be a number")

    parsed = body.get("parsed")
    if parsed is None:
        return None, answer
    if not isinstance(parsed, dict):
        raise BadRequest("parsed must be the object /parse returned")
    knowns, unknowns = parsed.get("knowns"), parsed.get("unknowns")
    if not isinstance(knowns, dict) or not all(_is_number(v) for v in knowns.values()):
        raise BadRequest("parsed.knowns must be an object of name -> number")
    if not isinstance(unknowns, list) or not unknowns or \
            not all(isinstance(u, str) for u in unknowns):
        raise BadRequest("parsed.unknowns must be a non-empty list of names")
    topic = parsed.get("topic_hint")
    if topic is not None and not isinstance(topic, str):
        raise BadRequest("parsed.topic_hint must be a string or null")
    return {"knowns": knowns, "unknowns": unknowns, "topic_hint": topic}, answer


def api_grade(body):
    """With `parsed` (from /parse): no model call. Without it: parses the query itself,
    as before, so callers that only send query + student_answer keep working.

    Trust note: `parsed` comes from the browser, so a student could edit the knowns and
    be graded against a different problem. Harmless while nothing is stored; must be
    revisited (e.g. sign the parse) before grades are saved anywhere (Q6).

    Grounding (V-05) is checked either way, before grading. Without `parsed`, it is the
    same check /parse runs. With `parsed`, the source phrases are not there (and could not
    be trusted if they were), and _read_grade_body keeps only knowns, unknowns and
    topic_hint, so nothing the browser says about grounding or provenance is used:
    provenance is worked out again here from the text, and every model value is checked
    against the whole text. That never refuses what /parse accepted, but it can accept a
    value that matches a different number in the text (m1 and m2 swapped); only a signed
    parse would close that."""
    parsed, answer = _read_grade_body(body)
    query = body.get("query", "")
    if parsed is None:
        parsed = parse_problem(query, _llm())
        grounding = parsed.get("grounding") or {}
    else:
        grounding = check_grounding(query, parsed["knowns"], None,
                                    engine_provenance(query, parsed["knowns"]))
    # Which card(s) the reference would come from, to scope the check to the knowns they
    # use. grade() solves again itself; the card's symbolic solve is cached, so this is cheap.
    # If the solver can't handle this input, skip the check and let grade() meet the same
    # input: it then fails (or answers) exactly as /grade did before grounding existed.
    try:
        solution = solve_physics_problem("web", query, parsed["knowns"], parsed["unknowns"],
                                         topic_hint=parsed.get("topic_hint"))
    except Exception:  # noqa: BLE001 - grade() below re-raises it as before
        solution = None
    blockers = grounding_blockers(solution, grounding) if solution is not None else []
    # Same reverse check as /parse and /solve, worked out here from the text and the
    # knowns, so nothing the browser says about it is used. Only where a card would give
    # the reference: elsewhere grade() already declines, with its own message.
    single = solution is not None and solution["route"] == "deterministic_script"
    unused = unused_quantities(query, parsed["knowns"]) if single else []
    # The three setup checks, the same way: from the text, the knowns, the unknowns and
    # the grounding worked out here, never from anything else the browser sent.
    setup = (_setup_reasons(solution, parsed["knowns"], parsed["unknowns"], grounding, query)
             if single else [])
    # A two-step answer: the same refusal as /parse, worked out from this solve.
    chained = chain_reason(solution) if solution is not None else None
    if chained:
        r = GradeResult(assessment=Assessment.NOT_ASSESSABLE,
                        feedback=_NOT_GRADABLE["chain"].format(reason=chained),
                        confidence="none")
    elif blockers:
        r = GradeResult(assessment=Assessment.NOT_ASSESSABLE,
                        feedback=_ungrounded_reason(blockers, grounding), confidence="none")
    elif unused:
        r = GradeResult(assessment=Assessment.NOT_ASSESSABLE,
                        feedback=_unused_reason(unused), confidence="none")
    elif setup:
        r = GradeResult(assessment=Assessment.NOT_ASSESSABLE,
                        feedback=setup[0][1], confidence="none")
    else:
        r = grade("web", query, parsed["knowns"], parsed["unknowns"],
                  answer, None, parsed.get("topic_hint"))
    r.grounding = grounding
    return r.to_dict()


# What a student sees when something breaks. Details stay in the server log.
_ENGINE_ERROR = ("The engine couldn't finish this problem. This is usually temporary; "
                 "try again in a minute.")


# Fallback UI, served only when frontend/dist/ has not been built.
# Delete once the React build is confirmed live on Render -- while this exists,
# a missing build fails silently (users just see the old page).
INDEX = """<!doctype html>
<html><head><meta charset="utf-8"><title>Physics Engine</title>
<style>
 :root{--ink:#1a1a1a;--mute:#5a6b78;--line:#dde5ea;--deep:#065a82;--mid:#21295c}
 *{box-sizing:border-box}
 body{font:16px/1.55 -apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;
      max-width:760px;margin:0 auto;padding:48px 24px;color:var(--ink)}
 h1{font-size:28px;margin:0 0 6px;color:var(--mid)}
 .sub{color:var(--mute);margin:0 0 28px;font-size:15px}
 textarea{width:100%;height:100px;padding:14px;font:inherit;
          border:1px solid var(--line);border-radius:10px;resize:vertical}
 .row{display:flex;gap:10px;margin-top:12px;align-items:center}
 button{padding:11px 20px;font:inherit;font-weight:600;background:var(--deep);
        color:#fff;border:0;border-radius:10px;cursor:pointer}
 button:disabled{opacity:.5;cursor:default}
 select{padding:11px;font:inherit;border:1px solid var(--line);border-radius:10px}
 #out{margin-top:26px}
 .badge{display:inline-block;padding:6px 13px;border-radius:20px;font-size:13px;
        font-weight:700;color:#fff;margin-bottom:14px}
 .verified{background:#1e7a34}.needs_review{background:#b26a00}.unverified{background:#a32020}
 .ans{font-size:26px;font-weight:700;margin:10px 0;color:var(--mid)}
 .meta{color:var(--mute);font-size:14px;margin:5px 0}
 .card{border:1px solid var(--line);border-radius:12px;padding:18px;margin-top:14px}
 ol{padding-left:20px}li{margin:8px 0}
 .ex{color:var(--deep);cursor:pointer;text-decoration:underline;font-size:14px}
</style></head><body>
<h1>Physics Engine</h1>
<p class="sub">Every answer says whether it was symbolically verified &mdash; or admits it wasn't.</p>
<textarea id="q" placeholder="A car starts from rest and accelerates at 2.5 m/s^2 for 12 s. Find its final speed and distance."></textarea>
<div class="row">
  <input id="token" type="password" placeholder="Bearer token" style="flex:1;padding:11px;font:inherit;border:1px solid var(--line);border-radius:10px">
</div>
<div class="row">
  <button id="go" onclick="run()">Solve</button>
  <select id="mode"><option value="solve">Answer</option><option value="tutor">Hints</option></select>
  <span class="ex" onclick="ex('Two blocks of 4 kg and 6 kg hang from a frictionless pulley. Find the acceleration and tension.')">example</span>
  <span class="ex" onclick="ex('Two masses m1 and m2 hang from a frictionless pulley. Find the acceleration and tension.')">symbolic</span>
  <span class="ex" onclick="ex('A 0.5 kg mass on a spring with damping constant 1.2 kg/s. Find the damped frequency.')">out of scope</span>
</div>
<div id="out"></div>
<script>
function ex(t){document.getElementById('q').value=t}
const tokEl=document.getElementById('token');
tokEl.value=localStorage.getItem('physics_engine_token')||'';
tokEl.addEventListener('input',()=>localStorage.setItem('physics_engine_token',tokEl.value));
async function run(){
  const q=document.getElementById('q').value.trim(); if(!q)return;
  const tok=tokEl.value.trim();
  localStorage.setItem('physics_engine_token',tok);  // explicit save, don't rely solely on the input event
  const b=document.getElementById('go'), o=document.getElementById('out');
  if(!tok){o.innerHTML='<div class="meta">Enter a bearer token above -- ask whoever deployed this for one.</div>';return}
  b.disabled=true; b.textContent='Solving...'; o.innerHTML='';
  try{
    const r=await fetch('/solve',{method:'POST',headers:{'Content-Type':'application/json','Authorization':'Bearer '+tok},
      body:JSON.stringify({query:q,render:document.getElementById('mode').value})});
    if(r.status===401){o.innerHTML='<div class="meta">Unauthorized -- token missing, wrong, or expired.</div>';b.disabled=false;b.textContent='Solve';return}
    if(r.status===429){const rd=await r.json();o.innerHTML=`<div class="meta">Rate limited -- protecting the shared Gemini quota. Try again in ~${Math.ceil(rd.retry_after_seconds)}s.</div>`;b.disabled=false;b.textContent='Solve';return}
    const d=await r.json();
    let h=`<span class="badge ${d.verification}">${d.badge}</span>`;
    if(d.answer&&Object.keys(d.answer).length)
      h+=`<div class="ans">${Object.entries(d.answer).map(([k,v])=>
         `${k} = ${typeof v==='number'?(+v).toPrecision(5):v}`).join('&nbsp;&nbsp;&nbsp;')}</div>`;
    if(d.hints)h+=`<div class="card"><ol>${d.hints.map(x=>`<li>${x}</li>`).join('')}</ol></div>`;
    if(d.candidates)h+=`<div class="card">${d.candidates.map(c=>
      `<div class="meta"><b>${c.principle}</b><br>applies when: ${c.applies_when}<br>
       gives: ${JSON.stringify(c.answer)}</div>`).join('<hr>')}</div>`;
    h+=`<div class="meta">${d.explanation}</div>`;
    if(d.formula_used)h+=`<div class="meta">Formula: ${d.formula_used}</div>`;
    if(d.assumptions&&d.assumptions.length)h+=`<div class="meta">Assumes: ${d.assumptions.join('; ')}</div>`;
    if(d.sources&&Object.keys(d.sources).length)h+=`<div class="meta">Read from your text: `+
      Object.entries(d.sources).filter(([k,v])=>v).map(([k,v])=>`${k} &larr; "${v}"`).join(', ')+`</div>`;
    h+=`<div class="meta">${(+d.latency_ms).toFixed(0)} ms</div>`;
    o.innerHTML=h;
  }catch(e){o.innerHTML=`<div class="meta">Error: ${e}</div>`}
  b.disabled=false; b.textContent='Solve';
}
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, payload, content_type="application/json"):
        raw = (payload if isinstance(payload, str) else json.dumps(payload, default=str))
        self._send_bytes(code, raw.encode(), content_type)

    def _send_bytes(self, code, data, content_type, headers=None):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        for name, value in SECURITY_HEADERS.items():
            self.send_header(name, value)
        for name, value in (headers or {}).items():   # cache policy, gzip, Vary
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":   # HEAD: the same headers as GET, no body
            self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?")[0]
        try:
            if path == "/health":
                return self._send(200, api_health())
            if path == "/cards":
                return self._send(200, api_cards())
            if path == "/stats":
                return self._send(200, api_stats())
            if path == "/me":
                if not _authenticate(self):
                    return
                try:
                    return self._send(200, api_me(self.caller))
                except supabase_auth.AuthUnavailable as e:
                    print(f"[auth] role lookup failed: {e}", file=sys.stderr)
                    return self._send(503, {"error": "Your role can't be checked right now. Try again in a minute."})
            if path == "/" and not static_files.built():
                return self._send(200, INDEX, "text/html; charset=utf-8")
            enc = self.headers.get("Accept-Encoding", "")
            hit = static_files.serve(path, enc)     # "/" -> dist/index.html when built
            if hit:
                return self._send_bytes(200, *hit)
                # A page route (/login, /app/history/42): no file extension, so hand it to
                # React Router. A missing file like /assets/old.js still gets a real 404 --
                # sending HTML for a script would only cause a confusing browser error.
            if static_files.built() and "." not in path.rsplit("/", 1)[-1]:
                return self._send_bytes(200, *static_files.serve("/index.html", enc))
            return self._send(404, {"error": "not found"})
        except Exception:
            traceback.print_exc()   # details stay in the server log, never in the reply
            return self._send(500, {"error": "Something went wrong on the server."})

    def do_HEAD(self):
        """Same status and headers as GET, without the body (uptime monitors, some crawlers)."""
        return self.do_GET()

    def do_POST(self):
        path = self.path.split("?")[0]
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self._send(400, {"error": "invalid Content-Length"})
        if length < 0:
            return self._send(400, {"error": "invalid Content-Length"})
        if length > MAX_BODY_BYTES:      # refused before reading a single byte of it
            return self._send(413, {"error": "request too large"})
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:               # bad JSON, or bytes that aren't valid text
            return self._send(400, {"error": "invalid JSON body"})
        if not isinstance(body, dict):
            return self._send(400, {"error": "the JSON body must be an object"})
        try:
            if path == "/solve":
                if not _authenticate(self):
                    return
                if not _rate_limited(self):
                    return
                ok, remaining = _guest_gate(self)
                if not ok:
                    return
                return self._send(200, _with_guest(api_solve(body), remaining))
            if path == "/parse":
                if not _authenticate(self):
                    return
                if not _rate_limited(self):
                    return
                ok, remaining = _guest_gate(self)
                if not ok:
                    return
                return self._send(200, _with_guest(api_parse(body), remaining))
            if path == "/grade":
                # Only a /grade that has to parse spends model quota, so only that one goes
                # through the limiter and counts for a guest. Auth applies either way.
                if not _authenticate(self):
                    return
                remaining = None
                if body.get("parsed") is None:
                    if not _rate_limited(self):
                        return
                    ok, remaining = _guest_gate(self)
                    if not ok:
                        return
                return self._send(200, _with_guest(api_grade(body), remaining))
            if path == "/similar":
                # Admins only. Checked HERE first, before the shared model-call limiter and the
                # embedding call, so a non-admin can't spend limiter budget or AI quota. The
                # database checks again (match_problems refuses non-admins), so a bug here
                # still couldn't leak anything.
                if not _authenticate(self):
                    return
                if self.caller.get("kind") != "supabase":
                    return self._send(403, {"error": "Only admins can search the problem log."})
                try:
                    role = supabase_auth.fetch_role(self.caller["token"])
                except supabase_auth.AuthUnavailable as e:
                    print(f"[auth] role lookup failed: {e}", file=sys.stderr)
                    return self._send(503, {"error": "Your role can't be checked right now. Try again in a minute."})
                if role != "admin":
                    return self._send(403, {"error": "Only admins can search the problem log."})
                if not _rate_limited(self):
                    return
                try:
                    results = similar_search.search(self.caller["token"], body.get("query"),
                                                    body.get("limit", 5), body.get("min_similarity", 0.75))
                except similar_search.SearchError as e:
                    return self._send(e.status, {"error": str(e)})
                return self._send(200, {"results": results})
            return self._send(404, {"error": "not found"})
        except BadRequest as e:
            return self._send(400, {"error": str(e)})
        except Exception:
            traceback.print_exc()
            if path in ("/parse", "/grade"):
                # A grade-shaped body with a bogus assessment would be worse than an
                # honest error the UI can offer a retry for.
                return self._send(503, {"error": _ENGINE_ERROR})
            # /solve: fail as an honest unverified answer rather than a stack trace, so
            # a provider outage degrades the same way an uncovered problem does. The
            # exception text is NOT sent: it can hold provider details (e.g. a Gemini
            # 503 body) that mean nothing to a student.
            return self._send(200, {
                "verification": "unverified",
                "badge": "Unverified - engine error",
                "needs_llm_completion": True,
                "explanation": _ENGINE_ERROR,
                "route": "error", "latency_ms": 0,
            })

    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


def main():
    port = int(os.environ.get("PORT", 8000))
    provider = type(_llm()).__name__
    ui = "React build (frontend/dist)" if static_files.built() else "inline fallback (no frontend/dist)"
    print(f"Physics Engine  |  {len(ALL_CARDS)} formula cards  |  parser: {provider}  |  UI: {ui}")
    if _fake_parses is not None:
        print(f"E2E TEST MODE: parses are canned ({_FAKE_PARSE_PATH}). Rate limit is off.")
    if not (os.environ.get("GEMINI_API_KEY") or os.environ.get("ANTHROPIC_API_KEY")):
        print("WARNING: no API key set. Parsing will fail unless Ollama is running.")
        print("         Free key: https://aistudio.google.com/apikey")
    modes = [m for m, on in (("minted tokens", os.environ.get("JWT_SECRET")),
                             ("Supabase sign-in", supabase_auth.configured())) if on]
    if modes:
        print(f"Auth: {' + '.join(modes)}")
    else:
        print("WARNING: no auth configured. Every /solve, /parse and /grade call will 401.")
        print("         Set SUPABASE_URL + SUPABASE_PUBLISHABLE_KEY for Supabase sign-in,")
        print("         or JWT_SECRET and mint a token with: python3 mint_token.py --sub you")
    print(f"Problem log: on (Supabase problems_log; tag models: {', '.join(_problem_log.llm.models)}; embeddings: {_problem_log.embedder.model})"
          if _problem_log else "Problem log: off (set SUPABASE_SECRET_KEY to store and tag solved problems)")
    print(f"Listening on http://localhost:{port}")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()


if __name__ == "__main__":
    main()