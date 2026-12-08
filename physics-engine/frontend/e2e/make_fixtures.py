"""
Writes the saved API replies that the mocked E2E tests return (frontend/e2e/fixtures/).

They come from the REAL engine, run with the canned parses in canned_parses.json, so the
mocked tests always see what server.py would actually send. Re-run this whenever the
engine's reply shape changes, then commit the JSON files:

    python frontend/e2e/make_fixtures.py        (run from physics-engine/)
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))       # physics-engine/
FIXTURES = os.path.join(HERE, "fixtures")
CANNED = os.path.join(FIXTURES, "canned_parses.json")

# server.py reads this when it is imported, so set it first.
os.environ["E2E_FAKE_PARSE"] = CANNED
os.environ.pop("RENDER", None)
# Never write these runs into a real problem log.
for key in ("SUPABASE_URL", "SUPABASE_SECRET_KEY", "SUPABASE_PUBLISHABLE_KEY"):
    os.environ.pop(key, None)
sys.path.insert(0, ROOT)
import server  # noqa: E402

KINEMATICS = ("A car starts from rest and accelerates uniformly at 2.5 m/s^2 for 12 s. "
              "Find (a) the car's final speed and (b) the distance it travels during this time.")
ATWOOD = ("Two blocks of mass 4 kg and 6 kg are connected by a string over a frictionless "
          "pulley (Atwood machine). Find the acceleration and the tension.")
OUT_OF_SCOPE = "A 0.2 kg ice cube melts. Using the latent heat of the ice cube, find the heat absorbed."


def write(name, data):
    path = os.path.join(FIXTURES, name)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=2, sort_keys=True, default=str)
        f.write("\n")
    print("wrote", os.path.relpath(path, ROOT))


def solve(query, render):
    return server.api_solve({"query": query, "session_id": "e2e", "render": render})


def main():
    write("problems.json", {"kinematics": KINEMATICS, "atwood": ATWOOD, "outOfScope": OUT_OF_SCOPE})
    write("solve_verified.json", solve(KINEMATICS, "solve"))
    write("solve_unverified.json", solve(OUT_OF_SCOPE, "solve"))
    write("tutor_verified.json", solve(ATWOOD, "tutor"))
    setup = server.api_parse({"query": ATWOOD})
    write("parse_atwood.json", setup)
    reference = server.api_solve({"query": ATWOOD, "session_id": "e2e", "render": "solve"})["answer"]
    write("grade_correct.json", server.api_grade(
        {"query": ATWOOD, "parsed": setup["parsed"], "student_answer": reference}))
    wrong = dict(reference, a=reference["a"] * 1.5)
    write("grade_wrong.json", server.api_grade(
        {"query": ATWOOD, "parsed": setup["parsed"], "student_answer": wrong}))


if __name__ == "__main__":
    main()