"""
Load test (plan week 9): the problem-logging pipeline and the admin functions at realistic volume.

    python3 eval/load_test.py                  # 10,000 rows, then 50,000
    python3 eval/load_test.py --rows 10000     # one size only

LOCAL SUPABASE ONLY (the same guard as rls_tests.py): it inserts tens of thousands of rows, and the real
AI provider is replaced by stand-ins with realistic delays, so no quota is spent. Everything it adds is
removed at the end.

Part 1, worker under a burst: N solves arrive at once (a class submitting together). The background
workers save each one, then tag and embed it; the stand-in AI takes ~0.3 s to tag and ~0.15 s to embed,
like the real calls. Measures how many are saved, dropped (save queue full) and deferred (saved untagged,
for backfill.py), and how long it takes to catch up. Results: docs/load-test.md.

Part 2, admin functions at volume: bulk-inserts rows with tags and embeddings, then times every admin
function through the real API as a signed-in admin.
"""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
import uuid
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "engine"))
CLI = ["npx", "--yes", "supabase@2.121.0"]
DB = "supabase_db_local-dev"
TAG = f"[load-test {uuid.uuid4().hex[:8]}]"


def local_settings():
    s = json.loads(subprocess.run(CLI + ["status", "-o", "json"], capture_output=True, text=True).stdout)
    if urlparse(s["API_URL"]).hostname not in ("127.0.0.1", "localhost"):
        sys.exit(f"Refusing to run: {s['API_URL']} is not a local Supabase.")
    return s["API_URL"], s["PUBLISHABLE_KEY"], s["SECRET_KEY"]


URL, PUBLISHABLE, SECRET = local_settings()


def sql(q):
    out = subprocess.run(["docker", "exec", "-i", DB, "psql", "-U", "postgres", "-tAc", q], capture_output=True, text=True)
    if out.returncode:
        sys.exit(out.stderr)
    return out.stdout.strip()


def admin_token():
    email = f"loadtest-{uuid.uuid4().hex[:8]}@test.dev"
    req = urllib.request.Request(URL + "/auth/v1/signup", method="POST",
                                 data=json.dumps({"email": email, "password": "local-only-Passw0rd!"}).encode(),
                                 headers={"apikey": PUBLISHABLE, "Content-Type": "application/json"})
    d = json.loads(urllib.request.urlopen(req).read())
    sql(f"update public.profiles set role = 'admin' where id = '{d['user']['id']}'")
    return d["access_token"], email


def rpc(token, fn, body):
    req = urllib.request.Request(f"{URL}/rest/v1/rpc/{fn}", method="POST", data=json.dumps(body).encode(),
                                 headers={"apikey": PUBLISHABLE, "Authorization": f"Bearer {token}",
                                          "Content-Type": "application/json"})
    t = time.perf_counter()
    with urllib.request.urlopen(req, timeout=120) as r:
        r.read()
    return (time.perf_counter() - t) * 1000


def part1_burst(n):
    from problem_log import ProblemLogger, SupabaseLogStore
    from embeddings import DIMENSIONS

    def tagger(prompt, schema):
        time.sleep(0.3)
        return json.dumps({"topic": "Mechanics", "subtopic": "Dynamics", "grade_level": "high_school",
                           "difficulty": "easy", "confidence": 0.9}), "stand-in"

    class Embedder:
        model = "stand-in"

        def __call__(self, text):
            time.sleep(0.15)
            return [0.0] * (DIMENSIONS - 1) + [1.0]

    logger = ProblemLogger(SupabaseLogStore(URL, SECRET), llm=tagger, embedder=Embedder())
    result = {"verification": "unverified", "trace": {"route": "no_deterministic_path"}}
    t0 = time.perf_counter()
    for i in range(n):
        logger.submit(f"{TAG} burst problem {i}: a block slides down a ramp", result)
    submit_ms = (time.perf_counter() - t0) * 1000
    logger.wait()
    total_s = time.perf_counter() - t0
    saved = int(sql(f"select count(*) from public.problems_log where problem_text like '{TAG} burst%'"))
    print(f"  {n} solves at once: submitting took {submit_ms:.1f} ms in total (the student never waits)")
    print(f"  saved {saved}, dropped {logger.dropped} (queue full), outcomes {logger.outcomes}; caught up in {total_s:.0f} s")
    return {"submitted": n, "saved": saved, "dropped": logger.dropped, "drain_s": round(total_s), "submit_ms": round(submit_ms, 1)}


def part2_functions(rows, token):
    # Bulk rows: tagged, verification mixed, spread over 60 days, random-ish embeddings.
    sql(f"""insert into public.problems_log (problem_text, verification, topic, subtopic, grade_level, difficulty,
              tag_source, embedding, embedding_model, created_at)
            select '{TAG} bulk ' || g, (array['verified','needs_review','unverified'])[1 + g % 3],
                   t.topic, t.subtopic, 'high_school', 'easy', 'llm',
                   ('[' || array_to_string(array(select (random() - 0.5)::real from generate_series(1, 768) where g > 0), ',') || ']')::extensions.vector,
                   'stand-in',
                   date_trunc('hour', now() - make_interval(hours => g % 1440))
            from generate_series(1, {rows}) g
            cross join lateral (select topic, subtopic from public.topics order by md5(g::text || topic || subtopic) limit 1) t""")
    some_id = sql(f"select id from public.problems_log where problem_text like '{TAG} bulk%' limit 1")
    day = {"p_from": time.strftime("%Y-%m-%dT00:00:00Z", time.gmtime(time.time() - 31 * 86400)),
           "p_to": time.strftime("%Y-%m-%dT00:00:00Z", time.gmtime(time.time() + 86400))}
    calls = [("dashboard_summary", day), ("dashboard_breakdown", {**day, "p_dimension": "topic"}),
             ("dashboard_most_asked", day), ("dashboard_trend", {**day, "p_bucket": "day"}),
             ("dashboard_export", day), ("similar_problems", {"p_id": some_id}),
             ("dashboard_most_asked_by_meaning", {**day, "p_max_rows": 1000})]
    out = {}
    for fn, body in calls:
        rpc(token, fn, body)                       # warm-up
        out[fn] = round(min(rpc(token, fn, body) for _ in range(3)))
        print(f"  {fn:34} {out[fn]:>6} ms")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, nargs="*", default=[10000, 50000])
    ap.add_argument("--burst", type=int, default=150)
    args = ap.parse_args()
    token, email = admin_token()
    report = {}
    try:
        print(f"Part 1: background worker under a burst ({args.burst} solves at once)")
        report["burst"] = part1_burst(args.burst)
        report["functions"] = {}
        for n in args.rows:
            sql(f"delete from public.problems_log where problem_text like '{TAG} bulk%'")
            print(f"\nPart 2: admin functions with {n:,} saved problems (last 30 days of 60)")
            report["functions"][n] = part2_functions(n, token)
    finally:
        sql(f"delete from public.problems_log where problem_text like '{TAG}%'")
        sql(f"delete from auth.users where email = '{email}'")
        print("\ncleaned up all load-test rows and the test admin")
    print("\nRESULT " + json.dumps(report))


if __name__ == "__main__":
    main()
