"""
Row-level security tests -- run against the LOCAL Supabase stack.

    cd physics-engine
    npx supabase@2.121.0 start          # if it isn't running
    python3 eval/rls_tests.py

Exits non-zero on any failure, like ci_check.py.

WHY THIS IS SEPARATE FROM ci_check.py: ci_check runs offline with fakes, so it can run on
every pull request. Row-level security only means something when the real database
enforces it, so these tests talk to a real (local) Supabase through its REST API -- the
same path the browser and server.py use.

SAFETY: these tests create users, change roles and insert rows. They refuse to run unless
the Supabase URL is on this machine (127.0.0.1 / localhost), so they can never touch the
hosted project. Every user and row they create is deleted at the end, pass or fail.

Standard library only. Needs: the local stack running, Docker (to bootstrap the first admin
and clean up, as an operator would), and npx (to read the local URL and keys).
"""
import json
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
import uuid
from urllib.parse import urlparse

RUN = uuid.uuid4().hex[:8]                 # unique per run, so runs never collide
EMAIL = "rlstest-{}-" + RUN + "@test.dev"
PASSWORD = "local-only-Passw0rd!"
TEXT_TAG = f"[rls-test {RUN}]"
FEEDBACK_CARD = f"rls-test-{RUN}"           # card_id on this run's feedback rows
DB_CONTAINER = "supabase_db_local-dev"
CLI = [shutil.which("npx") or "npx", "supabase@2.121.0"]

failures = []


# ---------------------------------------------------------------- plumbing

def local_settings():
    out = subprocess.run(CLI + ["status", "-o", "json"], capture_output=True, text=True)
    try:
        s = json.loads(out.stdout)
    except ValueError:
        sys.exit("Couldn't read local Supabase status. Is it running? -> npx supabase@2.121.0 start")
    if urlparse(s["API_URL"]).hostname not in ("127.0.0.1", "localhost"):
        sys.exit(f"Refusing to run: {s['API_URL']} is not a local Supabase.")
    return s["API_URL"], s["PUBLISHABLE_KEY"], s["SECRET_KEY"]


URL, PUBLISHABLE, SECRET = local_settings()


def call(method, path, token=None, body=None, key=None, prefer=None):
    """Returns (status, parsed body). Never raises on an HTTP error code."""
    h = {"apikey": key or PUBLISHABLE, "Content-Type": "application/json"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    if prefer:
        h["Prefer"] = prefer
    req = urllib.request.Request(URL + path, method=method, headers=h,
                                 data=json.dumps(body).encode() if body is not None else None)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw or b"null")
        except ValueError:
            return e.code, raw.decode(errors="replace")


def code(body):
    return body.get("code") if isinstance(body, dict) else None


def sql(query):
    """Operator access to the local database (bootstrap and cleanup only)."""
    out = subprocess.run(["docker", "exec", "-i", DB_CONTAINER, "psql", "-U", "postgres",
                          "-d", "postgres", "-tAc", query], capture_output=True, text=True)
    if out.returncode != 0:
        sys.exit(f"SQL failed: {out.stderr.strip()}")
    return out.stdout.strip()


def sign_up(name):
    st, d = call("POST", "/auth/v1/signup", body={"email": EMAIL.format(name), "password": PASSWORD})
    if st != 200 or "access_token" not in d:
        sys.exit(f"Couldn't create test user {name}: {st} {d}")
    return d["access_token"], d["user"]["id"]


def check(label, got, want):
    ok = got == want
    print(f"  [{'PASS' if ok else 'FAIL'}] {label:62} got {got!r}")
    if not ok:
        failures.append(label)


def role_of(user_id):
    return sql(f"select role from public.profiles where id = '{user_id}'")


SERVER = {"key": SECRET}                     # what server.py would use to write the log
LOG_ROW = {"problem_text": f"{TEXT_TAG} Two blocks hang from a pulley.", "verification": "verified"}

GUESTS = []                 # guest ids this run created (no email, so cleaned up by id)
GUEST_DAILY_ADDED = [0]     # problems this run added to today's all-guest total


def field(d, key):
    return d.get(key) if isinstance(d, dict) else d


def reads_nothing(st, d):
    """Refused outright, or allowed but 0 rows: either way, nothing was read."""
    return st in (401, 403) or (st == 200 and d == [])


def sign_in_guest():
    """A guest, made the way the browser makes one (supabase.auth.signInAnonymously())."""
    st, d = call("POST", "/auth/v1/signup", body={})
    if st != 200 or "access_token" not in d:
        sys.exit(f"Couldn't create a guest: {st} {d}\n"
                 "Is enable_anonymous_sign_ins = true in supabase/config.toml? "
                 "Restart the stack after changing it.")
    GUESTS.append(d["user"]["id"])
    return d["access_token"], d["user"]["id"]

# ---------------------------------------------------------------- tests

def profiles_tests(alice, bob):
    print("\nprofiles")
    (a_tok, a_id), (b_tok, b_id) = alice, bob
    st, d = call("GET", "/rest/v1/profiles?select=id,role", a_tok)
    check("signup trigger gave alice exactly her own profile, role user",
          (st, [(r["id"], r["role"]) for r in d]), (200, [(a_id, "user")]))
    st, d = call("GET", f"/rest/v1/profiles?select=id&id=eq.{a_id}", b_tok)
    check("bob cannot read alice's profile (0 rows)", (st, len(d)), (200, 0))
    st, d = call("PATCH", f"/rest/v1/profiles?id=eq.{b_id}", b_tok, {"role": "admin"}, prefer="return=representation")
    check("bob promoting himself via the table is refused (42501)", (st, code(d)), (403, "42501"))
    check("  ...bob is still user", role_of(b_id), "user")
    st, d = call("PATCH", f"/rest/v1/profiles?id=eq.{a_id}", b_tok, {"role": "admin"}, prefer="return=representation")
    check("bob changing alice's role via the table is refused (42501)", (st, code(d)), (403, "42501"))
    st, d = call("POST", "/rest/v1/profiles", b_tok, {"id": str(uuid.uuid4()), "role": "admin"})
    check("bob inserting a fake profile is rejected (42501)", (st, code(d)), (403, "42501"))
    st, d = call("GET", "/rest/v1/profiles?select=id")
    check("no login: refused, cannot read profiles (42501)", (st, code(d)), (401, "42501"))


def topics_tests(alice):
    print("\ntopics")
    st, d = call("GET", "/rest/v1/topics?select=topic", alice[0])
    check("signed-in user reads all 17 topic pairs", (st, len(d)), (200, 17))
    st, d = call("GET", "/rest/v1/topics?select=topic")
    check("no login: refused, cannot read topics (42501)", (st, code(d)), (401, "42501"))
    st, d = call("POST", "/rest/v1/topics", alice[0], {"topic": "Fake", "subtopic": "Fake"})
    check("signed-in user cannot add topics (42501)", (st, code(d)), (403, "42501"))


def problems_log_tests(alice, admin):
    print("\nproblems_log")
    st, d = call("POST", "/rest/v1/problems_log", body={**LOG_ROW, "topic": "Mechanics", "subtopic": "Dynamics",
                                                        "tag_source": "engine_card"},
                 prefer="return=representation", **SERVER)
    check("server (secret key) writes a tagged row", st, 201)
    if st == 201:
        check("  ...created_at was rounded to the hour", d[0]["created_at"][14:19], "00:00")
    st, d = call("POST", "/rest/v1/problems_log", body={**LOG_ROW, "created_at": "2026-10-22T14:37:52Z"}, **SERVER)
    check("exact (non-hour) time is rejected (23514)", (st, code(d)), (400, "23514"))
    st, d = call("POST", "/rest/v1/problems_log", body={**LOG_ROW, "topic": "E&M", "subtopic": "Calorimetry",
                                                        "tag_source": "llm"}, **SERVER)
    check("invalid topic pair is rejected (23503)", (st, code(d)), (409, "23503"))
    st, d = call("POST", "/rest/v1/problems_log", body={**LOG_ROW, "topic": "Mechanics", "tag_source": "llm"}, **SERVER)
    check("topic without subtopic is rejected (23514)", (st, code(d)), (400, "23514"))
    st, d = call("POST", "/rest/v1/problems_log", body={**LOG_ROW, "redactions": -1}, **SERVER)
    check("negative redaction count is rejected (23514)", (st, code(d)), (400, "23514"))
    st, d = call("POST", "/rest/v1/problems_log", body=LOG_ROW, **SERVER)
    check("server writes an untagged row (tags come later)", st, 201)

    tagged = f"problem_text=like.{urllib.request.quote(TEXT_TAG)}*"
    st, d = call("GET", f"/rest/v1/problems_log?select=id&{tagged}", alice[0])
    check("normal user reads 0 rows of the log", (st, len(d)), (200, 0))
    st, d = call("POST", "/rest/v1/problems_log", alice[0], LOG_ROW)
    check("normal user cannot write the log (42501)", (st, code(d)), (403, "42501"))
    st, d = call("GET", f"/rest/v1/problems_log?select=id&{tagged}")
    check("no login: refused, cannot read the log (42501)", (st, code(d)), (401, "42501"))
    st, d = call("GET", f"/rest/v1/problems_log?select=id&{tagged}", admin[0])
    check("admin reads this run's 2 rows", (st, len(d)), (200, 2))
    st, d = call("POST", "/rest/v1/problems_log", admin[0], LOG_ROW)
    check("even an admin cannot write the log from the browser (42501)", (st, code(d)), (403, "42501"))


def tagging_tests():
    """The tagging columns' rules, then the server's own writer (problem_log.py) end to end."""
    print("\nproblems_log tagging (server writer)")
    pair = {"topic": "Mechanics", "subtopic": "Dynamics"}
    st, d = call("POST", "/rest/v1/problems_log", body={**LOG_ROW, **pair}, **SERVER)
    check("topic without tag_source is rejected (23514)", (st, code(d)), (400, "23514"))
    st, d = call("POST", "/rest/v1/problems_log", body={**LOG_ROW, "tag_source": "llm"}, **SERVER)
    check("tag_source without topic is rejected (23514)", (st, code(d)), (400, "23514"))
    st, d = call("POST", "/rest/v1/problems_log", body={**LOG_ROW, **pair, "tag_source": "guess"}, **SERVER)
    check("unknown tag_source is rejected (23514)", (st, code(d)), (400, "23514"))

    import os
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "engine"))
    from problem_log import SupabaseLogStore, log_and_tag, LogError
    from pipeline import solve_physics_problem
    store = SupabaseLogStore(URL, SECRET)
    solution = solve_physics_problem("rls", "atwood", {"m1": 4, "m2": 6, "g": 9.8}, ["a", "T"],
                                     topic_hint="Mechanics")
    reply = json.dumps({"topic": "E&M", "subtopic": "Circuits", "grade_level": "high_school",
                        "difficulty": "easy", "confidence": 0.9})       # disagrees with the card
    query = f"{TEXT_TAG} I'm jane@uni.edu. Atwood machine, 4 kg and 6 kg: find a and T."
    class FakeEmbedder:                                                  # no AI call in tests
        model = "fake-embed"

        def __call__(self, text):
            return [1.0] + [0.0] * 767
    counts = {}
    outcome = log_and_tag(query, {"verification": "verified", "trace": solution}, store,
                          llm=lambda prompt, schema: (reply, "fake-model"),
                          embedder=FakeEmbedder(), outcomes=counts)
    check("server writer: insert + tag + embed succeeds", (outcome, counts), ("tagged", {"embedded": 1}))
    st, d = call("GET", f"/rest/v1/problems_log?select=*&problem_text=like.*Atwood*"
                        f"&{'problem_text=like.' + urllib.request.quote(TEXT_TAG) + '*'}", **SERVER)
    row = d[0] if st == 200 and d else {}
    check("  ...stored text is redacted, count 1", ("jane@" in row.get("problem_text", ""), row.get("redactions")),
          (False, 1))
    check("  ...card label kept, source engine_card, card recorded",
          (row.get("topic"), row.get("subtopic"), row.get("tag_source"), row.get("matched_card")),
          ("Mechanics", "Dynamics", "engine_card", "MECH-DYN-ATWOOD"))
    check("  ...model disagreed -> needs_review with reason",
          (row.get("needs_review"), row.get("review_reason")), (True, "model said E&M / Circuits"))
    emb = row.get("embedding") or ""
    check("  ...768-number embedding stored with its model",
          (emb.count(",") + 1 if emb else 0, emb[:4], row.get("embedding_model")), (768, "[1,0", "fake-embed"))
    st, d = call("POST", "/rest/v1/problems_log", body={**LOG_ROW, "embedding": "[" + ",".join(["0"] * 768) + "]"}, **SERVER)
    check("embedding without a model name is rejected (23514)", (st, code(d)), (400, "23514"))
    st, d = call("POST", "/rest/v1/problems_log", body={**LOG_ROW, "embedding": "[1,2,3]", "embedding_model": "x"}, **SERVER)
    check("embedding of the wrong size is rejected", st in (400, 422), True)
    try:
        store.insert({**LOG_ROW, "redactions": -1})
        check("server writer: invalid row raises LogError", "accepted", "LogError")
    except LogError as e:
        check("server writer: invalid row raises LogError without row contents",
              ("23514" in str(e), "pulley" in str(e)), (True, False))


def admin_edit_tests(alice, admin):
    """The history page's rules: admins fix tags and the review flag; everything else is
    locked; non-admins and signed-out visitors change nothing. Run while alice is a user."""
    print("\nproblems_log admin edits (history page)")
    (a_tok, _), (adm_tok, adm_id) = alice, admin
    st, d = call("POST", "/rest/v1/problems_log", body={**LOG_ROW, "topic": "Mechanics", "subtopic": "Dynamics",
                 "tag_source": "llm", "tag_model": "fake-model", "needs_review": True,
                 "review_reason": "model said E&M / Circuits"}, prefer="return=representation", **SERVER)
    if st != 201:
        check("server writes a row to edit", st, 201)
        return
    row = f"/rest/v1/problems_log?id=eq.{d[0]['id']}"

    def patch(tok, fields, key=None):
        st, d = call("PATCH", row, tok, fields, key=key, prefer="return=representation")
        return st, (len(d) if isinstance(d, list) else code(d))

    def current():
        return call("GET", row + "&select=*", **SERVER)[1][0]

    check("admin fixes topic/subtopic/grade/difficulty (1 row)",
          patch(adm_tok, {"topic": "E&M", "subtopic": "Circuits", "grade_level": "intro_undergrad",
                          "difficulty": "medium"}), (200, 1))
    r = current()
    check("  ...stamped: source admin, model cleared, who + when",
          (r["tag_source"], r["tag_model"], r["tags_edited_by"], r["tags_edited_at"] is not None),
          ("admin", None, adm_id, True))
    check("admin clears the review flag (1 row)", patch(adm_tok, {"needs_review": False, "review_reason": None}), (200, 1))
    check("admin cannot change the problem text (42501)", patch(adm_tok, {"problem_text": "edited"}), (403, "42501"))
    check("admin cannot change the verification (42501)", patch(adm_tok, {"verification": "verified"}), (403, "42501"))
    check("admin cannot change the time (42501)", patch(adm_tok, {"created_at": "2026-01-01T00:00:00Z"}), (403, "42501"))
    check("admin cannot set tag_source by hand (42501)", patch(adm_tok, {"tag_source": "llm"}), (403, "42501"))
    check("admin cannot store an invalid topic pair (23503)", patch(adm_tok, {"subtopic": "Calorimetry"}), (409, "23503"))
    check("admin cannot store an unknown grade (23514)", patch(adm_tok, {"grade_level": "kindergarten"}), (400, "23514"))
    st, d = call("DELETE", row, adm_tok)
    check("admin cannot delete rows (42501)", (st, code(d)), (403, "42501"))
    check("admin cannot overwrite the embedding (42501)",
          patch(adm_tok, {"embedding": "[" + ",".join(["0"] * 768) + "]", "embedding_model": "x"}), (403, "42501"))
    check("normal user's edit changes 0 rows", patch(a_tok, {"topic": "Mechanics", "subtopic": "Dynamics"}), (200, 0))
    check("signed-out visitor cannot edit (42501)", patch(None, {"needs_review": True})[1], "42501")
    r = current()
    check("  ...row unchanged by the refused edits",
          (r["topic"], r["subtopic"], r["problem_text"], r["verification"], r["needs_review"]),
          ("E&M", "Circuits", LOG_ROW["problem_text"], "verified", False))
    st, _ = call("PATCH", row, body={"needs_review": True}, **SERVER)
    check("server (secret key) still updates, without an admin stamp",
          (st, current()["tags_edited_by"]), (204, adm_id))


def dashboard_tests(alice, admin):
    """Admin dashboard functions: correct counts over a known set of rows, only numbers (never
    text), inputs validated, and nobody but an admin can call them. Run while alice is a user.
    The rows sit on a fixed past day, so other tests' rows never change the counts."""
    print("\nadmin dashboard functions")
    (a_tok, _), (adm_tok, _) = alice, admin
    day = {"p_from": "2026-01-05T00:00:00Z", "p_to": "2026-01-06T00:00:00Z"}
    at = "2026-01-05T10:00:00Z"
    card = {"tag_source": "engine_card"}
    rows = [
        {"verification": "verified", "topic": "Mechanics", "subtopic": "Dynamics", "matched_card": "MECH-DYN-ATWOOD",
         "grade_level": "high_school", "difficulty": "easy", **card},
        {"verification": "verified", "topic": "Mechanics", "subtopic": "Dynamics", "matched_card": "MECH-DYN-ATWOOD",
         "grade_level": "high_school", "difficulty": "medium", **card},
        {"verification": "verified", "topic": "E&M", "subtopic": "Circuits", "matched_card": "EM-CIRCUIT",
         "grade_level": "intro_undergrad", **card},
        {"verification": "needs_review", "topic": "Mechanics", "subtopic": "Dynamics", "tag_source": "llm"},
        {"verification": "unverified"},                                            # not tagged yet
        {"verification": "unverified", "topic": "Other", "subtopic": "Other", "tag_source": "llm",
         "needs_review": True, "review_reason": "outside the formula library"},
    ]
    for r in rows:
        st, _ = call("POST", "/rest/v1/problems_log", body={**LOG_ROW, **r, "created_at": at}, **SERVER)
        if st != 201:
            check("server writes the dashboard test rows", st, 201)
            return

    def rpc(fn, body, tok=adm_tok):
        return call("POST", f"/rest/v1/rpc/{fn}", tok, body)

    st, d = rpc("dashboard_summary", day)
    check("summary counts every row in the range",
          (st, d[0] if st == 200 else d),
          (200, {"total": 6, "verified": 3, "needs_review": 1, "unverified": 2,
                 "tagged": 5, "untagged": 1, "awaiting_review": 1, "not_embedded": 6}))
    check("  ...embedding count is readable by an admin (column permissions)",
          st == 200 and "not_embedded" in (d[0] if st == 200 and d else {}), True)
    st, d = rpc("dashboard_breakdown", {**day, "p_dimension": "topic"})
    check("topic breakdown: per topic and badge, untagged kept",
          (st, {r["value"]: (r["total"], r["verified"], r["needs_review"], r["unverified"]) for r in d} if st == 200 else d),
          (200, {"Mechanics": (3, 2, 1, 0), "E&M": (1, 1, 0, 0), "Other": (1, 0, 0, 1), "untagged": (1, 0, 0, 1)}))
    check("  ...largest topic comes first", d[0]["value"] if st == 200 and d else None, "Mechanics")
    st, d = rpc("dashboard_breakdown", {**day, "p_dimension": "grade_level"})
    check("grade breakdown",
          (st, {r["value"]: r["total"] for r in d} if st == 200 else d),
          (200, {"high_school": 2, "intro_undergrad": 1, "untagged": 3}))
    st, d = rpc("dashboard_most_asked", {**day, "p_limit": 10})
    check("most-asked by formula card, biggest first",
          (st, [(r["matched_card"], r["total"]) for r in d] if st == 200 else d),
          (200, [("MECH-DYN-ATWOOD", 2), ("EM-CIRCUIT", 1)]))
    check("no function returns problem text",
          any("problem_text" in r for fn, b in [("dashboard_summary", day), ("dashboard_breakdown", {**day, "p_dimension": "topic"}),
                                               ("dashboard_most_asked", day)] for r in rpc(fn, b)[1]), False)
    st, d = rpc("dashboard_breakdown", {**day, "p_dimension": "problem_text"})
    check("unknown dimension is rejected (22023)", (st, code(d)), (400, "22023"))
    st, d = rpc("dashboard_summary", {"p_from": day["p_to"], "p_to": day["p_from"]})
    check("backwards date range is rejected (22023)", (st, code(d)), (400, "22023"))
    st, d = rpc("dashboard_most_asked", {**day, "p_limit": 0})
    check("limit outside 1-100 is rejected (22023)", (st, code(d)), (400, "22023"))
    st, d = rpc("dashboard_export", day)
    got = {(r["section"], r["value"]): (r["total"], r["verified"], r["needs_review"], r["unverified"])
           for r in d} if st == 200 else d
    check("export: headline rows, each split by badge",
          {k: v for k, v in got.items() if k[0] == "summary"} if st == 200 else got,
          {("summary", "all problems"): (6, 3, 1, 2), ("summary", "tagged"): (5, 3, 1, 1),
           ("summary", "untagged"): (1, 0, 0, 1), ("summary", "awaiting review"): (1, 0, 0, 1),
           ("summary", "not embedded"): (6, 3, 1, 2)})
    check("export: topic rows match the topic breakdown",
          {k[1]: v for k, v in got.items() if k[0] == "topic"} if st == 200 else got,
          {"Mechanics": (3, 2, 1, 0), "E&M": (1, 1, 0, 0), "Other": (1, 0, 0, 1), "untagged": (1, 0, 0, 1)})
    check("export: also subtopic, grade and difficulty sections",
          sorted({k[0] for k in got}) if st == 200 else got, ["difficulty", "grade_level", "subtopic", "summary", "topic"])
    req = urllib.request.Request(URL + "/rest/v1/rpc/dashboard_export", method="POST", data=json.dumps(day).encode(),
                                 headers={"apikey": PUBLISHABLE, "Authorization": f"Bearer {adm_tok}",
                                          "Content-Type": "application/json", "Accept": "text/csv"})
    with urllib.request.urlopen(req, timeout=15) as r:
        ctype, lines = r.headers.get("Content-Type", ""), r.read().decode().splitlines()
    import csv                         # read it as a spreadsheet would (values with spaces are quoted)
    table = list(csv.reader(lines))
    check("export as a CSV file: header row, then one line per number",
          (ctype.startswith("text/csv"), table[0], table[1]),
          (True, ["section", "value", "total", "verified", "needs_review", "unverified"],
           ["summary", "all problems", "6", "3", "1", "2"]))
    check("  ...no problem text anywhere in the file", any(TEXT_TAG in line for line in lines), False)
    st, d = rpc("dashboard_summary", day, a_tok)
    check("normal user is refused (42501)", (st, code(d)), (403, "42501"))
    st, d = rpc("dashboard_export", day, a_tok)
    check("normal user cannot export (42501)", (st, code(d)), (403, "42501"))
    st, d = rpc("dashboard_breakdown", {**day, "p_dimension": "topic"}, None)
    check("signed-out visitor is refused", st in (401, 403), True)


def backfill_tests():
    """backfill.py against the real database: fills missing tags and embeddings on this run's
    rows only, uses the card's label, and never overwrites an admin's correction."""
    print("\nbackfill (batch run)")
    import os
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "engine"))
    import backfill
    from problem_log import SupabaseLogStore
    store = SupabaseLogStore(URL, SECRET)
    mark = f"{TEXT_TAG} backfill"
    ids = {}
    for name, extra in [("card", {"matched_card": "MECH-DYN-ATWOOD"}), ("plain", {}),
                        ("admin", {"topic": "Thermodynamics", "subtopic": "Entropy", "tag_source": "admin"})]:
        st, d = call("POST", "/rest/v1/problems_log", body={**LOG_ROW, "problem_text": f"{mark} {name}", **extra},
                     prefer="return=representation", **SERVER)
        ids[name] = d[0]["id"] if st == 201 else None
    if None in ids.values():
        check("server writes the backfill test rows", ids, "all written")
        return
    only_mine = f"problem_text=like.{urllib.request.quote(mark)}*"

    def llm(prompt, schema):
        return json.dumps({"topic": "E&M", "subtopic": "Circuits", "grade_level": "high_school",
                           "difficulty": "easy", "confidence": 0.9}), "fake-model"

    class Emb:
        model = "fake-embed"

        def __call__(self, text):
            return [0.0] * 767 + [1.0]

    tags = backfill.fill_tags(store, llm, limit=10, extra=only_mine)
    embs = backfill.fill_embeddings(store, Emb(), limit=10, extra=only_mine)
    check("tags: the 2 untagged rows filled, nothing failed", (tags["tagged"], tags["failed"]), (2, 0))
    check("embeddings: all 3 rows filled", embs["embedded"], 3)
    rows = {r["id"]: r for r in call("GET", f"/rest/v1/problems_log?select=*&{only_mine}", **SERVER)[1]}
    check("  ...card row tagged from its card",
          (rows[ids["card"]]["topic"], rows[ids["card"]]["tag_source"]), ("Mechanics", "engine_card"))
    check("  ...plain row tagged by the model", (rows[ids["plain"]]["topic"], rows[ids["plain"]]["tag_source"]),
          ("E&M", "llm"))
    check("  ...admin's correction untouched",
          (rows[ids["admin"]]["topic"], rows[ids["admin"]]["tag_source"]), ("Thermodynamics", "admin"))
    changed = store.update(ids["admin"], {"topic": "Mechanics", "subtopic": "Dynamics", "tag_source": "llm"},
                           only_if="topic=is.null")
    check("conditional write on an already-tagged row changes 0 rows", changed, 0)
    again = backfill.fill_tags(store, llm, limit=10, extra=only_mine)
    check("second run finds nothing left to do", (again["tagged"], again["failed"]), (0, 0))


def similar_tests(alice, admin):
    """similar_problems / match_problems: nearest first, the cutoff and limit respected, the
    problem itself left out, inputs validated, admins only. Hand-made embeddings give exact
    scores; they point along dimensions 5 and 6, which no other test uses."""
    print("\nfind similar problems")
    (a_tok, _), (adm_tok, _) = alice, admin

    def vec(**dims):                       # vec(d5=1.0) -> 768 numbers, zero elsewhere
        v = [0.0] * 768
        for k, x in dims.items():
            v[int(k[1:])] = x
        return "[" + ",".join(repr(x) for x in v) + "]"

    mark = f"{TEXT_TAG} similar"
    made = {}
    for name, e in [("A", vec(d5=1.0)), ("D", vec(d5=1.0)), ("B", vec(d5=0.9, d6=0.43589)),
                    ("C", vec(d6=1.0)), ("none", None)]:
        body = {**LOG_ROW, "problem_text": f"{mark} {name}"}
        if e:
            body.update(embedding=e, embedding_model="fake-embed")
        st, d = call("POST", "/rest/v1/problems_log", body=body, prefer="return=representation", **SERVER)
        made[name] = d[0]["id"] if st == 201 else None
    if None in made.values():
        check("server writes the similarity test rows", made, "all written")
        return
    name_of = {v: k for k, v in made.items()}

    def rpc(fn, body, tok=adm_tok):
        st, d = call("POST", f"/rest/v1/rpc/{fn}", tok, body)
        return st, ([(name_of.get(r["id"], "other"), round(r["similarity"], 2)) for r in d] if st == 200 else code(d))

    check("similar to A: nearest first, A itself left out, unrelated C cut off",
          rpc("similar_problems", {"p_id": made["A"]}), (200, [("D", 1.0), ("B", 0.9)]))
    check("limit 1 keeps only the closest", rpc("similar_problems", {"p_id": made["A"], "p_limit": 1}), (200, [("D", 1.0)]))
    check("a stricter cutoff (0.95) drops B", rpc("similar_problems", {"p_id": made["A"], "p_min_similarity": 0.95}),
          (200, [("D", 1.0)]))
    st, got = rpc("match_problems", {"p_embedding": vec(d5=1.0), "p_limit": 3})
    check("search by embedding finds A, D and B", (st, sorted(n for n, _ in got) if st == 200 else got), (200, ["A", "B", "D"]))
    check("problem without an embedding is refused (22023)", rpc("similar_problems", {"p_id": made["none"]}), (400, "22023"))
    check("unknown problem is refused (22023)", rpc("similar_problems", {"p_id": str(uuid.uuid4())}), (400, "22023"))
    check("wrong-size embedding is refused (22023)", rpc("match_problems", {"p_embedding": "[1,2,3]"}), (400, "22023"))
    check("limit outside 1-50 is refused (22023)", rpc("similar_problems", {"p_id": made["A"], "p_limit": 0}), (400, "22023"))
    check("cutoff outside 0-1 is refused (22023)", rpc("similar_problems", {"p_id": made["A"], "p_min_similarity": 1.5}),
          (400, "22023"))
    check("normal user is refused (42501)", rpc("similar_problems", {"p_id": made["A"]}, a_tok), (403, "42501"))
    st, _ = call("POST", "/rest/v1/rpc/similar_problems", None, {"p_id": made["A"]})
    check("signed-out visitor is refused", st in (401, 403), True)

    # The server's search module (POST /similar), against this database, with a stand-in AI.
    import os
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "engine"))
    import similar_search

    class Emb:
        model = "fake-embed"

        def __call__(self, text):
            return [float(x) for x in vec(d5=1.0)[1:-1].split(",")]
    saved = {k: os.environ.get(k) for k in ("SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY")}
    os.environ.update(SUPABASE_URL=URL, SUPABASE_PUBLISHABLE_KEY=PUBLISHABLE)
    try:
        got = similar_search.search(adm_tok, "two masses over a pulley", limit=3, embedder=Emb())
        check("search API: admin finds A, D and B", sorted(name_of.get(r["id"], "other") for r in got), ["A", "B", "D"])
        try:
            similar_search.search(a_tok, "two masses over a pulley", embedder=Emb())
            check("search API: normal user is refused (403)", "allowed", 403)
        except similar_search.SearchError as e:
            check("search API: normal user is refused (403)", e.status, 403)
    finally:
        for k, v in saved.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


def most_asked_by_meaning_tests(alice, admin):
    """dashboard_most_asked_by_meaning groups near-duplicate problems, biggest group first, each
    problem in one group only, only inside the date range. Hand-made embeddings on dimensions
    7-11 (unused elsewhere) give exact similarities; rows sit on fixed past days."""
    print("\nmost-asked by meaning (v2)")
    (a_tok, _), (adm_tok, _) = alice, admin

    def vec(**dims):
        v = [0.0] * 768
        for k, x in dims.items():
            v[int(k[1:])] = x
        return "[" + ",".join(repr(x) for x in v) + "]"

    day = {"p_from": "2026-01-12T00:00:00Z", "p_to": "2026-01-13T00:00:00Z"}
    rows = [("pulley 1", vec(d7=1.0), "2026-01-12T09:00:00Z"),
            ("pulley 2", vec(d7=0.99, d10=0.14107), "2026-01-12T10:00:00Z"),       # 0.99 to pulley 1
            ("pulley 3", vec(d7=0.98, d10=0.19900), "2026-01-12T11:00:00Z"),       # 0.98 to pulley 1
            ("ramp 1", vec(d8=1.0), "2026-01-12T09:00:00Z"),
            ("ramp 2", vec(d8=0.95, d11=0.31225), "2026-01-12T12:00:00Z"),         # 0.95 to ramp 1
            ("circuit", vec(d9=1.0), "2026-01-12T13:00:00Z"),
            ("pulley, other day", vec(d7=1.0), "2026-01-20T09:00:00Z")]            # outside the range
    for name, e, at in rows:
        st, _ = call("POST", "/rest/v1/problems_log", body={**LOG_ROW, "problem_text": f"{TEXT_TAG} v2 {name}",
                     "embedding": e, "embedding_model": "fake-embed", "created_at": at}, **SERVER)
        if st != 201:
            check("server writes the v2 test rows", st, 201)
            return

    def groups(body, tok=adm_tok):
        st, d = call("POST", "/rest/v1/rpc/dashboard_most_asked_by_meaning", tok, {**day, **body})
        return st, ([r["group_size"] for r in d] if st == 200 else code(d))

    check("groups near-duplicates, biggest first, the other day left out", groups({}), (200, [3, 2, 1]))
    st, d = call("POST", "/rest/v1/rpc/dashboard_most_asked_by_meaning", adm_tok, day)
    check("  ...each group shows one example problem from it",
          d[0]["example_text"].startswith(f"{TEXT_TAG} v2 pulley") if st == 200 else d, True)
    # 0.985 sits clearly between the pairs (pulley 1-2: 0.99, 2-3: 0.998, 1-3: 0.98, ramps: 0.95),
    # never on one: a cutoff equal to a score is decided by rounding, not by the code.
    check("a stricter cutoff (0.985) splits the looser group", groups({"p_min_similarity": 0.985}), (200, [3, 1, 1, 1]))
    check("limit 1 returns only the biggest group", groups({"p_limit": 1}), (200, [3]))
    # Load-test fix: neighbours are looked for only inside the sample (the newest p_max_rows), so the
    # work stays bounded. The newest 3 (circuit, ramp 2, pulley 3) aren't alike -> three groups of 1.
    # The old unbounded version matched them against older rows too and gave [3, 2, 1].
    check("p_max_rows 3: only the newest 3 are compared", groups({"p_max_rows": 3}), (200, [1, 1, 1]))
    check("cutoff below 0.5 is refused (22023)", groups({"p_min_similarity": 0.3}), (400, "22023"))
    check("normal user is refused (42501)", groups({}, a_tok), (403, "42501"))


def trend_tests(alice, admin):
    """dashboard_trend: one row per day or week, split by badge, empty periods included as zeros,
    weeks starting Monday; inputs validated; admins only. Rows sit on fixed past days in March."""
    print("\nproblems over time (trend)")
    (a_tok, _), (adm_tok, _) = alice, admin
    rows = [("verified", "2026-03-02T10:00:00Z"), ("verified", "2026-03-02T15:00:00Z"),
            ("unverified", "2026-03-02T16:00:00Z"),                          # Mon 2 Mar
            ("needs_review", "2026-03-04T09:00:00Z"),                        # Wed 4 Mar (Tue 3 is empty)
            ("verified", "2026-03-09T11:00:00Z")]                            # Mon 9 Mar: next week
    for v, at in rows:
        st, _ = call("POST", "/rest/v1/problems_log", body={**LOG_ROW, "verification": v, "created_at": at}, **SERVER)
        if st != 201:
            check("server writes the trend test rows", st, 201)
            return

    def trend(body, tok=adm_tok):
        st, d = call("POST", "/rest/v1/rpc/dashboard_trend", tok, body)
        return st, ([(r["period_start"][:10], r["total"], r["verified"], r["needs_review"], r["unverified"])
                     for r in d] if st == 200 else code(d))

    check("by day: every day in range, the empty day as zeros",
          trend({"p_bucket": "day", "p_from": "2026-03-02T00:00:00Z", "p_to": "2026-03-05T00:00:00Z"}),
          (200, [("2026-03-02", 3, 2, 0, 1), ("2026-03-03", 0, 0, 0, 0), ("2026-03-04", 1, 0, 1, 0)]))
    check("by week: weeks start Monday",
          trend({"p_bucket": "week", "p_from": "2026-03-02T00:00:00Z", "p_to": "2026-03-16T00:00:00Z"}),
          (200, [("2026-03-02", 4, 2, 1, 1), ("2026-03-09", 1, 1, 0, 0)]))
    check("unknown bucket is refused (22023)",
          trend({"p_bucket": "hour", "p_from": "2026-03-02T00:00:00Z", "p_to": "2026-03-03T00:00:00Z"}), (400, "22023"))
    check("range over 400 days is refused (22023)",
          trend({"p_bucket": "day", "p_from": "2025-01-01T00:00:00Z", "p_to": "2026-03-03T00:00:00Z"}), (400, "22023"))
    check("normal user is refused (42501)",
          trend({"p_bucket": "day", "p_from": "2026-03-02T00:00:00Z", "p_to": "2026-03-03T00:00:00Z"}, a_tok),
          (403, "42501"))


def alert_tests(alice, admin):
    """Unverified-spike alert: fires on a real jump, stays quiet on a small day or with no history,
    raises one alert per spike, and admins can read and acknowledge (only) the alert. The hourly
    check is run directly, as the scheduler would, with a fixed 'now' on past dates."""
    print("\nunverified-spike alert")
    (a_tok, _), (adm_tok, _) = alice, admin

    def put(count, unverified, start, step_hours=1):
        import datetime
        t = datetime.datetime.fromisoformat(start.replace("Z", "+00:00"))
        for i in range(count):
            at = (t + datetime.timedelta(hours=i * step_hours)).strftime("%Y-%m-%dT%H:00:00Z")
            v = "unverified" if i < unverified else "verified"
            st, _ = call("POST", "/rest/v1/problems_log", body={**LOG_ROW, "verification": v, "created_at": at}, **SERVER)
            if st != 201:
                return False
        return True

    ok = (put(20, 2, "2026-04-02T10:00:00Z", 12)          # baseline: 10% unverified over two weeks
          and put(10, 5, "2026-04-15T00:00:00Z")           # last 24 h: 50% unverified -> spike
          and put(20, 0, "2026-05-02T10:00:00Z", 12)       # May baseline: 0%
          and put(3, 3, "2026-05-15T05:00:00Z")            # May: only 3 problems -> too few
          and put(10, 10, "2026-06-15T00:00:00Z"))         # June: bad day but no history
    if not ok:
        check("server writes the alert test rows", ok, True)
        return

    def run_check(at):
        return sql(f"select public.check_unverified_spike('{at}')")

    check("real jump (10% -> 50%) raises an alert", run_check("2026-04-15T12:00:00Z"), "t")
    check("  ...run again: no second alert for the same spike", run_check("2026-04-15T12:00:00Z"), "f")
    check("quiet day (3 problems) raises nothing", run_check("2026-05-15T12:00:00Z"), "f")
    check("no history to compare with raises nothing", run_check("2026-06-15T12:00:00Z"), "f")

    st, d = call("GET", "/rest/v1/admin_alerts?select=*&window_end=eq.2026-04-15T12:00:00%2B00:00", adm_tok)
    a = d[0] if st == 200 and len(d) == 1 else {}
    check("admin sees exactly one alert with the right numbers",
          (st, len(d) if st == 200 else d, a.get("recent_total"), a.get("recent_unverified"), a.get("baseline_total")),
          (200, 1, 10, 5, 20))
    check("  ...message states the jump", ("50%" in a.get("message", ""), "10%" in a.get("message", "")), (True, True))
    st, d = call("GET", "/rest/v1/admin_alerts?select=id", a_tok)
    check("normal user sees no alerts", (st, len(d) if st == 200 else d), (200, 0))
    st, _ = call("GET", "/rest/v1/admin_alerts?select=id")
    check("signed-out visitor is refused", st, 401)
    row = f"/rest/v1/admin_alerts?id=eq.{a.get('id')}"
    st, d = call("PATCH", row, adm_tok, {"acknowledged_at": "2026-04-15T13:00:00Z"}, prefer="return=representation")
    check("admin acknowledges the alert", (st, len(d) if st == 200 else d), (200, 1))
    st, d = call("PATCH", row, adm_tok, {"recent_share": 0.0})
    check("admin cannot change the alert's numbers (42501)", (st, code(d)), (403, "42501"))
    st, d = call("DELETE", row, adm_tok)
    check("admin cannot delete alerts (42501)", (st, code(d)), (403, "42501"))
    st, d = call("POST", "/rest/v1/rpc/check_unverified_spike", adm_tok, {})
    check("nobody can run the check from a browser", st in (401, 403, 404), True)
    st, d = call("POST", "/rest/v1/rpc/dashboard_unverified_status", adm_tok, {})
    check("admin reads the current numbers", (st, sorted(d[0]) if st == 200 and d else d),
          (200, sorted(["window_start", "window_end", "recent_total", "recent_unverified", "recent_share",
                        "baseline_total", "baseline_share", "is_spike"])))
    st, d = call("POST", "/rest/v1/rpc/dashboard_unverified_status", a_tok, {})
    check("normal user cannot read them (42501)", (st, code(d)), (403, "42501"))


def retention_tests(alice, admin):
    """Data retention: the nightly purge deletes saved problems older than the set period and
    keeps the rest; the period is a setting, not code; nobody can run the purge or change the
    setting from a browser. Runs the purge at a fixed 'now' (20 Jan 2026), so with 90 days the
    cutoff is 22 Oct 2025 -- before every other test's rows."""
    print("\ndata retention (nightly purge)")
    (a_tok, _), (adm_tok, _) = alice, admin
    mark = f"{TEXT_TAG} retention"
    ids = {}
    for name, at in [("old", "2025-09-01T10:00:00Z"), ("on the cutoff", "2025-10-22T00:00:00Z"), ("recent", "2026-01-10T10:00:00Z")]:
        st, d = call("POST", "/rest/v1/problems_log", body={**LOG_ROW, "problem_text": f"{mark} {name}", "created_at": at,
                     "embedding": "[" + ",".join(["0"] * 767 + ["1"]) + "]", "embedding_model": "fake-embed"},
                     prefer="return=representation", **SERVER)
        ids[name] = d[0]["id"] if st == 201 else None
    if None in ids.values():
        check("server writes the retention test rows", ids, "all written")
        return

    def alive():
        st, d = call("GET", f"/rest/v1/problems_log?select=problem_text&problem_text=like.{urllib.request.quote(mark)}*", **SERVER)
        return sorted(r["problem_text"].split(" retention ")[1] for r in d)

    def keep(days):
        return call("PATCH", "/rest/v1/data_retention?table_name=eq.problems_log", body={"keep_days": days}, **SERVER)[0]

    try:
        keep(400)
        sql("select public.purge_expired_problems('2026-01-20T00:00:00Z')")
        check("400-day setting: nothing of ours is old enough to delete", alive(), ["old", "on the cutoff", "recent"])
        keep(90)
        n = int(sql("select public.purge_expired_problems('2026-01-20T00:00:00Z')"))
        check("90-day setting: the old problem is deleted", alive(), ["on the cutoff", "recent"])
        check("  ...the purge reports how many it deleted", n >= 1, True)
        check("  ...a problem exactly on the cutoff is kept (only older ones go)", "on the cutoff" in alive(), True)
        # Harsh's condition 1: the embedding goes with the text. It is a column on the same row, so
        # the row's deletion removes both; checked directly, and no other app table stores embeddings.
        check("  ...the old problem's embedding is gone too (no row, no vector left)",
              sql(f"select count(*) from public.problems_log where id = '{ids['old']}'"), "0")
        check("  ...the kept problems still have theirs",
              sql(f"select count(*) from public.problems_log where id in ('{ids['on the cutoff']}', '{ids['recent']}') and embedding is not null"), "2")
        check("  ...problems_log is the only app table that stores embeddings",
              sql("select string_agg(distinct c.table_name, ',') from information_schema.columns c "
                  "where c.table_schema = 'public' and c.udt_name = 'vector'"), "problems_log")
        st, d = call("PATCH", "/rest/v1/data_retention?table_name=eq.problems_log", body={"keep_days": 3}, **SERVER)
        check("a period under 7 days is refused (23514)", (st, code(d)), (400, "23514"))
        st, d = call("GET", "/rest/v1/data_retention?select=table_name,keep_days", adm_tok)
        check("admin can read the setting", (st, d), (200, [{"table_name": "problems_log", "keep_days": 90}]))
        st, d = call("GET", "/rest/v1/data_retention?select=keep_days", a_tok)
        check("normal user can't read it (0 rows)", (st, len(d) if st == 200 else d), (200, 0))
        st, d = call("PATCH", "/rest/v1/data_retention?table_name=eq.problems_log", adm_tok, {"keep_days": 3650})
        check("admin can't change it from a browser (42501)", (st, code(d)), (403, "42501"))
        st, _ = call("POST", "/rest/v1/rpc/purge_expired_problems", adm_tok, {})
        check("nobody can run the purge from a browser", st in (401, 403, 404), True)
    finally:
        keep(90)


def redaction_end_to_end():
    """Harsh's condition 2: a made-up name, email and phone number are removed BEFORE saving.
    Goes through the server's real save path (problem_log.save_row -> SupabaseLogStore) into the
    database, then reads back exactly what was stored."""
    print("\npersonal details removed before saving (end to end)")
    import os
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "engine"))
    from problem_log import save_row, SupabaseLogStore
    query = (f"{TEXT_TAG} Hi, my name is Priya Sharma, email priya.sharma@example.com, phone 617-555-0199. "
             "A 2 kg block slides down a 30 degree ramp. How fast is it after 3 m?")
    saved = save_row(query, {"verification": "unverified", "trace": {"route": "no_deterministic_path"}},
                     SupabaseLogStore(URL, SECRET))
    st, d = call("GET", f"/rest/v1/problems_log?id=eq.{saved[0]}&select=problem_text,redactions", **SERVER)
    row = d[0] if st == 200 and d else {}
    text = row.get("problem_text", "")
    check("stored text has no name, email or phone",
          [x for x in ("Priya", "Sharma", "priya.sharma@example.com", "617-555-0199") if x in text], [])
    check("  ...markers stored in their place", all(m in text for m in ("[NAME]", "[EMAIL]", "[PHONE]")), True)
    check("  ...3 items counted", row.get("redactions"), 3)
    check("  ...the physics is untouched", "A 2 kg block slides down a 30 degree ramp. How fast is it after 3 m?" in text, True)


def digest_tests(alice, admin):
    """Weekly digest: digest_numbers counts one Monday-to-Sunday week exactly (UTC), with the week
    before for comparison; only the server key can run it; digests are saved by the script and read
    by admins only. Rows sit in the fixed weeks of 26 Jan and 2 Feb 2026."""
    print("\nweekly digest")
    import os
    import datetime as dt
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    import digest
    (a_tok, _), (adm_tok, _) = alice, admin
    mech, emc = {"topic": "Mechanics", "subtopic": "Dynamics", "tag_source": "llm"}, {"topic": "E&M", "subtopic": "Circuits", "tag_source": "llm"}
    rows = [({**mech, "verification": "verified", "matched_card": "MECH-DYN-ATWOOD"}, "2026-02-02T10:00:00Z"),
            ({**mech, "verification": "verified", "matched_card": "MECH-DYN-ATWOOD"}, "2026-02-03T10:00:00Z"),
            ({**mech, "verification": "unverified"}, "2026-02-04T10:00:00Z"),
            ({**emc, "verification": "needs_review"}, "2026-02-05T10:00:00Z"),
            ({"verification": "unverified"}, "2026-02-08T23:00:00Z"),          # Sunday night: still this week
            ({"verification": "verified"}, "2026-02-09T00:00:00Z"),            # next Monday: not this week
            ({"verification": "verified"}, "2026-01-30T10:00:00Z"),            # the week before
            ({"verification": "verified"}, "2026-01-31T10:00:00Z")]
    for extra, at in rows:
        st, _ = call("POST", "/rest/v1/problems_log", body={**LOG_ROW, **extra, "created_at": at}, **SERVER)
        if st != 201:
            check("server writes the digest test rows", st, 201)
            return
    try:
        st, n = call("POST", "/rest/v1/rpc/digest_numbers", body={"p_week_start": "2026-02-02"}, **SERVER)
        got = {k: n.get(k) for k in ("total", "verified", "needs_review", "unverified", "untagged", "previous_week_total", "alerts")} if st == 200 else (st, n)
        check("counts one Monday-to-Sunday week exactly, with the week before",
              got, {"total": 5, "verified": 2, "needs_review": 1, "unverified": 2, "untagged": 1, "previous_week_total": 2, "alerts": 0})
        check("  ...top topics with their unverified counts",
              n.get("top_topics") if st == 200 else None,
              [{"topic": "Mechanics", "count": 3, "unverified": 1}, {"topic": "E&M", "count": 1, "unverified": 0}])
        check("  ...most-used formula cards", n.get("top_cards") if st == 200 else None, [{"card": "MECH-DYN-ATWOOD", "count": 2}])
        check("  ...numbers and names only: no problem text anywhere", TEXT_TAG in json.dumps(n), False)
        st, d = call("POST", "/rest/v1/rpc/digest_numbers", body={"p_week_start": "2026-02-03"}, **SERVER)
        check("a week must start on a Monday (22023)", (st, code(d)), (400, "22023"))
        st, d = call("POST", "/rest/v1/rpc/digest_numbers", adm_tok, {"p_week_start": "2026-02-02"})
        check("an admin can't run it from a browser", st in (401, 403, 404), True)

        def fake_llm(prompt, schema):
            return json.dumps({"summary": "5 problems were saved, up from 2. 2 were verified.",
                               "highlights": ["Mechanics had 1 unverified answer"]}), "fake-model"

        store = digest.DigestStore(URL, SECRET)
        row = digest.build(dt.date(2026, 2, 2), store, fake_llm)
        store.save(row)
        store.save(row)                                               # running twice replaces, never duplicates
        st, d = call("GET", "/rest/v1/admin_digests?week_start=eq.2026-02-02&select=week_end,source,model,summary,numbers", adm_tok)
        check("script saves the digest; admin reads it (once, even after two runs)",
              (st, [(r["week_end"], r["source"], r["model"], r["numbers"]["total"]) for r in d] if st == 200 else d),
              (200, [("2026-02-09", "ai", "fake-model", 5)]))
        st, d = call("GET", "/rest/v1/admin_digests?select=week_start", a_tok)
        check("normal user can't read digests (0 rows)", (st, len(d) if st == 200 else d), (200, 0))
        st, _ = call("GET", "/rest/v1/admin_digests?select=week_start")
        check("signed out can't read digests", st in (401, 403), True)
        st, d = call("POST", "/rest/v1/admin_digests", adm_tok, {"week_start": "2026-02-16", "week_end": "2026-02-23",
                                                                "numbers": {}, "summary": "x", "source": "plain"})
        check("admin can't write a digest from a browser (42501)", (st, code(d)), (403, "42501"))
    finally:
        sql("delete from public.admin_digests where week_start = '2026-02-02'")


def privilege_tests():
    """Least privilege (security review): browser roles hold only what the app uses. Checked in
    the catalog, because some privileges (TRUNCATE) can't even be attempted through the API."""
    print("\nleast privilege (security review)")

    def has(role, table, priv):
        return sql(f"select has_table_privilege('{role}', 'public.{table}', '{priv}')") == "t"

    tables = ["profiles", "topics", "problems_log", "admin_alerts", "admin_digests", "guest_usage", "guest_daily_usage","answer_feedback", "answer_feedback_usage"]
    check("signed-out visitors hold no privilege on any app table",
          [t for t in tables for pr in ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE") if has("anon", t, pr)], [])
    check("signed-in users can never DELETE or TRUNCATE app tables",
          [t for t in tables for pr in ("DELETE", "TRUNCATE") if has("authenticated", t, pr)], [])
    check("signed-in users read only profiles, topics, problems_log, admin_alerts, admin_digests, answer_feedback",
          sorted(t for t in tables if has("authenticated", t, "SELECT")),
          ["admin_alerts", "admin_digests", "answer_feedback", "problems_log", "profiles", "topics"])
    check("trigger functions can't be executed by browser roles",
          sql("select bool_or(has_function_privilege(r, f, 'execute')) from unnest(array['anon','authenticated']) r, "
              "unnest(array['public.handle_new_user()','public.problems_log_stamp_admin_edit()']::regprocedure[]) f"), "f")
    check("every security-definer function pins its search_path",
          sql("select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace "
              "where n.nspname = 'public' and p.prosecdef and not exists "
              "(select 1 from unnest(coalesce(p.proconfig, '{}')) c where c like 'search_path=%')"), "0")


def role_tests(alice, bob, admin):
    print("\nset_user_role / admin_list_users")
    (a_tok, a_id), (b_tok, b_id), (adm_tok, adm_id) = alice, bob, admin

    def set_role(tok, target, role):
        st, d = call("POST", "/rest/v1/rpc/set_user_role", tok, {"target_user": target, "new_role": role})
        return st, code(d)

    check("user cannot promote another user (42501)", set_role(b_tok, a_id, "admin"), (403, "42501"))
    check("user cannot promote himself (42501)", set_role(b_tok, b_id, "admin"), (403, "42501"))
    check("no login cannot call it", set_role(None, a_id, "admin")[0] in (401, 403), True)
    check("admin promotes alice (204)", set_role(adm_tok, a_id, "admin")[0], 204)
    check("  ...alice is now admin", role_of(a_id), "admin")
    check("invalid role name is rejected (400)", set_role(adm_tok, b_id, "superadmin")[0], 400)
    check("unknown user is rejected (22023)", set_role(adm_tok, str(uuid.uuid4()), "admin"), (400, "22023"))

    st, d = call("POST", "/rest/v1/rpc/admin_list_users", adm_tok, {})
    mine = sorted((u["email"], u["role"]) for u in d if RUN in u["email"]) if st == 200 else d
    check("admin lists this run's users with roles", (st, mine),
          (200, sorted([(EMAIL.format("alice"), "admin"), (EMAIL.format("bob"), "user"),
                        (EMAIL.format("admin"), "admin")])))
    st, d = call("POST", "/rest/v1/rpc/admin_list_users", b_tok, {})
    check("user cannot list users (42501)", (st, code(d)), (403, "42501"))
    st, d = call("POST", "/rest/v1/rpc/admin_list_users", None, {})
    check("no login cannot list users", st in (401, 403), True)

    # Last-admin rule: make this run's two admins the ONLY admins, then demote down to one.
    saved = sql("select coalesce(string_agg(id::text, ','), '') from public.profiles where role = 'admin' "
                f"and id not in ('{a_id}', '{adm_id}')")
    if saved:
        sql(f"update public.profiles set role = 'user' where id in ('{saved.replace(',', chr(39) + ',' + chr(39))}')")
    try:
        check("admin demotes alice while another admin remains (204)", set_role(adm_tok, a_id, "user")[0], 204)
        check("the last admin cannot demote himself (P0001)", set_role(adm_tok, adm_id, "user"), (400, "P0001"))
        check("  ...he is still admin", role_of(adm_id), "admin")
    finally:
        if saved:  # give back admin to anyone who had it before the test
            sql(f"update public.profiles set role = 'admin' where id in ('{saved.replace(',', chr(39) + ',' + chr(39))}')")

def guest_tests(alice):
    print("\nguest limits (use_guest_problem)")
    (g_tok, g_id), (g2_tok, g2_id) = sign_in_guest(), sign_in_guest()

    st, d = call("GET", "/auth/v1/user", g_tok)
    check("a guest's session says is_anonymous (server.py relies on it)",
          (st, field(d, "is_anonymous")), (200, True))

    def use(user_id, per_guest=3, daily=1_000_000, **who):
        st, d = call("POST", "/rest/v1/rpc/use_guest_problem",
                     body={"p_user": user_id, "p_per_guest": per_guest, "p_daily": daily}, **who)
        if st == 200 and field(d, "status") == "ok":
            GUEST_DAILY_ADDED[0] += 1
        return st, d

    # Per-guest limit, through the server's key.
    got = []
    for _ in range(4):
        st, d = use(g_id, **SERVER)
        got.append((st, field(d, "status"), field(d, "remaining")))
    check("server: a guest gets 3 problems, then guest_limit", got,
          [(200, "ok", 2), (200, "ok", 1), (200, "ok", 0), (200, "guest_limit", 0)])
    check("  ...the count is stored", sql(f"select used from public.guest_usage where user_id = '{g_id}'"), "3")

    # Daily cap: set it to "one more than today's total", so the second call hits it.
    today = "(now() at time zone 'utc')::date"
    total = int(sql(f"select coalesce((select used from public.guest_daily_usage where day = {today}), 0)") or 0)
    first, second = use(g2_id, daily=total + 1, **SERVER), use(g2_id, daily=total + 1, **SERVER)
    check("server: the daily cap stops a guest who still has problems left",
          (field(first[1], "status"), field(second[1], "status"), field(second[1], "remaining")),
          ("ok", "daily_limit", 2))

    # A real account is never charged.
    st, d = use(alice[1], **SERVER)
    check("server: a real (non-guest) user is never counted", (st, field(d, "status")), (200, "not_guest"))
    check("  ...no usage row was made for them",
          sql(f"select count(*) from public.guest_usage where user_id = '{alice[1]}'"), "0")

    # Browsers can't run the function.
    before = sql(f"select used from public.guest_usage where user_id = '{g2_id}'")
    st, d = use(g2_id, token=g2_tok)
    check("a guest cannot call use_guest_problem from the browser (42501)",
          (st in (401, 403), code(d)), (True, "42501"))
    st, d = use(g2_id)
    check("no login cannot call use_guest_problem (42501)", (st in (401, 403), code(d)), (True, "42501"))
    check("  ...those calls counted nothing",
          sql(f"select used from public.guest_usage where user_id = '{g2_id}'"), before)

    # Browsers can't read or change the counters.
    for table in ("guest_usage", "guest_daily_usage"):
        st, d = call("GET", f"/rest/v1/{table}?select=*", g_tok)
        check(f"a guest reads nothing from {table}", reads_nothing(st, d), True)
        st, d = call("GET", f"/rest/v1/{table}?select=*")
        check(f"no login reads nothing from {table}", reads_nothing(st, d), True)
    st, d = call("POST", "/rest/v1/guest_usage", g2_tok, {"user_id": g2_id, "used": 0})
    check("a guest cannot add usage rows (42501)", (st in (401, 403), code(d)), (True, "42501"))
    st, d = call("PATCH", f"/rest/v1/guest_usage?user_id=eq.{g_id}", g_tok, {"used": 0},
                 prefer="return=representation")
    check("a guest resetting their own count changes nothing",
          (st, d) == (200, []) or (st in (401, 403) and code(d) == "42501"), True)
    check("  ...the count is still 3", sql(f"select used from public.guest_usage where user_id = '{g_id}'"), "3")

    # Cleanup of old guest relies on this.
    sql(f"delete from auth.users where id = '{g_id}'")
    check("deleting a guest deletes their usage row",
          sql(f"select count(*) from public.guest_usage where user_id = '{g_id}'"), "0")

def feedback_tests(alice, admin):
    print("\nanswer feedback (submit_answer_feedback)")
    (a_tok, a_id), (adm_tok, _) = alice, admin
    g_tok, g_id = sign_in_guest()
    card = FEEDBACK_CARD                    # tags this run's rows, for the clean-up below

    def send(tok, helpful=True, reason=None, verification="verified", mode="solve", card_id=card):
        return call("POST", "/rest/v1/rpc/submit_answer_feedback", tok,
                    {"p_helpful": helpful, "p_reason": reason, "p_verification": verification,
                     "p_mode": mode, "p_card_id": card_id})

    check("a signed-in user sends 'helpful'", send(a_tok)[0] in (200, 204), True)
    check("a signed-in user sends 'not helpful' with a reason",
          send(a_tok, False, "misread_problem", "needs_review", "tutor")[0] in (200, 204), True)
    check("a guest can send feedback", send(g_tok, verification="unverified")[0] in (200, 204), True)
    st, d = send(None)
    check("no login cannot send feedback (42501)", (st in (401, 403), code(d)), (True, "42501"))

    bad = {"a reason with 'helpful'": dict(helpful=True, reason="wrong_answer"),
           "an unknown reason": dict(helpful=False, reason="bad_vibes"),
           "an unknown label": dict(verification="correct"),
           "grade mode": dict(mode="grade"),
           "a 101-character card id": dict(card_id="x" * 101)}
    for label, kw in bad.items():
        st, d = send(a_tok, **kw)
        check(f"refused: {label} (22023)", (st, code(d)), (400, "22023"))

    rows = f"/rest/v1/answer_feedback?select=helpful,reason,verification,mode,created_at&card_id=eq.{card}"
    st, d = call("GET", rows, adm_tok)
    check("an admin reads this run's 3 rows", (st, len(d) if isinstance(d, list) else d), (200, 3))
    check("  ...every row's time is a whole hour",
          all(r["created_at"].endswith(":00:00+00:00") for r in d) if st == 200 else d, True)
    check("  ...and no row has a user column", sql(
        "select count(*) from information_schema.columns where table_schema = 'public' "
        "and table_name = 'answer_feedback' and column_name like '%user%'"), "0")
    check("a non-admin reads nothing", reads_nothing(*call("GET", rows, a_tok)), True)
    check("no login reads nothing", reads_nothing(*call("GET", rows)), True)

    st, d = call("POST", "/rest/v1/answer_feedback", a_tok,
                 {"helpful": True, "verification": "verified", "mode": "solve", "card_id": card})
    check("a user cannot insert rows directly (42501)", (st in (401, 403), code(d)), (True, "42501"))
    st, d = call("DELETE", f"/rest/v1/answer_feedback?card_id=eq.{card}", adm_tok, prefer="return=representation")
    check("an admin cannot delete feedback",
          (st, d) == (200, []) or (st in (401, 403) and code(d) == "42501"), True)
    for tok, who in ((a_tok, "a user"), (None, "no login")):
        check(f"{who} reads nothing from answer_feedback_usage",
              reads_nothing(*call("GET", "/rest/v1/answer_feedback_usage?select=*", tok)), True)

    # Daily cap: put alice one click under it, then two more clicks.
    sql(f"update public.answer_feedback_usage set used = 99 where user_id = '{a_id}'")
    last, over = send(a_tok), send(a_tok)
    check("the 100th click of the day is accepted", last[0] in (200, 204), True)
    check("the 101st is refused with feedback_limit",
          (over[0], field(over[1], "message")), (400, "feedback_limit"))
    check("  ...and isn't counted", sql(f"select used from public.answer_feedback_usage where user_id = '{a_id}'"), "100")
    sql(f"update public.answer_feedback_usage set day = day - 1 where user_id = '{a_id}'")
    check("the cap starts over the next day", send(a_tok)[0] in (200, 204), True)

    sql(f"delete from auth.users where id = '{g_id}'")
    check("deleting an account deletes its usage row",
          sql(f"select count(*) from public.answer_feedback_usage where user_id = '{g_id}'"), "0")

# ---------------------------------------------------------------- main

if __name__ == "__main__":
    print(f"RLS tests against {URL} (run {RUN})")
    try:
        alice, bob, admin = sign_up("alice"), sign_up("bob"), sign_up("admin")
        sql(f"update public.profiles set role = 'admin' where id = '{admin[1]}'")   # operator bootstrap
        profiles_tests(alice, bob)
        topics_tests(alice)
        problems_log_tests(alice, admin)
        tagging_tests()
        admin_edit_tests(alice, admin)
        dashboard_tests(alice, admin)
        backfill_tests()
        similar_tests(alice, admin)
        most_asked_by_meaning_tests(alice, admin)
        trend_tests(alice, admin)
        alert_tests(alice, admin)
        retention_tests(alice, admin)
        redaction_end_to_end()
        digest_tests(alice, admin)
        privilege_tests()
        role_tests(alice, bob, admin)
        guest_tests(alice)
        feedback_tests(alice, admin)
    finally:
        if GUESTS:
            ids = ",".join(f"'{g}'" for g in GUESTS)
            sql(f"delete from auth.users where id in ({ids})")           # cascades to guest_usage
        if GUEST_DAILY_ADDED[0]:
            sql(f"update public.guest_daily_usage set used = greatest(used - {GUEST_DAILY_ADDED[0]}, 0) "
                "where day = (now() at time zone 'utc')::date")          # give back today's total
        sql(f"delete from public.problems_log where problem_text like '{TEXT_TAG}%'")
        sql(f"delete from public.answer_feedback where card_id = '{FEEDBACK_CARD}'")
        sql("delete from public.admin_alerts where window_end < '2026-07-01'")      # alert tests use Apr-Jun
        sql(f"delete from auth.users where email like 'rlstest-%-{RUN}@test.dev'")    # cascades to profiles
        print("\ncleaned up this run's users and rows")

    print()
    if failures:
        print(f"FAILED: {len(failures)} -> {failures}")
        sys.exit(1)
    print("All RLS tests passed.")
