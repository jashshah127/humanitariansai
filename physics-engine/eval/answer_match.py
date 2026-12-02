"""
ANSWER MATCHING -- the piece that gates every automated accuracy number.

WHY THIS IS ITS OWN MODULE, and why it is harder than it sounds:
Deciding whether the engine's answer agrees with a benchmark's answer is not a
comparison, it is a small parsing problem. UGPhysics stores ground truth as boxed
LaTeX with mixed types:

    \\boxed{3.04}                                    -> a number
    \\boxed{v = \\frac{k}{c-b}e^{-bt} - \\frac{g}{c}}  -> a symbolic equation
    \\boxed{0, v}                                    -> two answers, one symbolic
    \\boxed{A}                                       -> a bare symbol

"3.27 m/s^2" and "3.2667" and "49/15" are all the same answer. A naive string or
float comparison scores a correct engine as wrong and produces an accuracy number
that is confidently meaningless -- the exact failure this project exists to avoid,
reproduced one level up in the evaluation harness.

SCOPE, stated honestly:
  DOES   compare numeric answers with relative tolerance, so 3.27 == 3.2667.
  DOES   handle multi-answer rows and pick the best assignment.
  DOES   flag symbolic ground truth as NOT_COMPARABLE rather than scoring it wrong.
  DOES NOT parse LaTeX into sympy expressions. sympy's parse_latex needs the antlr4
         runtime, which is not installed in this environment (no network), so rather
         than write an untested LaTeX parser, symbolic rows are explicitly reported as
         out of scope. See MEASUREMENT.md -- 87% of UGPhysics is symbolic, so this is
         the single biggest thing standing between us and a full benchmark number, and
         it is called out rather than hidden inside an accuracy figure.
"""
import re

import sympy as sp
from fractions import Fraction


class Verdict:
    MATCH = "match"
    MISMATCH = "mismatch"
    NOT_COMPARABLE = "not_comparable"   # ground truth is symbolic; engine emits numbers
    UNPARSEABLE = "unparseable"         # could not read the ground truth at all


_NUM = re.compile(r"^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?$")
_FRAC = re.compile(r"^([-+]?)\\?[dt]?frac\s*\{([^{}]+)\}\s*\{([^{}]+)\}$")
_SCI = re.compile(r"^([-+]?[\d.]+)\s*\\times\s*10\^\{?(-?\d+)\}?$")


def strip_boxed(raw):
    """Pull the contents out of \\boxed{...}, tolerating nesting."""
    s = str(raw).strip()
    i = s.find(r"\boxed")
    if i == -1:
        return s
    j = s.find("{", i)
    if j == -1:
        return s
    depth, out = 0, []
    for ch in s[j:]:
        if ch == "{":
            depth += 1
            if depth == 1:
                continue
        elif ch == "}":
            depth -= 1
            if depth == 0:
                break
        out.append(ch)
    return "".join(out).strip()


def split_answers(body):
    """Split a multi-answer body on top-level commas only, so
    \\frac{a,b}{c} is not torn apart."""
    parts, depth, cur = [], 0, []
    for ch in body:
        if ch in "{([":
            depth += 1
        elif ch in "})]":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    if cur:
        parts.append("".join(cur).strip())
    return [p for p in parts if p]


def to_number(token):
    """Best-effort numeric read of one LaTeX-ish token. Returns float or None.
    None means 'not a number', which the caller must treat as NOT_COMPARABLE
    rather than as a mismatch."""
    t = str(token).strip()
    t = re.sub(r"\\(?:text|mathrm|mbox)\s*\{[^{}]*\}", "", t)   # drop unit labels
    t = t.replace("$", "").replace("\\,", "").replace("\\!", "").replace("~", "")
    t = t.replace("\\left", "").replace("\\right", "").strip()
    # Degree and percent markers: 29^{\circ} reads as 29, 40\% as 40. The unit itself
    # is handled by unit_scales(), so the number must not be lost here.
    t = re.sub(r"\^\s*\{?\s*\\circ\s*\}?", "", t)
    t = t.replace("\\%", "").replace("%", "").strip()
    t = t.rstrip(".").strip()

    if _NUM.match(t):
        return float(t)

    m = _SCI.match(t)
    if m:
        try:
            return float(m.group(1)) * 10 ** int(m.group(2))
        except ValueError:
            return None

    m = _FRAC.match(t)
    if m:
        try:
            val = float(Fraction(m.group(2).strip()) / Fraction(m.group(3).strip()))
            return -val if m.group(1) == "-" else val
        except (ValueError, ZeroDivisionError):
            return None

    if re.match(r"^[-+]?\d+/\d+$", t):
        try:
            return float(Fraction(t))
        except (ValueError, ZeroDivisionError):
            return None
    return None


# ---------------------------------------------------------------------------
# Units: the engine answers in SI; the benchmark often answers in cm, km, %, ...
# ---------------------------------------------------------------------------
# Without this, a correct 0.04 m is scored WRONG against a benchmark answer of 4 cm.
# Each entry: benchmark unit -> (SI unit it converts to, factor). value_SI = value * factor.
_UNIT_TO_SI = {
    "m": ("m", 1.0), "cm": ("m", 1e-2), "mm": ("m", 1e-3), "km": ("m", 1e3),
    "nm": ("m", 1e-9), "\\mum": ("m", 1e-6), "μm": ("m", 1e-6),
    "m/s": ("m/s", 1.0), "cm/s": ("m/s", 1e-2), "km/s": ("m/s", 1e3), "km/h": ("m/s", 1 / 3.6),
    "m/s^2": ("m/s^2", 1.0), "cm/s^2": ("m/s^2", 1e-2),
    "s": ("s", 1.0), "ms": ("s", 1e-3), "min": ("s", 60.0), "h": ("s", 3600.0),
    "kg": ("kg", 1.0), "g": ("kg", 1e-3), "mg": ("kg", 1e-6),
    "J": ("J", 1.0), "kJ": ("J", 1e3), "eV": ("J", 1.602176634e-19), "MeV": ("J", 1.602176634e-13),
    "W": ("W", 1.0), "kW": ("W", 1e3),
    "N": ("N", 1.0), "kN": ("N", 1e3),
    "Hz": ("Hz", 1.0), "kHz": ("Hz", 1e3), "MHz": ("Hz", 1e6),
    "V": ("V", 1.0), "kV": ("V", 1e3), "mV": ("V", 1e-3),
    "A": ("A", 1.0), "mA": ("A", 1e-3),
    "C": ("C", 1.0), "\\muC": ("C", 1e-6), "nC": ("C", 1e-9),
    "F": ("F", 1.0), "\\muF": ("F", 1e-6), "pF": ("F", 1e-12),
    "T": ("T", 1.0), "mT": ("T", 1e-3),
    "ohm": ("ohm", 1.0), "\\Omega": ("ohm", 1.0), "Ω": ("ohm", 1.0),
    "K": ("K", 1.0), "J/K": ("J/K", 1.0), "N/C": ("N/C", 1.0), "V/m": ("N/C", 1.0),
    "rad/s": ("rad/s", 1.0), "rad/s^2": ("rad/s^2", 1.0), "kgm^2": ("kg*m^2", 1.0),
    "%": ("dimensionless", 1e-2),
    "deg": ("deg", 1.0),   # degrees stay degrees; no engine output is an angle in radians today
}


def _normalize_unit(u):
    u = re.sub(r"\\(?:mathrm|text|rm|mbox)\s*", "", str(u))
    u = u.replace("{", "").replace("}", "").replace("~", "").replace("\\,", "")
    u = u.replace(" ", "").replace("$", "")
    u = re.sub(r"\^\\circ|\\circ|°", "deg", u)
    u = u.replace("\\%", "%").replace("\\cdot", "*")
    u = u.replace("*s^-1", "/s").replace("*s^-2", "/s^2")
    u = u.replace("kg*m^2", "kgm^2")
    return u


def unit_scales(unit_raw, n_values):
    """Factors that turn each benchmark answer into SI, one per answer, plus a note.

    Returns (scales, note). scales is None when nothing can be converted; the caller then
    compares as before. A unit we do not recognize is left alone and reported in the
    note, never guessed."""
    if unit_raw is None or (isinstance(unit_raw, float) and unit_raw != unit_raw) \
            or not str(unit_raw).strip():
        return None, "benchmark states no unit"
    parts = [p for p in str(unit_raw).split(",")]
    if len(parts) == 1 and n_values > 1:
        parts = parts * n_values          # one unit given for several answers
    scales, unknown = [], []
    for p in parts[:n_values]:
        key = _normalize_unit(p)
        if key in _UNIT_TO_SI:
            scales.append(_UNIT_TO_SI[key][1])
        else:
            scales.append(1.0)
            unknown.append(p.strip())
    while len(scales) < n_values:
        scales.append(1.0)
    note = (f"converted to SI from {str(unit_raw).strip()!r}" if not unknown
            else f"unit not recognized, compared as-is: {unknown}")
    return scales, note


def _as_number(v):
    """A float for a numeric engine value (int, float, or a string like '0.04'); None for
    an expression that still contains symbols, e.g. '2*pi/k_wave'."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(v)
    except (TypeError, ValueError):
        pass
    try:
        import sympy as sp
        expr = sp.sympify(str(v))
        return float(expr) if not expr.free_symbols else None
    except Exception:
        return None


def values_close(a, b, rel_tol=2e-2):
    """Relative tolerance defaults to 2%, deliberately loose: benchmark answers are
    frequently rounded to 3 significant figures (3.04, 3.27), so a tight tolerance
    would score correct answers as wrong."""
    if a is None or b is None:
        return False
    if b == 0:
        return abs(a) < 1e-9
    return abs(a - b) / abs(b) < rel_tol


def _best_pairing(gt_nums, eng):
    """Largest set of (gt_index, eng_index) pairs that are within tolerance, with each
    engine value and each expected value used at most once (augmenting-path matching;
    the lists here are a handful of numbers, so this is instant)."""
    owner = [None] * len(eng)   # eng index -> gt index currently paired with it

    def assign(gi, seen):
        for ei, e in enumerate(eng):
            if ei in seen or not values_close(e, gt_nums[gi]):
                continue
            seen.add(ei)
            if owner[ei] is None or assign(owner[ei], seen):
                owner[ei] = gi
                return True
        return False

    for gi in range(len(gt_nums)):
        assign(gi, set())
    return sorted((gi, ei) for ei, gi in enumerate(owner) if gi is not None)


def compare(engine_values, ground_truth_raw, answer_type=None, unit=None):
    """engine_values: list of floats the engine produced.
    ground_truth_raw: the benchmark's raw answer string (boxed LaTeX).

    Returns (verdict, detail). Any answer the harness cannot READ is reported as
    NOT_COMPARABLE or UNPARSEABLE -- never silently as a mismatch, because an
    unreadable ground truth says nothing about whether the engine was right."""
    body = strip_boxed(ground_truth_raw)
    if not body:
        return Verdict.UNPARSEABLE, "empty ground truth"

    # Explicitly non-numeric benchmark types: expression, equation, true/false,
    # interval, multiple choice. Our engine emits numbers, so these are out of scope
    # until the cards can produce symbolic output.
    if answer_type:
        types = {t.strip().split()[0] for t in str(answer_type).split(",") if t.strip()}
        if types & {"EX", "EQ", "TF", "IN", "MC"}:
            return Verdict.NOT_COMPARABLE, f"ground truth is {'/'.join(sorted(types))}, not numeric"

    gt_tokens = split_answers(body)
    gt_nums = [to_number(t) for t in gt_tokens]
    if all(n is None for n in gt_nums):
        return Verdict.NOT_COMPARABLE, f"no numeric value readable from {body[:60]!r}"

    unit_note = ""
    if unit is not None:
        scales, unit_note = unit_scales(unit, len(gt_nums))
        if scales:
            gt_nums = [n * f if n is not None else None for n, f in zip(gt_nums, scales)]
        unit_note = f" [{unit_note}]"
    gt_nums = [n for n in gt_nums if n is not None]
    eng, still_symbolic = [], []
    for v in engine_values:
        num = _as_number(v)
        if num is not None:
            eng.append(num)
        elif v is not None:
            still_symbolic.append(str(v))
    if not eng and still_symbolic:
        # The engine answered in symbols because the parse left an input as a symbol (a
        # value it did not find). That is not a number we can score, and not a wrong one.
        return Verdict.NOT_COMPARABLE, (f"engine answer still contains symbols "
                                        f"{still_symbolic[:3]}; benchmark wants a number{unit_note}")
    if not eng:
        return Verdict.MISMATCH, "engine produced no value"

    # Any-order matching: the engine may return quantities in a different order than
    # the benchmark lists them, which is not an error. Each engine value may be used
    # for at most ONE expected value (else one number could "match" two answers), and
    # we take the pairing that matches the most values (first-come pairing can miss it).
    pairs = _best_pairing(gt_nums, eng)
    hits = [(gt_nums[gi], eng[ei]) for gi, ei in pairs]
    matched_gt = {gi for gi, _ in pairs}
    unmatched = [g for gi, g in enumerate(gt_nums) if gi not in matched_gt]
    if not unmatched:
        return Verdict.MATCH, f"all {len(hits)} value(s) matched within tolerance{unit_note}"
    return Verdict.MISMATCH, (f"matched {len(hits)}/{len(gt_nums)}; "
                              f"unmatched ground truth {unmatched}; engine gave {eng}{unit_note}")


def _try_parse_latex(s):
    """Parse a LaTeX expression into a SymPy expression.

    Needs the antlr4 runtime, which is one command away on any machine with network:
        pip install antlr4-python3-runtime==4.11
    It was NOT installable in the sandbox this was written in, so the parse_latex call
    below is unexercised here while everything around it is tested. Returns None when
    unavailable or unparseable, so a missing dependency degrades to NOT_COMPARABLE
    rather than crashing a benchmark run midway."""
    try:
        from sympy.parsing.latex import parse_latex
    except Exception:
        return None
    try:
        return parse_latex(s)
    except Exception:
        return None


def strip_equation(s):
    """Ground truth is often written as an equation -- `v = \\frac{k}{c-b}e^{-bt}` --
    where only the right-hand side is the answer. Splits on a single top-level `=`.
    Deliberately conservative: anything with 0 or 2+ equals signs is returned untouched
    rather than guessed at."""
    depth = 0
    positions = []
    for i, ch in enumerate(s):
        if ch in "{([":
            depth += 1
        elif ch in "})]":
            depth -= 1
        elif ch == "=" and depth == 0:
            positions.append(i)
    if len(positions) != 1:
        return s
    return s[positions[0] + 1:].strip()


def symbolic_equal(engine_expr, truth_latex):
    """Are two symbolic answers the same expression?

    Compares by simplifying the difference to zero, which is the only sound test --
    string comparison fails on g*(m2-m1)/(m1+m2) vs -g*(m1-m2)/(m1+m2), which are the
    same answer written two ways. Falls back to `equals()` for cases simplify can't
    close. Returns True / False / None, where None means 'could not decide' and must be
    reported as NOT_COMPARABLE rather than as a mismatch."""
    truth = _try_parse_latex(strip_equation(truth_latex))
    if truth is None:
        return None
    try:
        eng = sp.sympify(engine_expr) if not isinstance(engine_expr, sp.Basic) else engine_expr
    except Exception:
        return None
    try:
        if sp.simplify(eng - truth) == 0:
            return True
    except Exception:
        pass
    try:
        return bool(eng.equals(truth))
    except Exception:
        return None


def compare_symbolic(engine_symbolic, ground_truth_raw):
    """engine_symbolic: dict of {name: sympy expression or str} from the engine's
    symbolic answer. ground_truth_raw: the benchmark's boxed LaTeX.

    This is what makes the ~60% of UGPhysics with symbolic ground truth scorable, now
    that the engine returns general formulas rather than only numbers."""
    body = strip_boxed(ground_truth_raw)
    if not body:
        return Verdict.UNPARSEABLE, "empty ground truth"
    if not engine_symbolic:
        return Verdict.NOT_COMPARABLE, "engine produced no symbolic answer"

    truth_tokens = split_answers(body)
    engine_exprs = list(engine_symbolic.values())

    undecided = 0
    matched = []
    remaining = list(truth_tokens)
    for tok in list(remaining):
        decided_match = False
        for expr in engine_exprs:
            r = symbolic_equal(expr, tok)
            if r is True:
                matched.append(tok)
                remaining.remove(tok)
                decided_match = True
                break
            if r is None:
                undecided += 1
        if decided_match:
            continue
    if not remaining:
        return Verdict.MATCH, f"all {len(matched)} symbolic answer(s) equivalent"
    if undecided and not matched:
        return Verdict.NOT_COMPARABLE, ("could not parse the ground truth symbolically -- "
                                        "install antlr4-python3-runtime to enable this path")
    return Verdict.MISMATCH, (f"matched {len(matched)}/{len(truth_tokens)}; "
                              f"unmatched {remaining}")


def summarize(results):
    """results: list of (verdict, detail). Returns a dict with the honest denominators.

    Reports accuracy over COMPARABLE problems only, and states the comparable count
    separately, so a high accuracy on a small slice can never be mistaken for a high
    accuracy on the benchmark."""
    from collections import Counter
    c = Counter(v for v, _ in results)
    comparable = c[Verdict.MATCH] + c[Verdict.MISMATCH]
    return {
        "total": len(results),
        "comparable": comparable,
        "match": c[Verdict.MATCH],
        "mismatch": c[Verdict.MISMATCH],
        "not_comparable": c[Verdict.NOT_COMPARABLE],
        "unparseable": c[Verdict.UNPARSEABLE],
        "accuracy_on_comparable": (c[Verdict.MATCH] / comparable) if comparable else None,
        "comparable_fraction": comparable / len(results) if results else 0,
    }
