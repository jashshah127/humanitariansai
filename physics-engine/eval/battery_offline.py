"""
Offline replay of the 23 physics battery cases (tests/battery/cases.json, P001-P023).

The live battery runs each question through the deployed app, where a language model
parses the text first. A live failure can come from that parse or from the engine, and
the live run can't tell which. This replay takes the model out: each case gets a
hand-written CORRECT parse (eval/battery_offline_parses.json), handed to the same
PhysicsEngineMode.solve() the /solve route calls, through a stub llm that returns the
fixture JSON. Everything after the model runs exactly as live: name normalization,
constant and named-object injection, grounding against the real question text,
retrieval, solve, verify, sanity checks and the badge.

So a failure here is the ENGINE's (or the glossary's), not the model's. A pass here does
not mean the live case passes: the live model still has to produce this parse.

    python3 eval/battery_offline.py          # table of the 23 cases
    python3 eval/battery_offline.py --alt    # also replay the alternative parses

No model calls, no network.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(ROOT, "engine"))

CASES_FILE = os.path.join(ROOT, "tests", "battery", "cases.json")
PARSES_FILE = os.path.join(HERE, "battery_offline_parses.json")

# Expected units in cases.json that are not plain SI: unit -> (SI unit, factor to SI).
# Anything else must be an SI unit that engine/units.py can read.
_PREFIXED = {
    "km": ("m", 1e3), "cm": ("m", 1e-2), "mm": ("m", 1e-3),
    "kOhm": ("ohm", 1e3), "mA": ("A", 1e-3), "uC": ("C", 1e-6), "uF": ("F", 1e-6),
    "ms": ("s", 1e-3), "kHz": ("Hz", 1e3), "kN": ("N", 1e3), "kJ": ("J", 1e3),
}

# Failure categories, in the order a fix would be looked for.
NO_CARD = "engine has no card"
NAMING = "variable naming mismatch"
AMBIGUOUS = "several cards answer (ambiguous)"
DOWNGRADED = "badge downgraded"
NOT_NUMBER = "engine value not a number"
WRONG = "engine wrong value"
MISSING = "value missing from answer"


def load():
    with open(CASES_FILE) as f:
        cases = [c for c in json.load(f)["cases"] if c["type"] == "physics"]
    with open(PARSES_FILE) as f:
        parses = json.load(f)["cases"]
    return cases, parses


def _to_si(value, unit):
    """(value in SI, SI unit string) for an expected value written in `unit`."""
    if unit in _PREFIXED:
        si, factor = _PREFIXED[unit]
        return value * factor, si
    return value, unit


def _same_dimension(unit_a, unit_b):
    from units import dimension_of
    a = {str(d) for d in dimension_of(unit_a)}
    b = {str(d) for d in dimension_of(unit_b)}
    return bool(a & b)


def _fixture_problems(case, fixture):
    """A fixture source that is not in the question text would make grounding fail for
    the fixture's sake, not the engine's. Report it instead of replaying."""
    bad = []
    for name, entry in fixture["parse"]["knowns"].items():
        src = entry.get("source", "") if isinstance(entry, dict) else ""
        if src and src not in case["question"]:
            bad.append(f"{name} source {src!r} is not in the question")
    return bad


def solve(question, parse):
    """Run one parse through the live solve path. Returns the response as the server
    sends it (json.dumps(default=str), trace dropped) plus the trace."""
    from physics_mode import PhysicsEngineMode
    reply = json.dumps(parse)
    resp = PhysicsEngineMode(llm=lambda prompt: reply).solve(question, "battery-offline",
                                                             render="solve")
    d = json.loads(json.dumps(resp.to_dict(), default=str))
    trace = d.pop("trace", None) or {}
    return d, trace


def _gap_detail(trace, d):
    """Why no card closed: the attempts the pipeline recorded."""
    plan = trace.get("plan") or {}
    attempts = plan.get("attempts") or []
    if attempts:
        return "; ".join(f"{a['card_id']}: {a['reason']}" for a in attempts)
    return plan.get("reason") or d.get("explanation", "")


def _unrecognized(question, parse):
    """Names the glossary could not place, as the live parse reports them."""
    from parse import parse_problem
    parsed = parse_problem(question, lambda prompt: json.dumps(parse))
    return parsed["normalization"]["unrecognized"]


def judge(case, fixture, parse=None):
    """One row: badge, values, pass/fail, and for a failure the category and reason."""
    parse = parse or fixture["parse"]
    d, trace = solve(case["question"], parse)
    exp = case["expected"]
    answer = d.get("answer") or {}
    keys = fixture.get("answer_keys", {})
    card_id = (trace.get("retrieve") or {}).get("matched")
    row = {"id": case["id"], "badge": d["verification"], "route": d["route"],
           "card": card_id, "values": {}, "problems": [], "category": None,
           "reason": ""}

    from formula_kb import ALL_CARDS
    card = next((c for c in ALL_CARDS if c.id == card_id), None)
    value_problems = []
    for e in exp["values"]:
        key = keys.get(e["symbol"], e["symbol"])
        want, want_unit = _to_si(e["value"], e["unit"])
        if key not in answer:
            value_problems.append((MISSING, f"{e['symbol']} (as {key}) not in the answer"))
            continue
        got = answer[key]
        row["values"][e["symbol"]] = got
        # Same rule as the live runner (frontend/scripts/run-physics.mjs): the value on
        # the wire must be a JSON number. The pipeline turns sympy results into str().
        if isinstance(got, bool) or not isinstance(got, (int, float)):
            value_problems.append((NOT_NUMBER, f"{key} = {got!r} is text on the wire, "
                                               "not a number"))
            continue
        if card is not None and key in card.output_units and not _same_dimension(
                card.output_units[key], want_unit):
            value_problems.append((WRONG, f"{key} is in {card.output_units[key]}, "
                                          f"expected {e['unit']}"))
            continue
        if abs(got - want) > e["relative_tolerance"] * abs(want):
            value_problems.append((WRONG, f"{key} = {got:.6g}, expected {want:.6g} "
                                          f"+/- {e['relative_tolerance'] * 100:g}%"))

    badge_ok = row["badge"] == exp["badge"].lower()
    row["passed"] = badge_ok and not value_problems
    if row["passed"]:
        return row

    if d["route"] == "no_deterministic_path":
        unrec = _unrecognized(case["question"], parse)
        if unrec:
            row["category"] = NAMING
            row["reason"] = f"glossary does not place {unrec}"
        else:
            row["category"] = NO_CARD
            row["reason"] = _gap_detail(trace, d)
    elif d["route"] == "ambiguous_multiple_deterministic_paths":
        row["category"] = AMBIGUOUS
        row["reason"] = ", ".join((trace.get("retrieve") or {}).get("multiple_matched") or [])
    elif d["route"] == "parse_failed":
        row["category"] = NAMING
        row["reason"] = d.get("explanation", "")
    elif not badge_ok:
        row["category"] = DOWNGRADED
        why = d.get("explanation", "")
        marker = "Not marked verified because "
        row["reason"] = why.split(marker, 1)[1].rstrip(".") if marker in why else why
    else:
        row["category"] = value_problems[0][0]
        row["reason"] = "; ".join(p for _, p in value_problems)
    if value_problems and row["category"] != value_problems[0][0]:
        row["problems"] = [p for _, p in value_problems]
    return row


def run(alternatives=False):
    """Replay every P case. Returns (rows, alt_rows, fixture_errors)."""
    cases, parses = load()
    rows, alt_rows, errors = [], [], []
    for case in cases:
        fixture = parses.get(case["id"])
        if fixture is None:
            errors.append(f"{case['id']}: no fixture")
            continue
        bad = _fixture_problems(case, fixture)
        if bad:
            errors.append(f"{case['id']}: " + "; ".join(bad))
            continue
        rows.append(judge(case, fixture))
        if alternatives:
            for i, alt in enumerate(fixture.get("alternatives", []), 1):
                r = judge(case, fixture, alt["parse"])
                r["id"] = f"{case['id']}.alt{i}"
                r["why"] = alt["why"]
                alt_rows.append(r)
    return rows, alt_rows, errors


def _fmt_values(values):
    out = []
    for k, v in values.items():
        out.append(f"{k}={v:.5g}" if isinstance(v, (int, float)) else f"{k}={v!r}")
    return ", ".join(out) or "-"


def print_table(rows, title):
    print(title)
    print(f"  {'case':<9} {'badge':<13} {'result':<6} values")
    for r in rows:
        print(f"  {r['id']:<9} {r['badge']:<13} {'PASS' if r['passed'] else 'FAIL':<6} "
              f"{_fmt_values(r['values'])}")
        if not r["passed"]:
            print(f"  {'':<9} -> {r['category']}: {r['reason']}")
            for p in r["problems"]:
                print(f"  {'':<9}    also: {p}")
        if r.get("why"):
            print(f"  {'':<9}    (alternative: {r['why']})")


def main():
    alternatives = "--alt" in sys.argv
    rows, alt_rows, errors = run(alternatives)
    if errors:
        print("Fixture errors (fix the fixture, not the engine):")
        for e in errors:
            print("  " + e)
    print_table(rows, "Physics battery, offline replay with correct parses (engine side only)")
    passed = [r["id"] for r in rows if r["passed"]]
    failed = [r["id"] for r in rows if not r["passed"]]
    print(f"\n{len(passed)}/{len(rows)} pass offline. Failing: {', '.join(failed) or 'none'}")
    if alternatives:
        print()
        print_table(alt_rows, "Alternative parses (information only, not counted)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
