"""
DIFFICULTY AUDIT -- how hard are the UGPhysics problems compared with the golden set?

Stage 1 of UGPHYSICS_MASTER_PROMPT.md. No model calls, no network, no cost.

For every UGPhysics row (and every golden-set row) it measures:
  - answer kind      numeric / symbolic / mixed / non_scorable
  - input kind       does the problem give real numbers with units?
  - true numerical   numbers in the problem AND a number in the answer
  - data problems    needs a figure / sub-part fragment / numeric answer from no given numbers
  - step depth       '=' steps and displayed equations in the reference solution,
                     and how many distinct physics laws the solution names
  - math needed      calculus, vectors, graduate-only methods
  - length           problem and solution words
and then the "reach" funnel: which rows a deterministic engine can realistically answer.

Every rule here is a text heuristic on the dataset's own fields. The numbers are
reproducible and good for planning, not exact truth: spot-check them before quoting.

Usage (from physics-engine/):
    python eval/difficulty_audit.py
    python eval/difficulty_audit.py --md DIFFICULTY.md --rows eval/difficulty_rows.csv

Data: eval/ugphysics_ClassicalMechanics.csv, eval/ugphysics_ClassicalElectromagnetism.csv
(gitignored; UGPhysics is CC-BY-NC-SA-4.0). The --rows output holds problem IDs and
flags only, never problem text, so it is safe to commit if wanted.
"""
import argparse
import csv
import json
import os
import re
import sys
from collections import Counter, OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import pandas as pd  # noqa: E402

from answer_match import strip_boxed, split_answers, to_number  # noqa: E402

SUBJECTS = ["ClassicalMechanics", "ClassicalElectromagnetism"]
SCORABLE_TYPES = {"NV", "EX", "EQ"}
NON_SCORABLE_TYPES = {"TF", "MC", "IN", "OT"}

# A number followed by a unit, e.g. "4 kg", "25\,\mathrm{m/s}", "30^\circ", "3.0 \times 10^5 Pa".
_UNIT_WORDS = (r"(?:kg|g|mg|m|cm|mm|km|nm|s|ms|min|h|N|J|kJ|eV|MeV|W|kW|V|kV|mV|A|mA|C|"
               r"\\mu\s*C|nC|T|mT|G|Hz|kHz|MHz|Pa|atm|K|F|\\mu\s*F|pF|H|mH|Ω|\\Omega|ohm|rad|rpm|"
               r"L|mL|mol|%)")
_NUM_WITH_UNIT = re.compile(
    r"\d+(?:\.\d+)?(?:\s*\\times\s*10\^\{?-?\d+\}?)?"
    r"\s*(?:\\,|\\;|\\ |~)?\s*"
    r"(?:\\(?:mathrm|text|rm|mbox)\s*\{\s*" + _UNIT_WORDS + r"|" + _UNIT_WORDS + r"\b|\^\s*\{?\\circ|\\%)")

_FIGURE = re.compile(r"\bFig(?:ure)?\.?\s*\d|\bfigure\b|\bas shown\b|\bshown in\b|\bdiagram\b",
                     re.IGNORECASE)
_LATER_PART = re.compile(r"\((?:2|3|4|5|ii|iii|iv|b|c|d)\)")
_FIRST_PART = re.compile(r"\((?:1|i|a)\)")
_CALCULUS = re.compile(r"\\int|\\oint|\\frac\s*\{\s*\\?(?:mathrm\{)?d|\\dot|\\ddot|\\partial|"
                       r"\\nabla|\\sum|differential equation|\\lim\b")
# Integrals, partial derivatives, and differential equations: real calculus work. Dot notation
# (\dot r = 0) is often just a velocity name, so it counts above but not here.
_HEAVY_CALCULUS = re.compile(r"\\int|\\oint|\\partial|\\nabla|differential equation")
_VECTORS = re.compile(r"\\boldsymbol|\\vec\s*\{?|\\mathbf|\\hat\s*\{|\\times\s*\\(?:boldsymbol|vec|mathbf)")
_GRADUATE = OrderedDict([
    ("Lagrangian / Hamiltonian", r"Lagrang|Hamilton"),
    ("generalized coordinates", r"generali[sz]ed coordinate"),
    ("Euler angles / inertia tensor", r"Euler angle|inertia tensor|tensor of inertia"),
    ("special functions", r"Bessel|Legendre polynomial|Green'?s function|spherical harmonic"),
    ("variational methods", r"variational|calculus of variations|Euler.Lagrange"),
    ("Poisson bracket", r"Poisson bracket"),
])
# Physics laws a solution can name. One row "uses" a law if the solution mentions it.
_LAWS = OrderedDict([
    ("Newton's 2nd law", r"Newton'?s second law|F\s*=\s*m\s*a\b|\\sum\s*F"),
    ("momentum conservation", r"conservation of (?:linear )?momentum|momentum is conserved|momentum conservation"),
    ("energy conservation", r"conservation of (?:mechanical )?energy|energy is conserved|energy conservation|work.energy"),
    ("angular momentum", r"angular momentum"),
    ("torque / rotation", r"torque|moment of inertia|\\tau\s*=|I\s*\\alpha"),
    ("restitution", r"restitution"),
    ("friction", r"friction|\\mu\s*[mN]"),
    ("gravitation", r"gravitation|G\s*M\s*m|Kepler"),
    ("SHM / oscillation", r"simple harmonic|oscillat|\\omega\s*=\s*\\sqrt"),
    ("waves", r"wavelength|wave speed|standing wave|Doppler"),
    ("relative motion", r"relative velocity|reference frame|relative to the ground"),
    ("Coulomb / field", r"Coulomb|electric field|\\vec\{?E|E\s*=\s*\\frac\s*\{\s*(?:k|q|Q)"),
    ("Gauss's law", r"Gauss"),
    ("potential", r"electric potential|potential difference|\\varphi|\\phi\s*="),
    ("capacitance", r"capacit"),
    ("Ohm / Kirchhoff", r"Ohm|Kirchhoff|\bloop\b|\bjunction\b"),
    ("magnetic force / field", r"Lorentz force|magnetic field|Biot|Amp[eè]re"),
    ("induction", r"Faraday|induced (?:emf|current)|inductance|Lenz"),
    ("fluids", r"Bernoulli|buoyan|Archimedes|viscos|pressure"),
])
_LAWS_C = {k: re.compile(v, re.IGNORECASE) for k, v in _LAWS.items()}
_GRAD_C = {k: re.compile(v, re.IGNORECASE) for k, v in _GRADUATE.items()}


def _types(answer_type):
    return [t.strip().split()[0] for t in str(answer_type).split(",") if t.strip()]


def _clean_answer_token(t):
    """Make degree and percent answers readable as numbers (answer_match cannot read 29^{\\circ})."""
    t = re.sub(r"\^\s*\{?\s*\\circ\s*\}?", "", t)
    return t.replace("\\%", "").replace("%", "").strip()


def answer_kind(answer_type, answers):
    types = _types(answer_type)
    if not types or any(t in NON_SCORABLE_TYPES for t in types) or not set(types) <= SCORABLE_TYPES:
        return "non_scorable"
    toks = split_answers(strip_boxed(answers))
    nums = [to_number(_clean_answer_token(t)) for t in toks] if toks else []
    if nums and all(n is not None for n in nums):
        return "numeric"
    if nums and any(n is not None for n in nums):
        return "mixed"
    return "symbolic"


def words(s):
    return len(str(s).split()) if isinstance(s, str) else 0


def audit_row(problem, solution, answer_type, answers, topic):
    problem = str(problem) if isinstance(problem, str) else ""
    solution = str(solution) if isinstance(solution, str) else ""
    both = problem + "\n" + solution
    kind = answer_kind(answer_type, answers)
    numeric_input = bool(_NUM_WITH_UNIT.search(problem))
    laws = [k for k, rx in _LAWS_C.items() if rx.search(solution)]
    grad = [k for k, rx in _GRAD_C.items() if rx.search(both)]
    return {
        "answer_kind": kind,
        "nv_labeled": all(t == "NV" for t in _types(answer_type)) and bool(_types(answer_type)),
        "numeric_input": numeric_input,
        "true_numerical": numeric_input and kind == "numeric",
        "figure": bool(_FIGURE.search(both)),
        "fragment": bool(_LATER_PART.search(problem)) and not _FIRST_PART.search(problem),
        "numeric_answer_no_numbers": kind == "numeric" and not re.search(r"\d", problem),
        "eq_steps": solution.count("="),
        "display_eqs": len(re.findall(r"\$\$|\\\[|\\begin\{(?:align|equation|gather)", solution)) // 1,
        "n_laws": len(laws),
        "laws": ";".join(laws),
        "calculus": bool(_CALCULUS.search(solution)),
        "heavy_calculus": bool(_HEAVY_CALCULUS.search(solution)),
        "vectors": bool(_VECTORS.search(solution)),
        "graduate": ";".join(grad),
        "problem_words": words(problem),
        "solution_words": words(solution),
        "fluid": topic == "Fluid Mechanics",
    }


def load_ugphysics():
    frames = []
    for subject in SUBJECTS:
        path = os.path.join(HERE, f"ugphysics_{subject}.csv")
        if not os.path.exists(path):
            sys.exit(f"missing {path}\nRun eval/pull_ugphysics_subset.py first (needs network).")
        df = pd.read_csv(path)
        df["subject"] = subject
        frames.append(df)
    return pd.concat(frames, ignore_index=True)


def load_golden(path_arg):
    candidates = [path_arg] if path_arg else [
        os.path.join(HERE, "..", "golden_set", "golden_set_16.csv"),
        os.path.join(HERE, "golden_set_16.csv"),
    ]
    for p in candidates:
        if p and os.path.exists(p):
            return pd.read_csv(p)
    sys.exit("golden_set_16.csv not found; pass --golden <path>")


def build(golden_path=None):
    ug = load_ugphysics()
    rows = []
    for _, r in ug.iterrows():
        a = audit_row(r["problem"], r["solution"], r["answer_type"], r["answers"], r["topic"])
        a.update({"problem_id": f"{r['subject']}-{r['index']}", "subject": r["subject"],
                  "topic": r["topic"], "skill": r.get("level")})
        base = (a["answer_kind"] != "non_scorable" and not a["figure"] and not a["fragment"]
                and not a["fluid"])
        a["reach"] = base and not a["calculus"]              # strict: no calculus marker at all
        a["reach_loose"] = base and not a["heavy_calculus"]  # loose: dot/d-frac notation allowed
        rows.append(a)
    ugdf = pd.DataFrame(rows)

    golden = load_golden(golden_path)
    grows = []
    for _, r in golden.iterrows():
        problem = r["problem_text"]
        grows.append({
            "problem_id": r["problem_id"],
            "numeric_input": bool(_NUM_WITH_UNIT.search(str(problem))),
            "problem_words": words(problem),
            "n_laws": 1,   # by construction: each golden problem is solved by exactly one card
        })
    return ugdf, pd.DataFrame(grows)


def _pct(n, d):
    return f"{n} ({n / d:.0%})" if d else "0"


def summarize(ug, golden):
    out = OrderedDict()
    nv = ug[ug.nv_labeled]
    out["totals"] = {"ugphysics_rows": len(ug), "nv_labeled": int(len(nv)), "golden_rows": len(golden)}

    def block(df):
        n = len(df)
        return OrderedDict([
            ("rows", n),
            ("problem_words_median", float(df.problem_words.median()) if n else 0),
            ("solution_words_median", float(df.solution_words.median()) if n else 0),
            ("eq_steps_median", float(df.eq_steps.median()) if n else 0),
            ("laws_named_median", float(df.n_laws.median()) if n else 0),
            ("two_or_more_laws", int((df.n_laws >= 2).sum())),
            ("numeric_input", int(df.numeric_input.sum())),
            ("answer_numeric", int((df.answer_kind == "numeric").sum())),
            ("answer_symbolic", int((df.answer_kind == "symbolic").sum())),
            ("answer_mixed", int((df.answer_kind == "mixed").sum())),
            ("non_scorable", int((df.answer_kind == "non_scorable").sum())),
            ("true_numerical", int(df.true_numerical.sum())),
            ("figure", int(df.figure.sum())),
            ("fragment", int(df.fragment.sum())),
            ("numeric_answer_no_numbers", int(df.numeric_answer_no_numbers.sum())),
            ("calculus", int(df.calculus.sum())),
            ("vectors", int(df.vectors.sum())),
            ("graduate_marker", int((df.graduate != "").sum())),
        ])

    out["by_subject"] = OrderedDict((s, block(ug[ug.subject == s])) for s in SUBJECTS)
    out["by_subject"]["All UGPhysics"] = block(ug)
    out["nv_labeled_only"] = block(nv)
    out["golden"] = {
        "rows": len(golden),
        "problem_words_median": float(golden.problem_words.median()),
        "numeric_input": int(golden.numeric_input.sum()),
        "laws": 1,
    }

    scorable = ug[ug.answer_kind != "non_scorable"]
    s1 = scorable[~scorable.figure]
    s2 = s1[~s1.fragment]
    s3 = s2[~s2.fluid]
    s4 = s3[~s3.calculus]
    out["funnel"] = OrderedDict([
        ("All problems", len(ug)),
        ("Answer can be checked automatically (number / expression / equation)", len(scorable)),
        ("...and needs no figure", len(s1)),
        ("...and is not a sub-part fragment", len(s2)),
        ("...and is not Fluid Mechanics", len(s3)),
        ("...and is algebra only (no calculus) = 4-week reach", len(s4)),
        ("   of which the answer is a number", int((s4.answer_kind == "numeric").sum())),
        ("   of which true numericals (numbers in, number out)", int(s4.true_numerical.sum())),
        ("Loose reach (allows dot / d-fraction notation, still no integrals or ODEs)", int(ug.reach_loose.sum())),
        ("   loose: answer is a number", int((ug.reach_loose & (ug.answer_kind == "numeric")).sum())),
        ("   loose: true numericals", int((ug.reach_loose & ug.true_numerical).sum())),
    ])
    reach = ug[ug.reach]
    out["reach_by_topic"] = OrderedDict(
        (t, {"reach": int((reach.topic == t).sum()), "reach_numeric": int(((reach.topic == t) & (reach.answer_kind == "numeric")).sum()),
             "total": int((ug.topic == t).sum())})
        for t in ug.topic.value_counts().index)
    out["graduate_markers"] = dict(Counter(
        g for gs in ug.graduate for g in gs.split(";") if g))
    out["laws_most_common"] = dict(Counter(
        l for ls in ug.laws for l in ls.split(";") if l).most_common(12))
    out["skill_column"] = dict(ug.skill.fillna("(blank)").value_counts())
    return out


def to_markdown(s):
    L = []
    a = s["by_subject"]["All UGPhysics"]
    m = s["by_subject"]["ClassicalMechanics"]
    e = s["by_subject"]["ClassicalElectromagnetism"]
    g = s["golden"]
    nv = s["nv_labeled_only"]
    L += ["| Metric | Golden set | UGPhysics Mechanics | UGPhysics E&M | UGPhysics all |",
          "|---|---|---|---|---|",
          f"| Problems | {g['rows']} | {m['rows']} | {e['rows']} | {a['rows']} |",
          f"| Median problem length (words) | {g['problem_words_median']:.0f} | {m['problem_words_median']:.0f} | {e['problem_words_median']:.0f} | {a['problem_words_median']:.0f} |",
          f"| Median reference-solution length (words) | n/a | {m['solution_words_median']:.0f} | {e['solution_words_median']:.0f} | {a['solution_words_median']:.0f} |",
          f"| Median '=' steps in reference solution | n/a | {m['eq_steps_median']:.0f} | {e['eq_steps_median']:.0f} | {a['eq_steps_median']:.0f} |",
          f"| Gives real numbers with units | {g['numeric_input']}/{g['rows']} | {_pct(m['numeric_input'], m['rows'])} | {_pct(e['numeric_input'], e['rows'])} | {_pct(a['numeric_input'], a['rows'])} |",
          f"| Answer is a number | 16/16 | {_pct(m['answer_numeric'], m['rows'])} | {_pct(e['answer_numeric'], e['rows'])} | {_pct(a['answer_numeric'], a['rows'])} |",
          f"| Answer is a formula | 0 | {_pct(m['answer_symbolic'], m['rows'])} | {_pct(e['answer_symbolic'], e['rows'])} | {_pct(a['answer_symbolic'], a['rows'])} |",
          f"| True numericals (numbers in, number out) | 16/16 | {_pct(m['true_numerical'], m['rows'])} | {_pct(e['true_numerical'], e['rows'])} | {_pct(a['true_numerical'], a['rows'])} |",
          f"| Needs a figure that is not in the data | 0 | {m['figure']} | {e['figure']} | {a['figure']} |",
          f"| Sub-part fragment (part 2 without part 1) | 0 | {m['fragment']} | {e['fragment']} | {a['fragment']} |",
          f"| Uses calculus in the reference solution | 0 | {_pct(m['calculus'], m['rows'])} | {_pct(e['calculus'], e['rows'])} | {_pct(a['calculus'], a['rows'])} |",
          f"| Graduate-only method mentioned | 0 | {m['graduate_marker']} | {e['graduate_marker']} | {a['graduate_marker']} |",
          ""]
    L += ["**Rows labeled numerical (NV) are often not numbers:** "
          f"of {nv['rows']} NV-labeled rows, {nv['answer_numeric']} have a number as the answer, "
          f"{nv['answer_symbolic']} have a formula, {nv['answer_mixed']} are mixed; "
          f"only {nv['true_numerical']} give numbers in the problem and expect a number back.", ""]
    L += ["| Funnel | Problems |", "|---|---|"]
    L += [f"| {k} | {v} |" for k, v in s["funnel"].items()]
    L += ["", "| Topic | In reach | In reach, numeric answer | Total |", "|---|---|---|---|"]
    L += [f"| {t} | {v['reach']} | {v['reach_numeric']} | {v['total']} |" for t, v in s["reach_by_topic"].items()]
    L += ["", "Graduate-only markers found: " + (", ".join(f"{k} ({v})" for k, v in s["graduate_markers"].items()) or "none")]
    L += ["", "Laws named in reference solutions (weak signal: most solutions write equations "
          "without naming the law, so this undercounts): " +
          ", ".join(f"{k} ({v})" for k, v in s["laws_most_common"].items())]
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--golden", help="path to golden_set_16.csv (default: golden_set/ or eval/)")
    ap.add_argument("--md", help="also write the markdown tables to this file")
    ap.add_argument("--rows", help="also write one line of flags per problem (IDs only) to this CSV")
    ap.add_argument("--json", help="also write the summary as JSON to this file")
    args = ap.parse_args()

    ug, golden = build(args.golden)
    summary = summarize(ug, golden)
    md = to_markdown(summary)
    print(md)
    if args.md:
        with open(args.md, "w", encoding="utf-8") as f:
            f.write(md + "\n")
    if args.rows:
        cols = ["problem_id", "subject", "topic", "skill", "answer_kind", "nv_labeled", "numeric_input",
                "true_numerical", "figure", "fragment", "numeric_answer_no_numbers", "eq_steps",
                "n_laws", "laws", "calculus", "heavy_calculus", "vectors", "graduate", "fluid",
                "reach", "reach_loose",
                "problem_words", "solution_words"]
        ug[cols].to_csv(args.rows, index=False, quoting=csv.QUOTE_MINIMAL, encoding="utf-8")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2, default=int)


if __name__ == "__main__":
    main()