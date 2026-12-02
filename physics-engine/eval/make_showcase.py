"""
Regenerate the landing page's showcase examples from the engine. 0 model calls.

The landing page shows three real engine results (frontend/src/pages/showcase.ts). They are
produced here with the parse FIXED by hand, the same way eval/demo.py works: the reading
step is written out, and everything after it -- formula choice, solving, checking, badge,
hints -- is the engine's own output. So the examples are reproducible and never depend on
which model happened to read the problem.

Run after any engine change that could alter these results, and copy changed values into
frontend/src/pages/showcase.ts (numbers there are rounded for display):

    python eval/make_showcase.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "engine"))

from physics_mode import PhysicsEngineMode  # noqa: E402

EXAMPLES = {
    # Golden set EM-006, solve render -> Verified with an answer.
    "proton": dict(
        render="solve", topic="E&M", unknowns=["r", "T"],
        query="A proton at 2e6 m/s enters a 0.5 T field perpendicular to its velocity. "
              "Find the radius and period of its circular path.",
        knowns={"v": {"value": 2e6, "source": "A proton at 2e6 m/s"},
                "B": {"value": 0.5, "source": "a 0.5 T field"}},
    ),
    # Golden set MECH-004, tutor render -> Verified, hints instead of the answer.
    "incline": dict(
        render="tutor", topic="Mechanics", unknowns=["a", "v"],
        query="A block slides down a 30 degree incline with kinetic friction coefficient 0.2. "
              "Starting from rest, find the acceleration and the speed after sliding 4 m.",
        knowns={"theta_deg": {"value": 30, "source": "a 30 degree incline"},
                "mu": {"value": 0.2, "source": "kinetic friction coefficient 0.2"},
                "v0": {"value": 0, "source": "Starting from rest"},
                "d": {"value": 4, "source": "sliding 4 m"}},
    ),
    # Outside the library (damped oscillation) -> Unverified, no answer.
    "out_of_scope": dict(
        render="solve", topic="Mechanics", unknowns=["damped_frequency"],
        query="A 0.5 kg mass on a spring with damping constant 1.2 kg/s. "
              "Find the damped frequency.",
        knowns={"m": {"value": 0.5, "source": "A 0.5 kg mass"},
                "c_damp": {"value": 1.2, "source": "damping constant 1.2 kg/s"}},
    ),
}


def response(ex):
    """The /solve response for one example, shaped exactly as server.py returns it."""
    parse = json.dumps({"topic_hint": ex["topic"], "knowns": ex["knowns"],
                        "unknowns": ex["unknowns"]})
    mode = PhysicsEngineMode(llm=lambda prompt: parse)
    d = mode.solve(ex["query"], session_id="showcase", render=ex["render"]).to_dict()
    d.pop("trace", None)          # server.py strips it too
    d["latency_ms"] = 0           # not meaningful for a fixed parse
    return d


if __name__ == "__main__":
    print(json.dumps({name: response(ex) for name, ex in EXAMPLES.items()},
                     indent=2, default=str))