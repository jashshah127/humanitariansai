"""
UGPhysics regression set: undergraduate problems the engine now solves, checked the same
way as the 16 golden-set problems (eval/demo.py), on every CI run.

Two tiers, kept apart on purpose:
  - golden set (demo.py): 16 introductory problems, written for this project.
  - this file: real UGPhysics problems (undergraduate level), harder than the golden set.

Each case is checked twice:
  1. the engine's answer must match the stored answer exactly as golden-set answers are
     matched (within 0.1%), so any later change that alters it is caught;
  2. the stored answer must match the benchmark's published answer (converted to SI) within
     the benchmark tolerance (2%), so the stored answer is not just the engine agreeing
     with itself.

IMPORTANT -- what this set is NOT:
  Every problem here was looked at or used to build a card, so they are all in the DEV split
  (eval/split_dev.txt). This set protects what already works. It is never evidence of
  accuracy; only the held-out TEST split is.

The knowns are written by hand from the problem (SI units), like demo.py, so the check needs
no model call and gives the same result every time. Problem text is NOT copied here, because
UGPhysics is CC-BY-NC-SA-4.0 and its files stay out of the repository; each case has a short
summary in our own words and its benchmark ID.

Run (from physics-engine/):
    python eval/demo_ugphysics.py
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "engine"))

from pipeline import solve_physics_problem  # noqa: E402

K_E = 8987551786.1708   # 1/(4 pi eps0), the value the parser injects
TIER = "UGPhysics (undergraduate)"

CASES = [
    dict(pid="ClassicalMechanics-1536", topic="Mechanics",
         summary="Child on a rotating disk: largest radius before sliding "
                 "(mu = 0.4, omega = 2 rad/s, m = 50 kg).",
         card="MECH-CIRC-FRICTION",
         knowns=dict(m=50, mu=0.4, omega=2.0, g=9.8), unknowns=["r"],
         expected=dict(r=0.98),
         benchmark=dict(r=0.98), benchmark_unit="m"),
    dict(pid="ClassicalMechanics-1544", topic="Mechanics",
         summary="Wave y = 0.2 sin[pi(0.5x - 30t)] in cm: wavelength.",
         card="WAVE-FROM-EQUATION",
         knowns=dict(A_amp=0.002, k_wave=0.5 * math.pi / 0.01), unknowns=["lambda_"],
         expected=dict(lambda_=0.04),
         benchmark=dict(lambda_=0.04), benchmark_unit="4 cm"),
    dict(pid="ClassicalMechanics-1643", topic="Mechanics",
         summary="Same wave y = 0.2 sin[pi(0.5x - 30t)] in cm: frequency.",
         card="WAVE-FROM-EQUATION",
         knowns=dict(A_amp=0.002, k_wave=0.5 * math.pi / 0.01, omega=30 * math.pi),
         unknowns=["f"],
         expected=dict(f=15.0),
         benchmark=dict(f=15.0), benchmark_unit="Hz"),
    dict(pid="ClassicalMechanics-1561", topic="Mechanics",
         summary="Vibration x = 0.4 sin(wt) + 0.3 cos(wt): amplitude.",
         card="SHM-AMPLITUDE-COMBINE",
         knowns=dict(coef_sin=0.4, coef_cos=0.3), unknowns=["A_amp"],
         expected=dict(A_amp=0.5),
         benchmark=dict(A_amp=0.5), benchmark_unit="(same unit as the coefficients)"),
    dict(pid="ClassicalElectromagnetism-11", topic="E&M",
         summary="Point charge 2 uC at 10 cm from a grounded conducting plane: force.",
         card="EM-ELEC-IMAGE-PLANE",
         knowns=dict(k_e=K_E, q_abs=2e-6, d_plane=0.10), unknowns=["F"],
         expected=dict(F=0.8988),
         benchmark=dict(F=0.9), benchmark_unit="N (book uses k = 9e9)"),
]


def check_case(c):
    """Returns (ok, detail)."""
    result = solve_physics_problem(c["pid"], c["summary"], dict(c["knowns"]), c["unknowns"],
                                   topic_hint=c["topic"])
    if result["route"] != "deterministic_script" or result["status"] != "solved":
        return False, f"not solved and verified: route={result['route']} status={result['status']}"
    matched = (result.get("retrieve") or {}).get("matched")
    if matched != c["card"]:
        return False, f"solved by {matched}, expected {c['card']}"
    fa = result["final_answer"]
    problems = []
    for key, exp in c["expected"].items():
        got = fa.get(key)
        if not isinstance(got, (int, float)) or abs(got - exp) > max(1e-3, abs(exp) * 1e-3):
            problems.append(f"{key}: got {got}, stored {exp}")
        bench = c["benchmark"][key]
        if abs(exp - bench) > 0.02 * abs(bench):
            problems.append(f"{key}: stored {exp} is not within 2% of the benchmark {bench}")
    return (not problems), ("matches stored answer and benchmark" if not problems
                            else "; ".join(problems))


def main():
    print(f"Tier: {TIER} -- regression only, all cases are in the DEV split")
    print(f"{'Problem':<30} {'Card':<22} {'Match?':<7} Details")
    print("-" * 100)
    n_pass = 0
    for c in CASES:
        ok, detail = check_case(c)
        n_pass += ok
        print(f"{c['pid']:<30} {c['card']:<22} {'YES' if ok else 'NO':<7} {detail}")
    print("-" * 100)
    print(f"{n_pass}/{len(CASES)} UGPhysics regression problems solved and verified.")
    return n_pass == len(CASES)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)