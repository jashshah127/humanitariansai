"""
GROUNDING -- is every number the model handed back actually written in the problem?

The parse step (parse.py) is the only place a language model touches a value, and until
this module it was trusted outright: a known's value and its "source" phrase came from the
model and were never compared with the problem text. A hallucinated or garbled number
(1.6e-18 where the text says 1.6 x 10^-19) solved cleanly and was badged Verified.
Audit finding V-05.

THE RULE: a value the model supplied is grounded only if its magnitude matches a number
written in the problem, after the conversion the unit written next to that number
justifies (none if there is no unit). The known's quoted source phrase is checked first;
if the phrase is not in the text, or holds no number at all, every number in the text is
used instead. The tolerance is small (REL_TOL) so rounding passes but a power-of-ten error
does not -- and a power of ten with no unit to justify it is never grounded. A small
whole number (0, 1, 2...) taken from the whole text must also be written there as the
right kind of quantity, or be supplied by a word rule: see WORD_VALUE_MAX.

Two things written in words or symbols also count as written numbers, each kept narrow:
  * a harmonic named in words ("fundamental" -> 1, "third harmonic" -> 3), and ONLY for
    a harmonic-number variable (HARMONIC_QUANTITIES). Overtone words are not read: the
    first overtone is the 2nd harmonic on a string or open pipe but the 3rd on a closed
    pipe, so an overtone stays Needs review rather than risk a wrong match;
  * a small written expression: a number, a square root, pi, a product of those, and one
    fraction of them (sqrt(3)/12, √3/12, \\frac{\\sqrt{3}}{12}, 1/8, 2\\sqrt{2}, 2π). It is
    found by a bounded pattern and worked out by hand, never by eval or sympy.

What is deliberately NOT checked:
  * values the engine supplied itself (injected constants, named objects, word rules such
    as "from rest") and symbolic values -- the caller says which these are, through an
    explicit provenance map, never by guessing from variable names;
  * signs, which come from conventions (charges are magnitudes, directions are not the
    parser's job) -- except a minus sign plainly written before a quantity that can never
    be negative (SIGN_CHECKED): reading "-4 kg" as 4 is "sign_dropped", not grounded;
  * whether the number's dimension fits the variable. A mass may be "grounded" by a
    length that happens to have the same value.

SAFETY, because the problem text is whatever a student typed and the server does not
limit its length:
  * plain regex and string handling only. Nothing here passes text to eval, sympify,
    parse_expr or units.py's parser;
  * every pattern is linear-time: no nested quantifiers, and every repeat that could
    meet a long run of input is bounded;
  * pure: no I/O, no logging, no printing. Results hold variable names and reason codes,
    never problem text or source phrases, so a caller can log them safely;
  * nothing raises on odd input -- an unreadable value or text is "not grounded".

Same input, same result: names are always visited in sorted order.
"""
import bisect
import math
import re
from collections import namedtuple

from sanity import NONNEGATIVE
from variable_glossary import CONSTANTS, GLOSSARY, NAMED_OBJECTS, _found_objects

# Relative tolerance. 1% lets 9.81 stand for 9.8 and 2.54 cm for 0.0254 m; a power of
# ten is 900% off, so it can never pass.
REL_TOL = 0.01

# Origins that are not checked: the engine supplied the value, or there is no value.
EXEMPT_ORIGINS = ("constant", "named_object", "symbolic")

# Temperature DIFFERENCES: a Celsius interval equals a kelvin interval, so a number
# written in degrees C grounds these without the 273.15 offset.
INTERVAL_QUANTITIES = {"delta_T"}

# Harmonic NUMBERS, which a problem usually names in words ("fundamental frequency",
# "third harmonic") rather than as a digit. Only these can be grounded by such words.
HARMONIC_QUANTITIES = frozenset({"n_harmonic"})

# A minus sign the parse must not drop (battery V004 "mass -4 kg", V005 "for -12 s"): the
# quantities that can never be negative (sanity.NONNEGATIVE) less the MAGNITUDES of signed
# quantities, where reading "-3 μC" as q_abs = 3e-6 is correct (and an amplitude's sign is
# only a phase). For these, a positive value that matches only a number written with a
# minus is not grounded (code "sign_dropped"): flagged for review, never flipped, since
# the badge rules then show the answer with the reason. Every other quantity keeps the
# rule above: signs come from conventions, so the magnitude is compared.
_SIGNED_MAGNITUDES = {"q1_abs", "q2_abs", "q_abs", "B", "E", "F", "A_amp"}
SIGN_CHECKED = frozenset(NONNEGATIVE) - _SIGNED_MAGNITUDES

_CELSIUS_OFFSET = 273.15
_TWO_PI = 2 * math.pi
_MAX_MANTISSA_DIGITS = 30   # longer digit runs are not physics numbers; skipped
# Longest unit read after a number, in terms (J/(kg·K) is 3). Real units are short; the
# cap also stops "rev/rev/rev/..." doubling its tuple of readings once per term.
_MAX_UNIT_TERMS = 6

# Characters that look alike and are easy to mangle in an editor, so they are written
# as code points: Greek capital omega and the separate ohm sign; Greek mu and the
# separate micro sign. Both of each pair turn up in typed problems.
_OMEGA, _OHM_SIGN = chr(0x3A9), chr(0x2126)
_MU, _MICRO = chr(0x3BC), chr(0xB5)


# ---------------------------------------------------------------------------
# Unit table. Plain floats: SI value of one of the unit. A tuple holds every reading
# the unit allows -- rev/s is a frequency (x1, cycles) or an angular speed (x2 pi).
# ---------------------------------------------------------------------------
# symbol -> (factors, takes an SI prefix). Case-sensitive: m is not M, k is not K.
_SYMBOLS = {
    "m": ((1.0,), True), "s": ((1.0,), True), "g": ((1e-3,), True),
    "N": ((1.0,), True), "J": ((1.0,), True), "W": ((1.0,), True),
    "C": ((1.0,), True),   # coulomb. Celsius is written with a degree sign.
    "V": ((1.0,), True), "A": ((1.0,), True), "F": ((1.0,), True),
    "T": ((1.0,), True), "H": ((1.0,), True), "Hz": ((1.0,), True),
    "Pa": ((1.0,), True), "K": ((1.0,), True), "mol": ((1.0,), True),
    "rad": ((1.0,), True), "Wb": ((1.0,), True),
    _OMEGA: ((1.0,), True), _OHM_SIGN: ((1.0,), True),
    "ohm": ((1.0,), True), "Ohm": ((1.0,), True),
    "eV": ((1.602176634e-19,), True), "L": ((1e-3,), True),
    "min": ((60.0,), False), "h": ((3600.0,), False), "hr": ((3600.0,), False),
    "atm": ((101325.0,), False),
    "rev": ((1.0, _TWO_PI), False), "rps": ((1.0, _TWO_PI), False),
    "rpm": ((1 / 60, _TWO_PI / 60), False),
    "deg": ((1.0,), False),   # theta_deg stays in degrees, so a degree is x1
}

_SYMBOL_PREFIXES = {"p": 1e-12, "n": 1e-9, _MU: 1e-6, _MICRO: 1e-6, "u": 1e-6,
                    "m": 1e-3, "c": 1e-2, "k": 1e3, "M": 1e6, "G": 1e9}

# spelled-out unit (lower case, singular) -> (factors, takes a spelled-out prefix)
_WORDS = {
    "metre": ((1.0,), True), "meter": ((1.0,), True), "second": ((1.0,), True),
    "sec": ((1.0,), False), "gram": ((1e-3,), True), "newton": ((1.0,), True),
    "joule": ((1.0,), True), "watt": ((1.0,), True), "coulomb": ((1.0,), True),
    "volt": ((1.0,), True), "amp": ((1.0,), True), "ampere": ((1.0,), True),
    "ohm": ((1.0,), True), "farad": ((1.0,), True), "tesla": ((1.0,), True),
    "henry": ((1.0,), True), "hertz": ((1.0,), True), "pascal": ((1.0,), True),
    "kelvin": ((1.0,), True), "mole": ((1.0,), True), "radian": ((1.0,), True),
    "electronvolt": ((1.602176634e-19,), True),
    "litre": ((1e-3,), True), "liter": ((1e-3,), True),
    "degree": ((1.0,), False), "minute": ((60.0,), False), "min": ((60.0,), False),
    "hour": ((3600.0,), False), "hr": ((3600.0,), False),
    "atmosphere": ((101325.0,), False),
    "revolution": ((1.0, _TWO_PI), False), "rotation": ((1.0, _TWO_PI), False),
    "cycle": ((1.0, _TWO_PI), False), "rev": ((1.0, _TWO_PI), False),
    "rps": ((1.0, _TWO_PI), False), "rpm": ((1 / 60, _TWO_PI / 60), False),
}

_WORD_PREFIXES = (("pico", 1e-12), ("nano", 1e-9), ("micro", 1e-6), ("milli", 1e-3),
                  ("centi", 1e-2), ("kilo", 1e3), ("mega", 1e6), ("giga", 1e9))

_NUMBER_WORDS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
    "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40,
    "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}

# "third harmonic" -> 3. Digit ordinals ("3rd harmonic") need no table: the 3 is already
# a written number.
_ORDINALS = {
    "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6,
    "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10, "eleventh": 11, "twelfth": 12,
}

_SUPERSCRIPT = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")
_MINUS_SIGNS = ("-", "−", "–", "⁻")

# Letters a unit token may contain.
_UNIT_LETTERS = "A-Za-z" + _OMEGA + _OHM_SIGN + _MU + _MICRO


# ---------------------------------------------------------------------------
# Patterns. All linear: alternations of fixed pieces and bounded repeats, never a
# repeated group that contains a repeat.
# ---------------------------------------------------------------------------
# A number: 5,000 / 2.5 / 12. / .5 (not part of a name like m1 or an exponent like x^2),
# or a number word.
_NUMBER = re.compile(
    r"(?<![\w.^])(\d{1,3}(?:,\d{3})+(?!\d)(?:\.\d+)?|\d+(?:\.\d*)?|\.\d+)"
    r"|\b(" + "|".join(_NUMBER_WORDS) + r")\b",
    re.IGNORECASE)
_E_EXP = re.compile(r"[eE]([+\-−]?)(\d{1,3})")
# ^-19, ^(-11), ^{-19}, **8, or superscript digits. Groups: sign, digits, sup-sign, sup-digits.
_POW10 = (r"(?:\s{0,2}(?:\^|\*\*)\s{0,2}\{?\s{0,2}\(?\s{0,2}([+\-−–]?)\s{0,2}(\d{1,3})"
          r"\s{0,2}\)?\s{0,2}\}?|([⁺⁻]?)([⁰¹²³⁴⁵⁶⁷⁸⁹]{1,3}))")
_TIMES_TEN = re.compile(r"\s{0,3}(?:[x×X*·⋅]|\\times|\\cdot)\s{0,3}10" + _POW10)
_BARE_POW = re.compile(_POW10)          # right after a mantissa of exactly "10"
_PERCENT = re.compile(r"\s{0,3}(?:%|[Pp]ercent\b|[Pp]er\s?cent\b)")

# A harmonic named in words. "fundamental" is not read when it is plainly about something
# else ("fundamental charge", "fundamental constants").
_HARMONIC_WORD = re.compile(
    r"\b(?:(fundamental)\b(?!\s{1,3}(?:charge|constant|unit|force|law|theorem))"
    r"|(" + "|".join(_ORDINALS) + r")[\s-]{1,3}harmonic\b)",
    re.IGNORECASE)

# A small written expression: \frac{TERM}{TERM}, TERM / TERM, or one TERM holding a root
# or pi (a lone number is already a plain number). A TERM is a number, a square root of a
# number, pi, or a number times either (2\sqrt{2}, 2π). Every piece is a bounded repeat,
# nothing repeated contains a repeat, and no two pieces can match the same characters
# (one optional separator, one place a number can start), so matching stays linear and a
# lone number fails inside the pattern without any Python work.
_X_NUM = r"\d{1,6}(?:\.\d{1,6})?(?!\.?\d)(?!,\d{3})"
_X_SQRT = (r"(?:\\sqrt|(?<![A-Za-z])sqrt|√)\s{0,2}(?:\{\s{0,2}" + _X_NUM + r"\s{0,2}\}"
           r"|\(\s{0,2}" + _X_NUM + r"\s{0,2}\)|" + _X_NUM + ")")
_X_PI = r"(?:π|\\pi(?![A-Za-z])|(?<![A-Za-z])pi(?![A-Za-z]))"
_X_SEP = r"\s{0,2}(?:(?:[*·⋅×]|\\cdot|\\times)\s{0,2})?"
_X_ROOT_OR_PI_TAIL = r"(?:" + _X_SQRT + r"(?:" + _X_SEP + _X_PI + r")?|" + _X_PI + r")"
_X_TERM = (r"(?:" + _X_NUM + r"(?:" + _X_SEP + _X_ROOT_OR_PI_TAIL + r")?|"
           + _X_ROOT_OR_PI_TAIL + r")")
_X_PART = r"\(?\s{0,2}(" + _X_TERM + r")(?:\s{0,2}\))?"
_EXPRESSION = re.compile(
    r"(?=[\d(√π\\sp])(?:"
    r"\\[dt]?frac\s{0,2}\{\s{0,2}(" + _X_TERM + r")\s{0,2}\}\s{0,2}\{\s{0,2}(" + _X_TERM
    + r")\s{0,2}\}"
    # TERM, then "/ TERM" -- or nothing, but only if the TERM has a root or pi (group 4).
    r"|(?<![\w.^/\\])\(?\s{0,2}((?:" + _X_NUM + r"(?:" + _X_SEP + r"(" + _X_ROOT_OR_PI_TAIL
    + r"))?|(" + _X_ROOT_OR_PI_TAIL + r")))(?:\s{0,2}\))?"
    r"(?:\s{0,2}/\s{0,2}" + _X_PART + r"|(?(4)|(?(5)|(?!)))))")
_X_TOKEN = re.compile(r"\d{1,6}(?:\.\d{1,6})?|sqrt|√|π|pi")
# "minus 4 kg", "negative 12 s": the word right before the number.
_MINUS_WORD = re.compile(r"(?<![A-Za-z])(?:minus|negative)\s{1,3}$", re.IGNORECASE)
# What may follow a number for its minus sign to count: the end, or punctuation.
_ENDS_VALUE = re.compile(r"\s{0,3}(?:$|[.,;:!?)\]])")
# Characters a minus sign may follow and still mean "negative": "= -4", "(-4", "of -4".
# Not ^ * / e (exponents, "m s^-1") and not a letter or digit (ranges, "x-axis", dates).
_BEFORE_MINUS = set(" \t\n\r([{=:,;<>")

# An expression that carries on (1/2 × 10^3, √2^3, 1/2/3, 1/8e3) is not one this reads.
_X_CARRIES_ON = re.compile(r"\s{0,2}(?:\^|\*\*|/)|[eE][+\-−]?\d")

# Units after a number.
_LEAD = re.compile(r"\s{0,16}(?:-(?=[" + _UNIT_LETTERS + r"°º℃℉]))?")   # "5 kg", "5-kg"
_TOKEN = re.compile(r"[℃℉]|[°º]\s{0,2}[CF](?![A-Za-z])|[°º]|[" + _UNIT_LETTERS + r"]{1,24}")
_POWER = re.compile(r"\s?(?:\^|\*\*)\s?\{?\(?([+\-−]?)(\d)\)?\}?|([⁻]?)([¹²³])")
_DIV = re.compile(r"\s{0,12}/\s{0,12}")
_PER = re.compile(r"\s{1,3}(?:per|Per|PER)\s{1,3}")
_MUL = re.compile(r"\s{0,2}(?:·|⋅|\*|\\cdot)\s{0,2}")
_SPACE = re.compile(r"\s{1,3}")
_CELSIUS_AFTER_DEGREES = re.compile(r"\s{1,2}(?:[Cc]elsius|[Cc]entigrade|C)(?![A-Za-z])")
_FAHRENHEIT_AFTER_DEGREES = re.compile(r"\s{1,2}(?:[Ff]ahrenheit|F)(?![A-Za-z])")

# LaTeX unit markup, rewritten in a same-length copy of the text so that positions in
# the copy are positions in the original.
_LATEX_MU = re.compile(r"\\mu(?![A-Za-z])\s{0,12}")
_LATEX_OMEGA = re.compile(r"\\Omega(?![A-Za-z])")
_LATEX_WRAP = re.compile(r"\\(?:mathrm|text|rm|mbox|operatorname)\s{0,2}\{([^{}\\]{0,40})\}")
_LATEX_DEGREE = re.compile(r"\^\s{0,2}\{?\s{0,2}\\circ\s{0,2}\}?|\\circ|\\degree")
_LATEX_PERCENT = re.compile(r"\\%")
_LATEX_SPACE = re.compile(r"\\[,;:! ]|[~$]")

# value is the magnitude. signed carries a minus sign written right before the number;
# only Celsius readings use it (-10 °C is 263.15 K, not 283.15 K). only, when set, is
# the set of variable names the reading may ground (harmonic words); None means any.
# negative is the stricter reading _written_negative() makes for the sign check. mark says
# what was written right after the number: "unit" (a unit this module reads), "%" or ""
# (nothing: a bare count, a label, "0 <= t"); only the word-value rule below reads it.
_Num = namedtuple("_Num", "start core_end value factors celsius signed only negative mark",
                  defaults=(None, False, ""))


def _scan_copy(text):
    """A same-length copy of `text` with LaTeX unit markup turned into plain characters
    (\\mu C -> mu-C, \\mathrm{kg} -> kg, 30^{\\circ} -> 30 degrees). Every replacement is
    padded to the length of what it replaces, so a position in the copy is the same
    position in the original. Padding goes on the side that keeps a prefix next to its
    unit."""
    text = _LATEX_MU.sub(lambda m: _MU.rjust(len(m.group(0))), text)
    text = _LATEX_OMEGA.sub(lambda m: _OMEGA.ljust(len(m.group(0))), text)
    text = _LATEX_WRAP.sub(lambda m: m.group(1).rjust(len(m.group(0))), text)
    text = _LATEX_DEGREE.sub(lambda m: "°".rjust(len(m.group(0))), text)
    text = _LATEX_PERCENT.sub(" %", text)
    return _LATEX_SPACE.sub(lambda m: " " * len(m.group(0)), text)


def _signed(sign, digits):
    k = int(digits)
    return -k if sign in _MINUS_SIGNS else k


def _pow_exponent(m):
    """Exponent from a _POW10 match: ^-19, ^(-11), ^{8}, **8 or superscript digits."""
    if m.group(2) is not None:
        return _signed(m.group(1), m.group(2))
    return _signed(m.group(3), m.group(4).translate(_SUPERSCRIPT))


def _to_float(mantissa, exponent):
    try:
        return float(f"{mantissa}e{exponent}")
    except ValueError:
        return float("nan")


def _singular(word):
    yield word
    if word.endswith("es"):
        yield word[:-2]
    if word.endswith("s"):
        yield word[:-1]


def _lookup(tok):
    """(factors, celsius) for one unit token, or None if it is not a unit this module
    knows. factors == () marks a unit that is recognised but not supported (Fahrenheit):
    a number written in it cannot ground anything."""
    if tok in ("℃", "degC") or (tok[0] in "°º" and tok[-1] == "C"):
        return (1.0,), True
    if tok == "℉" or (tok[0] in "°º" and tok[-1] == "F"):
        return (), False
    if tok[0] in "°º":
        return (1.0,), False
    hit = _SYMBOLS.get(tok)
    if hit:
        return hit[0], False
    if len(tok) > 1 and tok[0] in _SYMBOL_PREFIXES:
        base = _SYMBOLS.get(tok[1:])
        if base and base[1]:
            scale = _SYMBOL_PREFIXES[tok[0]]
            return tuple(scale * f for f in base[0]), False
    low = tok.lower()
    if low in ("celsius", "centigrade"):
        return (1.0,), True
    if low == "fahrenheit":
        return (), False
    for cand in _singular(low):
        hit = _WORDS.get(cand)
        if hit:
            return hit[0], False
        for prefix, scale in _WORD_PREFIXES:
            if cand.startswith(prefix):
                base = _WORDS.get(cand[len(prefix):])
                if base and base[1]:
                    return tuple(scale * f for f in base[0]), False
    return None


def _cross(a, b):
    return tuple(x * y for x in a for y in b)


def _term(text, pos):
    """One unit term at `pos`: a token with an optional power (cm³, s^-2, m^{2}).
    Returns (factors, celsius, end, has_power), or None if no known unit starts here."""
    m = _TOKEN.match(text, pos)
    if not m:
        return None
    tok = m.group(0)
    unit = _lookup(tok)
    if unit is None:
        return None
    factors, celsius = unit
    end = m.end()
    if tok.lower() in ("deg", "degree", "degrees"):
        c = _CELSIUS_AFTER_DEGREES.match(text, end)
        f = None if c else _FAHRENHEIT_AFTER_DEGREES.match(text, end)
        if c:
            factors, celsius, end = (1.0,), True, c.end()
        elif f:
            factors, celsius, end = (), False, f.end()
    p = _POWER.match(text, end)
    if not p:
        return factors, celsius, end, False
    if p.group(2) is not None:
        power = _signed(p.group(1), p.group(2))
    else:
        power = _signed(p.group(3), p.group(4).translate(_SUPERSCRIPT))
    return tuple(f ** power for f in factors), celsius, p.end(), True


def _unit(text, pos):
    """The unit written right after a number, as (factors, celsius, end), or None when no
    recognised unit starts there. Terms join with /, per, ·, * and, when the next term
    carries a power, a space (m s^-2). A unit after "/" that is not recognised makes the
    whole unit unusable (factors ()), so a number in an unknown unit grounds nothing."""
    first = _term(text, _LEAD.match(text, pos).end())
    if first is None:
        return None
    factors, celsius, end, _ = first
    n_terms = 1
    while True:
        if n_terms > _MAX_UNIT_TERMS:
            return (), False, end    # not a real unit; read no further
        d = _DIV.match(text, end) or _PER.match(text, end)
        if d:
            q = d.end()
            grouped = text.startswith("(", q)
            t = _term(text, q + 1 if grouped else q)
            if t is not None:
                denominator, q = t[0], t[2]
                if grouped:   # J/(kg·K), J/(kg °C)
                    while n_terms <= _MAX_UNIT_TERMS:
                        sep = _MUL.match(text, q) or _SPACE.match(text, q)
                        nxt = _term(text, sep.end()) if sep else None
                        if nxt is None:
                            break
                        denominator, q = _cross(denominator, nxt[0]), nxt[2]
                        n_terms += 1
                    if not text.startswith(")", q):
                        return (), False, q
                    q += 1
                factors = _cross(factors, tuple(1 / f for f in denominator))
                end, n_terms = q, n_terms + 1
                continue
            if text[d.start():d.end()].strip() == "/" and _TOKEN.match(text, q):
                return (), False, q    # "5 m/furlong": a unit, but not one we know
        sep = _MUL.match(text, end)
        if sep:
            t = _term(text, sep.end())
            if t is not None:
                factors, end, n_terms = _cross(factors, t[0]), t[2], n_terms + 1
                continue
        sep = _SPACE.match(text, end)
        if sep:
            t = _term(text, sep.end())
            if t is not None and t[3]:
                factors, end, n_terms = _cross(factors, t[0]), t[2], n_terms + 1
                continue
        break
    # Degrees C inside a compound (J/(kg °C)) is an interval: no offset.
    return factors, celsius and n_terms == 1, end


def extract_numbers(text):
    """Every number written in `text`, with the SI conversions its unit allows.

    Returns a list of _Num(start, core_end, value, factors, celsius), in text order.
    value is a magnitude (signs are out of scope). [start, core_end) covers the number
    itself, exponent included, not its unit."""
    if not isinstance(text, str) or not text:
        return []
    return _numbers_in_scan(_scan_copy(text))


def _numbers_in_scan(scan):
    """extract_numbers on a _scan_copy that has already been made."""
    out, pos = [], 0
    while True:
        m = _NUMBER.search(scan, pos)
        if not m:
            break
        end = m.end()
        if m.group(1) is not None:
            mantissa = m.group(1).replace(",", "")
            e = _E_EXP.match(scan, end)
            t = None if e else _TIMES_TEN.match(scan, end)
            b = None if (e or t or mantissa != "10") else _BARE_POW.match(scan, end)
            exponent = 0
            if e:
                exponent, end = _signed(e.group(1), e.group(2)), e.end()
            elif t:
                exponent, end = _pow_exponent(t), t.end()
            elif b:
                mantissa, exponent, end = "1", _pow_exponent(b), b.end()
            usable = sum(ch.isdigit() for ch in mantissa) <= _MAX_MANTISSA_DIGITS
            value = _to_float(mantissa, exponent) if usable else float("nan")
        else:
            value = float(_NUMBER_WORDS[m.group(2).lower()])
        core_end = end
        factors, celsius = (1.0,), False
        pc = _PERCENT.match(scan, end)
        if pc:
            factors, end = (0.01,), pc.end()
        else:
            unit = _unit(scan, end)
            if unit is not None:
                factors, celsius, end = unit
        if math.isfinite(value):
            magnitude = abs(value)
            signed = -magnitude if _minus_before(scan, m.start()) else magnitude
            negative = _written_negative(scan, m.start(), core_end,
                                         pc is not None or (unit is not None and unit[0]))
            mark = "%" if pc else ("unit" if unit is not None else "")
            out.append(_Num(m.start(), core_end, magnitude, factors, celsius, signed,
                            None, negative, mark))
        pos = max(end, m.end())
    return out


def _minus_before(text, start):
    """Is a minus sign (-, −, –) written right before the number at `start`? Not when the
    dash itself follows a letter or digit: "5-10 °C" is a range, not minus ten."""
    if start < 1 or text[start - 1] not in _MINUS_SIGNS[:3]:
        return False
    return start < 2 or not text[start - 2].isalnum()


def _written_negative(text, start, core_end, has_unit):
    """Does the text plainly write the number at [start, core_end) as negative, for the
    sign check? Stricter than _minus_before, because a false alarm costs a Verified badge:
      * a minus sign (-, −, –) right before it, itself after a space, bracket, = : , ; or
        the start ("mass -4 kg", "= −4", "(-4)") -- not after ^ * / e or a letter or digit
        ("10^-3", "m s^-1", "4-6 kg", "x-axis", "2026-12-09"); or the word "minus" or
        "negative" right before it;
      * AND a unit this module reads, a percent sign, or the end of the value (end of
        text or punctuation) right after it. "F = -200x", "y = -0.002 sin(...)" and
        "x - 4" are algebra, not a negative quantity."""
    if start >= 1 and text[start - 1] in _MINUS_SIGNS[:3]:
        minus = start < 2 or text[start - 2] in _BEFORE_MINUS
    else:
        minus = start >= 1 and text[start - 1].isspace() and bool(
            _MINUS_WORD.search(text, max(0, start - 12), start))
    return minus and bool(has_unit or _ENDS_VALUE.match(text, core_end))


def _term_value(term):
    """Value of one TERM the _EXPRESSION pattern already matched: coefficient, times the
    square root that follows a root sign, times pi. NaN if it cannot be read."""
    value, root = 1.0, False
    for tok in _X_TOKEN.findall(term):
        if tok in ("sqrt", "√"):
            root = True
        elif tok in ("π", "pi"):
            value *= math.pi
        else:
            x = float(tok)
            value *= math.sqrt(x) if root else x
            root = False
    return float("nan") if root else value


def expression_value(text):
    """The value of a string that is WHOLLY one small written expression -- sqrt(3)/12,
    √3/12, \\frac{\\sqrt{3}}{12}, 1/8, 2*pi, π -- optionally after a minus sign; else
    None. Same pattern and token reader as the text scan above, so nothing is evaluated
    beyond numbers, square roots, pi and one fraction (no names, no other functions)."""
    if not isinstance(text, str) or len(text) > 80:
        return None
    body = text.strip()
    sign = 1.0
    if body[:1] in ("-", "−"):
        sign, body = -1.0, body[1:].lstrip()
    m = _EXPRESSION.fullmatch(body)
    if m is None:
        return None
    num, den = (m.group(1), m.group(2)) if m.group(1) is not None else (m.group(3), m.group(6))
    value = _term_value(num)
    if den is not None:
        d = _term_value(den)
        value = value / d if d and math.isfinite(d) else float("nan")
    return sign * value if math.isfinite(value) else None


def _extract_extras(scan):
    """Readings in a _scan_copy that are not plain numbers: harmonic words (for
    HARMONIC_QUANTITIES only) and small expressions. Same _Num shape, in text order.
    The two kinds cannot overlap (an expression holds no letters but sqrt, pi and
    frac), so the list keeps the non-nested spans _numbers_in relies on."""
    out = []
    # Cheap substring tests first: most text has neither, and then neither pattern runs.
    low = scan.lower()
    words = "fundamental" in low or "harmonic" in low
    marks = any(mark in low for mark in ("/", "√", "π", "sqrt", "pi", "frac"))
    for m in (_HARMONIC_WORD.finditer(scan) if words else ()):
        n = 1 if m.group(1) else _ORDINALS[m.group(2).lower()]
        out.append(_Num(m.start(), m.end(), float(n), (1.0,), False, float(n),
                        HARMONIC_QUANTITIES))
    for m in (_EXPRESSION.finditer(scan) if marks else ()):
        if m.group(1) is not None:
            num, den = m.group(1), m.group(2)
        else:
            num, den = m.group(3), m.group(6)
        end = m.end()
        if _X_CARRIES_ON.match(scan, end) or _TIMES_TEN.match(scan, end):
            continue
        value = _term_value(num)
        if den is not None:
            d = _term_value(den)
            value = value / d if d and math.isfinite(d) else float("nan")
        if not math.isfinite(value) or value == 0:
            continue
        factors, celsius, has_unit, mark = (1.0,), False, False, ""
        if _PERCENT.match(scan, end):
            factors, has_unit, mark = (0.01,), True, "%"
        else:
            unit = _unit(scan, end)
            if unit is not None:
                factors, celsius, has_unit, mark = unit[0], unit[1], bool(unit[0]), "unit"
        signed = -value if _minus_before(scan, m.start()) else value
        out.append(_Num(m.start(), end, value, factors, celsius, signed, None,
                        _written_negative(scan, m.start(), end, has_unit), mark))
    out.sort(key=lambda n: n.start)
    return out


# ---------------------------------------------------------------------------
# Source phrases
# ---------------------------------------------------------------------------
_FOLD = {"−": "-", "–": "-", "—": "-", "‘": "'", "’": "'", "“": '"', "”": '"'}


def _normalized(text):
    """Lower case, whitespace runs collapsed, dashes and quotes folded. Returns the
    normalized string and, for each of its characters, the index in `text`."""
    chars, index, prev_space = [], [], False
    for i, ch in enumerate(text):
        if ch.isspace():
            if prev_space:
                continue
            ch, prev_space = " ", True
        else:
            prev_space = False
            ch = _FOLD.get(ch, ch)
            low = ch.lower()
            if len(low) == 1:
                ch = low
        chars.append(ch)
        index.append(i)
    return "".join(chars), index


class _Phrases:
    """Finds where a source phrase sits in the problem text. Built once per check."""

    def __init__(self, text):
        self.norm, self.index = _normalized(text)

    def spans(self, phrase):
        if not isinstance(phrase, str):
            return []
        needle = _normalized(phrase)[0].strip()
        if not needle:
            return []
        out, i = [], self.norm.find(needle)
        while i != -1:
            out.append((self.index[i], self.index[i + len(needle) - 1] + 1))
            i = self.norm.find(needle, i + len(needle))
        return out


def _numbers_in(numbers, starts, spans):
    """The numbers whose own characters overlap any span, in text order."""
    picked = {}
    for lo, hi in spans:
        j = bisect.bisect_left(starts, hi) - 1
        while j >= 0 and numbers[j].core_end > lo:
            picked[j] = numbers[j]
            j -= 1
    return [picked[j] for j in sorted(picked)]


# ---------------------------------------------------------------------------
# Matching
# ---------------------------------------------------------------------------
def _candidates(num, name):
    """The SI magnitudes `num` can stand for, as a value of variable `name`. A Celsius
    reading converts its SIGNED value (-10 °C -> 263.15 K); an interval uses the size.
    A reading limited to some names (a harmonic word) stands for nothing else."""
    if num.only is not None and name not in num.only:
        return ()
    if num.celsius:
        return (num.value,) if name in INTERVAL_QUANTITIES else (num.signed + _CELSIUS_OFFSET,)
    return tuple(num.value * f for f in num.factors)


def _close(value, target, tol=REL_TOL):
    if not math.isfinite(target):
        return False
    if target == 0:
        return value == 0
    return abs(abs(value) - abs(target)) <= tol * abs(target)


def _matches(name, value, pool):
    return any(_close(value, c) for num in pool for c in _candidates(num, name))


def _power_of_ten_off(name, value, pool):
    """True when `value` is a candidate times 10^k for some k != 0 (a diagnostic only)."""
    v = abs(value)
    if v == 0:
        return False
    for num in pool:
        for c in _candidates(num, name):
            if not c or not math.isfinite(c):
                continue
            ratio = v / abs(c)
            if not math.isfinite(ratio) or ratio <= 0:
                continue
            k = round(math.log10(ratio))
            if k and abs(k) <= 300 and abs(ratio / 10.0 ** k - 1) <= REL_TOL:
                return True
    return False


def _number(value):
    """A known's value as a finite float, or None."""
    if isinstance(value, bool):
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


# ---------------------------------------------------------------------------
# Word values: a small whole number grounded only by a stray number
# ---------------------------------------------------------------------------
# DEV replay (2026-12-13): n_harmonic = 1, which the model took from "forms a single
# antinode", was grounded by the 1 in "1 m"; Y_term = 0, from "open-circuited", by the 0
# in "0 <= t". The model's quote held no number, so the check fell back to the whole
# text, where a small whole number nearly always turns up by chance. Such a value -- a
# whole number with |v| <= WORD_VALUE_MAX -- is grounded by the text only when
#   (a) the model's quote holds the number and is in the text (basis "source", as before);
#   (b) the text writes the number as a quantity of the variable's KIND (below); or
#   (c) a word rule found in the text supplies exactly this value (a named object, e.g.
#       "fundamental" -> n_harmonic = 1): basis "word_rule".
# Otherwise it is not grounded, code "wrong_kind_of_number", which gives the usual
# Needs-review reason. Kinds, from the glossary unit of the variable:
#   harmonic  HARMONIC_QUANTITIES: a harmonic word ("third harmonic", "fundamental"), or a
#             number with no unit next to a harmonic, mode, loop or antinode word ("3rd
#             harmonic", "mode 2", "3 loops", "n = 3", "3 times its fundamental"). Never a
#             measurement ("1 m"). Not an overtone word: the 2 in "2nd overtone" is not the
#             harmonic number;
#   count     glossary unit "dimensionless": a number with no unit, or a percentage;
#   measure   any other glossary unit: a number with a unit this module reads, or a
#             coefficient inside a written equation ("x = 5 cos(2t)", "sin(4x - 8t)"):
#             a number joined to a one-letter variable ("2t", "4x", "2\\pi"), or next to
#             sin, cos, tan, exp or e^. A bare number ("0 <= t", "t = 0", the "1," of a
#             piecewise pulse) is not a measurement.
# A name the glossary does not know keeps the old rule, since its kind is unknown.
WORD_VALUE_MAX = 10
_HARMONIC_NEXT = re.compile(
    r"(?:st|nd|rd|th)?[\s-]{0,3}(?:harmonic|mode|loop|antinode)s?\b"
    r"|\s{1,3}times\s{1,3}(?:(?:its|the|their)\s{1,3})?fundamental\b", re.IGNORECASE)
_COEF_AFTER = re.compile(
    r"(?:[A-Za-z\u03b1-\u03c9](?![A-Za-z])|\\(?:pi|omega)\b"
    r"|\s{0,2}\\?(?:sin|cos|tan|exp)\b|\s{0,2}e\^)")
_COEF_BEFORE = re.compile(
    r"(?:\\?(?:sin|cos|tan|exp)\s{0,2}[(\[{]\s{0,2}|\be\^\{?\s{0,2}-?\s{0,2})$")
_HARMONIC_BEFORE = re.compile(
    r"(?:\b(?:harmonic|mode)(?:\s{1,3}number)?\s{1,3}|\bn\s{0,2}=\s{0,2})$", re.IGNORECASE)


def _value_kind(name):
    """"harmonic", "count", "measure", or None when the glossary does not know the name."""
    if name in HARMONIC_QUANTITIES:
        return "harmonic"
    unit = (GLOSSARY.get(name) or {}).get("unit") if isinstance(name, str) else None
    if not unit:
        return None
    return "count" if unit == "dimensionless" else "measure"


def _small_whole(v):
    return v == int(v) and abs(v) <= WORD_VALUE_MAX


class _WordContext:
    """The scanned text, and the named objects in it, worked out only when needed."""

    def __init__(self, text, scan):
        self.text, self.scan, self._found = text, scan, None

    def right_kind(self, kind, name, num):
        if kind == "harmonic":
            if num.only is not None:
                return name in num.only
            return num.mark == "" and bool(
                _HARMONIC_NEXT.match(self.scan, num.core_end)
                or _HARMONIC_BEFORE.search(self.scan, max(0, num.start - 24), num.start))
        if kind == "count":
            return num.mark in ("", "%")
        return num.mark == "unit" or bool(
            _COEF_AFTER.match(self.scan, num.core_end)
            or _COEF_BEFORE.search(self.scan, max(0, num.start - 12), num.start))

    def word_rule(self, name, v):
        """Do the named objects in the text offer exactly `v` for `name`?"""
        if self._found is None:
            self._found = _found_objects(self.text) if self.text else {}
        offers = [NAMED_OBJECTS[k]["values"].get(name) for k in sorted(self._found)]
        offers = [x for x in (_number(o) for o in offers if o is not None) if x is not None]
        return bool(offers) and all(_close(v, o, 1e-12) for o in offers)


def _check_one(name, value, source, numbers, starts, phrases, words=None):
    """numbers and starts are (plain numbers, extras) pairs; see check_grounding. words is
    the _WordContext for the word-value rule (None: rule not applied)."""
    v = _number(value)
    if v is None:
        return {"origin": "model", "status": "not_grounded", "code": "no_matching_number"}
    # A reading that cannot stand for this name (a harmonic word for a mass) is left out
    # here too, so a source phrase holding only such a word still falls back to the text.
    extras = [n for n in numbers[1] if n.only is None or name in n.only]
    pool, basis = numbers[0] + extras, "text"
    if phrases is not None:
        spans = phrases.spans(source)
        in_phrase = (_numbers_in(numbers[0], starts[0], spans)
                     + [n for n in _numbers_in(numbers[1], starts[1], spans)
                        if n.only is None or name in n.only])
        if in_phrase:   # a phrase with no number in it falls back to the whole text
            pool, basis = in_phrase, "source"
    kind = _value_kind(name) if basis == "text" and _small_whole(v) else None
    if kind is not None and words is not None:
        # A small whole number from the whole text must be written as this kind of
        # quantity, or be what a word rule in the text supplies. See WORD_VALUE_MAX.
        kept = [n for n in pool if words.right_kind(kind, name, n)]
        if _matches(name, v, kept):
            pool = kept
        elif words.word_rule(name, v):
            return {"origin": "model", "status": "grounded", "basis": "word_rule"}
        elif _matches(name, v, pool):
            return {"origin": "model", "status": "not_grounded",
                    "code": "wrong_kind_of_number"}
    if name in SIGN_CHECKED and v >= 0:
        # Celsius readings already carry their sign into the kelvin value.
        negatives = [n for n in pool if n.negative and not n.celsius]
        if negatives:
            others = [n for n in pool if not (n.negative and not n.celsius)]
            if _matches(name, v, others):
                return {"origin": "model", "status": "grounded", "basis": basis}
            if _matches(name, v, negatives):
                return {"origin": "model", "status": "not_grounded", "code": "sign_dropped"}
    if _matches(name, v, pool):
        return {"origin": "model", "status": "grounded", "basis": basis}
    if basis == "text" and name in CONSTANTS and _close(v, CONSTANTS[name]):
        # The model restated a constant the engine knows (g = 9.8), which the prompt
        # forbids but models do anyway. Only when the text gave nothing to check against.
        return {"origin": "model", "status": "grounded", "basis": "engine_constant"}
    code = "off_by_power_of_ten" if _power_of_ten_off(name, v, pool) else "no_matching_number"
    return {"origin": "model", "status": "not_grounded", "code": code}


def check_grounding(problem_text, knowns, sources=None, provenance=None):
    """Check every model-supplied known against the problem text.

    problem_text  the student's original text.
    knowns        {name: value}.
    sources       {name: quoted phrase}, or None when no trustworthy phrases exist (then
                  every value is checked against the whole text).
    provenance    {name: "model" | "constant" | "named_object" | "symbolic"}. A name that
                  is missing, or has any other origin, is treated as "model".

    Returns {name: entry}, names sorted, where entry is one of
        {"origin": o, "status": "exempt"}
        {"origin": "model", "status": "grounded",
         "basis": "source"|"text"|"word_rule"|"engine_constant"}
        {"origin": "model", "status": "not_grounded",
         "code": "no_matching_number"|"off_by_power_of_ten"|"sign_dropped"
                 |"wrong_kind_of_number"}
    Entries hold no problem text, no phrase and no value."""
    text = problem_text if isinstance(problem_text, str) else ""
    sources = sources if isinstance(sources, dict) else {}
    provenance = provenance if isinstance(provenance, dict) else {}
    # Plain numbers and the extras (harmonic words, expressions) are kept as two lists:
    # an expression overlaps the plain numbers inside it, and _numbers_in needs spans
    # that do not nest. Both stay in the pool, so "1/8" still grounds 1 and 8 too.
    scan = _scan_copy(text) if text else ""
    plain, extras = _numbers_in_scan(scan), _extract_extras(scan)
    numbers = (plain, extras)
    starts = ([n.start for n in plain], [n.start for n in extras])
    words = _WordContext(text, scan)
    phrases = _Phrases(text) if any(isinstance(s, str) and s.strip()
                                    for s in sources.values()) else None
    out = {}
    for name in sorted(knowns, key=str):
        origin = provenance.get(name)
        if origin in EXEMPT_ORIGINS:
            out[name] = {"origin": origin, "status": "exempt"}
            continue
        out[name] = _check_one(name, knowns[name], sources.get(name), numbers, starts,
                               phrases, words)
    return out


def engine_provenance(problem_text, knowns):
    """Where each known came from, worked out on the server from the problem text alone.

    For /grade, whose `parsed` comes back from the browser without provenance -- and
    anything the browser says about provenance could not be trusted anyway. A known is
    engine-supplied only when its value IS the engine's own: the constant table's value
    for that name, or the value of the one named object in the text that offers it
    ("proton", "from rest"). Everything else is treated as model-supplied."""
    text = problem_text if isinstance(problem_text, str) else ""
    found = _found_objects(text) if text else {}
    out = {}
    for name in sorted(knowns, key=str):
        v = _number(knowns[name])
        origin = "model"
        if v is not None:
            if name in CONSTANTS and _close(v, CONSTANTS[name], 1e-12):
                origin = "constant"
            else:
                offers = [NAMED_OBJECTS[k]["values"][name] for k in sorted(found)
                          if NAMED_OBJECTS[k]["values"].get(name) is not None]
                if len(offers) == 1 and _close(v, offers[0], 1e-12):
                    origin = "named_object"
        out[name] = origin
    return out


def ungrounded(grounding, names=None):
    """Sorted names whose entry is not_grounded, optionally only those in `names`."""
    return sorted(n for n, e in (grounding or {}).items()
                  if isinstance(e, dict) and e.get("status") == "not_grounded"
                  and (names is None or n in names))


def reason_text(names, grounding=None):
    """Short student-facing reason naming the quantities, e.g.
    "the value used for t doesn't match any number written in the problem". Given the
    grounding entries, a dropped minus sign is named as such: "the problem writes a minus
    sign before t, but it was read as positive". Names only, never values or text."""
    names = list(names)
    grounding = grounding if isinstance(grounding, dict) else {}
    dropped = [n for n in names
               if isinstance(grounding.get(n), dict)
               and grounding[n].get("code") == "sign_dropped"]
    rest = [n for n in names if n not in dropped]
    parts = []
    if dropped:
        parts.append("the problem writes a minus sign before " + ", ".join(dropped)
                     + (", but it was" if len(dropped) == 1 else ", but they were")
                     + " read as positive")
    if len(rest) == 1:
        parts.append(f"the value used for {rest[0]} doesn't match any number written in "
                     "the problem")
    elif rest:
        parts.append("the values used for " + ", ".join(rest)
                     + " don't match any number written in the problem")
    return "; ".join(parts)


# ---------------------------------------------------------------------------
# Given quantities the parse left out
# ---------------------------------------------------------------------------
# The check above asks "is every value the model used written in the problem?". This
# one asks the reverse: "did the parse use every quantity the problem gives?". A parse
# that silently drops a value answers a different problem. UGPhysics DEV, gemini parser:
# two balls (9.8 m/s at 30 degrees, 5.7 m/s at 60 degrees), the parse kept only the
# first, and the projectile card answered one ball's range under a Verified badge.
#
# A GIVEN QUANTITY is a number written with a unit this module reads (the strict unit
# table above, not sanity's "any letters" test: "2 balls" has no unit here). Left out,
# so that a doubt never costs a Verified badge:
#   * numbers with no unit (counts, labels, years, list numbering);
#   * number words ("one second" may be "the second ball") and harmonic words;
#   * percentages: a parse often turns "rises by 20%" into a factor of 1.2;
#   * a number right after a label word ("Example 6.14 A ball" is not 6.14 amperes),
#     a number ending in a dot ("2. A block": list numbering or a sentence end), and a
#     year-like integer glued to "s" ("the 1990s");
#   * a unit this module recognises but cannot convert (Fahrenheit, "m/furlong").
# A plain number inside a written expression (the 8 in "1/8 m") is not given on its own:
# the expression is.
#
# A given quantity is USED when one of its SI readings (5 cm -> 0.05; a Celsius reading
# as kelvin or as an interval) is within REL_TOL of
#   * any parsed known's value, whoever supplied it (model, constant, named object);
#   * any value the engine supplies itself: a constant ("g = 9.8 m/s^2" written in the
#     text, which the prompt says not to report) or a named object's value;
#   * twice or half a known (a diameter given, a radius used), its reciprocal or 2 pi
#     times either (a period given, a frequency or angular frequency used), or an
#     angle's value in radians;
#   * the sum or difference of it and another given quantity with the same unit
#     ("from 20 °C to 80 °C" used as a 60 K change).
# Repeated mentions of the same value count once. Same safety rules as the rest of this
# module: no eval, linear patterns, pure, nothing raises. Unlike check_grounding, the
# result holds short pieces of the problem text (the value and its unit), because the
# message must name them: keep it out of logs.
# ---------------------------------------------------------------------------
_LABEL_BEFORE = re.compile(
    r"(?:\b(?:example|problem|exercise|question|figure|table|section|chapter|equation"
    r"|part|step|case|item|page|number)\s{0,3}\.?"
    r"|\b(?:ex|prob|fig|sec|ch|eq|no)\.|#)\s{0,3}$",
    re.IGNORECASE)
_LATEX_LEFTOVER = re.compile(r"\\(?:times|cdot)|[{}]")
_SPACE_RUN = re.compile(r"\s+")
_SIG_FIGS = 4   # repeated mentions are the same value at this precision

GivenQuantity = namedtuple("GivenQuantity", "text unit values")


def _display(scan, start, core_end, end):
    """The written value and unit, tidied for a message: "5.7 m/s", "60°"."""
    def tidy(s):
        s = _LATEX_LEFTOVER.sub(lambda m: {"\\times": "×", "\\cdot": "·"}.get(m.group(0), ""), s)
        return _SPACE_RUN.sub(" ", s).strip()
    core, unit = tidy(scan[start:core_end]), tidy(scan[core_end:end])
    if unit.endswith(")") and unit.count(")") > unit.count("("):
        unit = unit[:-1]   # the power pattern takes a closing bracket: "(g=9.8 m/s^2)"
    unit = unit.replace(_MU + " ", _MU).replace(_MICRO + " ", _MICRO)
    if unit.startswith(("°", "º")):
        return core + unit, unit
    return f"{core} {unit}", unit


def given_quantities(problem_text):
    """Every quantity the problem gives with a unit, once per value, in text order, as
    GivenQuantity(text, unit, values): text is the value and unit as written ("5.7 m/s"),
    values the SI readings it allows. See the notes above for what is left out."""
    text = problem_text if isinstance(problem_text, str) else ""
    if not text:
        return []
    scan = _scan_copy(text)
    extras = [n for n in _extract_extras(scan) if n.only is None]
    spans = [(n.start, n.core_end) for n in extras]
    plain = [n for n in _numbers_in_scan(scan)
             if (scan[n.start].isdigit() or scan[n.start] == ".")
             and not any(lo <= n.start and n.core_end <= hi for lo, hi in spans)]
    out, seen = [], set()
    for num in sorted(plain + extras, key=lambda n: n.start):
        core = scan[num.start:num.core_end]
        if core.endswith(".") or _LABEL_BEFORE.search(scan, max(0, num.start - 16),
                                                      num.start):
            continue
        if _PERCENT.match(scan, num.core_end):
            continue
        unit = _unit(scan, num.core_end)
        if unit is None or not unit[0]:
            continue
        factors, celsius, end = unit
        if (scan[num.core_end:end] == "s" and core.isdigit()
                and 1000 <= int(core) <= 2999):
            continue    # "the 1990s"
        if celsius:
            values = (num.signed + _CELSIUS_OFFSET, num.value)
        else:
            values = tuple(num.value * f for f in factors)
        values = tuple(v for v in values if math.isfinite(v))
        if not values:
            continue
        key = tuple(sorted(float(f"{v:.{_SIG_FIGS}g}") for v in values))
        if key in seen:
            continue
        seen.add(key)
        shown, unit_text = _display(scan, num.start, num.core_end, end)
        out.append(GivenQuantity(shown, unit_text, values))
    return out


def _engine_values():
    """Values the engine supplies itself: the constant table and every named object."""
    vals = [v for v in CONSTANTS.values()]
    for obj in NAMED_OBJECTS.values():
        vals += list((obj.get("values") or {}).values())
    return [x for x in (_number(v) for v in vals) if x is not None]


def _readings(q):
    """What the parse may have made of a given quantity: its SI value, twice or half it
    (a diameter given, a radius used), its reciprocal and 2 pi times either (a period
    given, a frequency or angular frequency used), and radians for an angle."""
    out = []
    for c in q.values:
        out += [c, 2 * c, c / 2, _TWO_PI * c]
        if c:
            out += [1 / c, _TWO_PI / c]
        if q.unit.lower().startswith(("°", "º", "deg")):
            out.append(math.radians(c))
    return out


def _used(q, targets, given):
    if any(_close(r, t) for r in _readings(q) for t in targets):
        return True
    for other in given:    # "from 20 °C to 80 °C" used as a 60 K change
        if other is q or other.unit != q.unit:
            continue
        for c in q.values:
            for o in other.values:
                if any(_close(c - o, t) or _close(c + o, t) for t in targets):
                    return True
    return False


def unused_quantities(problem_text, knowns):
    """The quantities the problem gives with a unit that no parsed known uses, as written
    ("5.7 m/s"), in text order. [] when every given quantity is accounted for. Holds
    pieces of the problem text: for the student-facing message, never for logs."""
    given = given_quantities(problem_text)
    if not given:
        return []
    knowns = knowns if isinstance(knowns, dict) else {}
    targets = [x for x in (_number(v) for v in knowns.values()) if x is not None]
    targets += _engine_values()
    return [q.text for q in given if not _used(q, targets, given)]


def unused_reason(texts):
    """"the problem gives 5.7 m/s, but the parse did not use it", or "" for none."""
    texts = list(texts or [])
    if not texts:
        return ""
    if len(texts) == 1:
        return f"the problem gives {texts[0]}, but the parse did not use it"
    listed = ", ".join(texts[:-1]) + " and " + texts[-1]
    return f"the problem gives {listed}, but the parse did not use them"


# ---------------------------------------------------------------------------
# Knowns the solved card left out
# ---------------------------------------------------------------------------
# The rule above asks whether the PARSE used every given quantity. This one asks whether
# the CARD did. Shape (held-out checkpoint, 2026-12-13): a solenoid's length, radius and
# turns AND a current were parsed, the question asked for the stored energy, the parse
# asked for the inductance, and the inductance card answered from three of the four
# values. The current, written in the problem and parsed, went nowhere: the parse had
# misread what was asked. The caller (physics_mode.card_unused_knowns) picks the names:
# model-supplied knowns that are written in the problem and that the solved card does not
# take. This part only words the message.
def card_unused_names(knowns, grounding, used, skip=()):
    """Sorted names of knowns that are problem-given but not in `used` (the solved card's
    required_knowns). Problem-given means model-supplied AND written in the problem: a
    grounding entry with status "grounded" from the source phrase or the text. So
    constants (injected or restated), named-object fills, symbols and names in `skip`
    are never reported, nor a value within REL_TOL of a value the card does take (the
    same quantity under a second name)."""
    knowns = knowns if isinstance(knowns, dict) else {}
    grounding = grounding if isinstance(grounding, dict) else {}
    used = set(used or ())
    skip = used | set(CONSTANTS) | set(skip or ())
    used_values = [x for x in (_number(knowns[n]) for n in sorted(used, key=str)
                               if n in knowns) if x is not None]
    out = []
    for name in sorted(knowns, key=str):
        if name in skip:
            continue
        entry = grounding.get(name)
        if not (isinstance(entry, dict) and entry.get("status") == "grounded"
                and entry.get("basis") in ("source", "text")):
            continue
        v = _number(knowns[name])
        if v is None or any(_close(v, u) for u in used_values):
            continue
        out.append(name)
    return out


def known_display(problem_text, name, value):
    """ "I = 2000 A": the name and the value as the problem writes it, when a given
    quantity with a unit matches the value; else the bare number. Holds problem text:
    for the student-facing message, never for logs."""
    v = _number(value)
    if v is None:
        return str(name)
    for q in given_quantities(problem_text):
        if any(_close(v, c) for c in q.values):
            return f"{name} = {q.text}"
    return f"{name} = {v:g}"


def card_unused_reason(shown):
    """ "the problem gives I = 2000 A, but the formula used does not need it; check what
    is being asked", or "" for none. `shown` holds known_display() strings."""
    shown = list(shown or [])
    if not shown:
        return ""
    if len(shown) == 1:
        return (f"the problem gives {shown[0]}, but the formula used does not need it; "
                "check what is being asked")
    listed = ", ".join(shown[:-1]) + " and " + shown[-1]
    return (f"the problem gives {listed}, but the formula used does not need them; "
            "check what is being asked")


# ---------------------------------------------------------------------------
# The question word against the asked quantity
# ---------------------------------------------------------------------------
# Same solenoid shape: the question says "energy" and the parse asked for an inductance
# (unit H). The question part of the problem is the clause that starts at a question
# word (find, determine, calculate, what, how long, how far...) and runs to the end of
# its sentence or to the first word that starts a condition (when, if, after, using...).
# A clear quantity word in that clause names the unit the answer must have.
#
# Flagged only when the clause holds at least one such word, used as the thing asked
# for, and NO asked unknown has a unit any quantity word in the clause allows. Kept
# conservative, because a false alarm costs a correct Verified badge:
#   * a word used as part of a compound counts toward the allowed units but can never
#     raise the flag: "energy density", "force per unit area", "angular velocity",
#     "gravitational potential", "time constant", "the time at which"; nor can a word
#     that only describes something else ("the angle between the velocity vector...",
#     "the wavelength of the mode with a frequency of..."): see _PHRASE_MARK;
#   * a unit per length, area or volume (J/m^3, F/m) is allowed by its numerator's word
#     ("energy density" asked as u in J/m^3; "capacitance per metre" as F/m);
#   * no flag when an asked unknown has no glossary unit or is dimensionless, or when the
#     clause asks for a ratio, fraction, percentage, factor or count;
#   * "frequency" and "how fast" also allow rad/s; "how long" allows s and m.
# Same safety rules: linear patterns, pure, nothing raises. The result holds glossary
# names and fixed quantity words only, never problem text.
_QUESTION_START = re.compile(
    r"\b(?:find|determine|calculate|compute|evaluate|estimate|obtain|what"
    r"|how\s{1,3}(?:much|long|far|fast|high|large|big))\b", re.IGNORECASE)
_CLAUSE_CUT = re.compile(
    r"\b(?:when|whenever|where|if|while|after|before|until|once|given|assuming|assume"
    r"|using|since|because|ignoring|neglecting|provided|at\s{1,3}which|in\s{1,3}which"
    r"|for\s{1,3}which|such\s{1,3}that|so\s{1,3}that)\b", re.IGNORECASE)
_SENTENCE_END = re.compile(r"[.?!](?=\s|$)|\n\s{0,40}\n")
_CLAUSE_VETO = re.compile(
    r"\b(?:ratios?|fractions?|percent(?:age)?s?|factors?|how\s{1,3}many|number\s{1,3}of"
    r"|times)\b", re.IGNORECASE)
# (label, pattern, units the answer may have)
_QUANTITY_WORDS = (
    ("energy", r"energ(?:y|ies)", ("J",)),
    ("work", r"work", ("J",)),
    ("charge", r"charges?", ("C",)),
    ("time", r"time", ("s",)),
    ("how long", r"how\s{1,3}long", ("s", "m")),
    ("inductance", r"inductances?", ("H",)),
    ("capacitance", r"capacitances?", ("F",)),
    ("force", r"forces?", ("N",)),
    ("tension", r"tensions?", ("N",)),
    ("speed", r"speeds?", ("m/s",)),
    ("velocity", r"velocit(?:y|ies)", ("m/s",)),
    ("how fast", r"how\s{1,3}fast", ("m/s", "rad/s")),
    ("acceleration", r"accelerations?", ("m/s^2",)),
    ("frequency", r"frequenc(?:y|ies)", ("Hz", "rad/s")),
    ("distance", r"distances?", ("m",)),
    ("height", r"heights?", ("m",)),
    ("length", r"lengths?", ("m",)),
    ("how far", r"how\s{1,3}far", ("m",)),
    ("how high", r"how\s{1,3}high", ("m",)),
    ("power", r"power", ("W",)),
    ("resistance", r"resistances?", ("ohm",)),
    ("potential", r"potentials?", ("V",)),
    ("voltage", r"voltages?", ("V",)),
    ("current", r"currents?", ("A",)),
    ("magnetic field", r"magnetic\s{1,3}(?:field|induction)", ("T", "A/m")),
    ("mass", r"mass(?:es)?", ("kg",)),
    ("pressure", r"pressures?", ("Pa",)),
)
_QUANTITY = re.compile(
    r"\b(?:" + "|".join(f"({p})" for _, p, _ in _QUANTITY_WORDS) + r")\b", re.IGNORECASE)
# A word right after one of these is a compound, not the thing asked for.
_COMPOUND_BEFORE = re.compile(
    r"\b(?:angular|gravitational|resolving|magnifying|dispersive|emissive|chemical"
    r"|cent(?:er|re)\s{1,3}of)\s{1,3}$", re.IGNORECASE)
_COMPOUND_AFTER = re.compile(
    r"\s{0,3}(?:-\s{0,2}to\b|/|per\b|densit(?:y|ies)\b|flux\b|rates?\b|ratios?\b"
    r"|constants?\b|coefficients?\b|factors?\b|gradients?\b|conservation\b"
    r"|at\s{1,3}which\b|when\b|that\b|it\s{1,3}takes\b)", re.IGNORECASE)
# The last of these before a quantity word decides whether the word is the thing asked
# for: after a comma, "and", "or" or nothing it heads the asked phrase ("find the time of
# flight, the maximum height and the range"); after a preposition or a relative word it
# only describes something else ("the angle between the velocity vector and the ground",
# "the wavelength of the mode with a frequency of 320 Hz"). "the magnitude of" and "the
# value of" pass the word through.
_PHRASE_MARK = re.compile(
    r",|\b(?:and|or|of|between|with|on|in|at|for|to|from|by|through|into|onto|under|over"
    r"|along|across|about|during|near|inside|outside|around|within|without|like|which|that"
    r"|who|whose|than)\b", re.IGNORECASE)
_PASS_THROUGH_OF = re.compile(r"\b(?:magnitude|value|amount|size)\s{1,3}$", re.IGNORECASE)
_PER_GEOMETRY = ("m", "m^2", "m^3")
_UNIT_ALIASES = {_OMEGA: "ohm", _OHM_SIGN: "ohm", "Ohm": "ohm", "m/s²": "m/s^2"}


def _question_clauses(text):
    """The question clauses of `text`: from each question word to the end of its sentence
    or the first condition word, whichever comes first."""
    out, start = [], 0
    ends = [m.start() for m in _SENTENCE_END.finditer(text)] + [len(text)]
    for end in ends:
        sentence = text[start:end]
        start = end + 1
        for q in _QUESTION_START.finditer(sentence):
            cut = _CLAUSE_CUT.search(sentence, q.end())
            out.append(sentence[q.start():cut.start() if cut else len(sentence)])
    return out


def _heads_phrase(clause, start):
    """Is the quantity word at `start` the head of an asked phrase (see _PHRASE_MARK)?"""
    last = None
    for last in _PHRASE_MARK.finditer(clause, 0, start):
        pass
    if last is None:
        return True
    mark = last.group(0).lower()
    if mark in (",", "and", "or"):
        return True
    return mark == "of" and bool(_PASS_THROUGH_OF.search(clause, max(0, last.start() - 16),
                                                         last.start()))


def _asked_units(name):
    """The units a glossary variable may carry, or None when unknown or dimensionless."""
    from variable_glossary import GLOSSARY
    unit = (GLOSSARY.get(name) or {}).get("unit")
    if not isinstance(unit, str) or not unit.strip() or unit.strip() == "dimensionless":
        return None
    return [_UNIT_ALIASES.get(u.strip(), u.strip()) for u in unit.split(" or ")]


def _unit_allowed(unit, allowed):
    if unit in allowed:
        return True
    if "/" in unit:
        top, bottom = unit.split("/", 1)
        return bottom in _PER_GEOMETRY and top in allowed
    return False


def question_mismatch(problem_text, unknowns):
    """When the question's quantity word does not fit any asked unknown, returns
    {"words": [quantity words the question asks for], "asked": [[name, unit], ...]};
    else None. See the notes above for what is left out."""
    text = problem_text if isinstance(problem_text, str) else ""
    names = [u for u in (unknowns or []) if isinstance(u, str)]
    if not text or not names:
        return None
    units = {}
    for name in names:
        u = _asked_units(name)
        if u is None:
            return None
        units[name] = u
    scan = _scan_copy(text)
    asking, allowed = [], set()
    for clause in _question_clauses(scan):
        if _CLAUSE_VETO.search(clause):
            return None
        for m in _QUANTITY.finditer(clause):
            i = next(i for i, g in enumerate(m.groups()) if g is not None)
            label, _, word_units = _QUANTITY_WORDS[i]
            allowed.update(word_units)
            if (_COMPOUND_BEFORE.search(clause, max(0, m.start() - 24), m.start())
                    or _COMPOUND_AFTER.match(clause, m.end())
                    or not _heads_phrase(clause, m.start())):
                continue
            if label not in asking:
                asking.append(label)
    if not asking:
        return None
    if any(_unit_allowed(u, allowed) for us in units.values() for u in us):
        return None
    return {"words": asking, "asked": [[n, " or ".join(units[n])] for n in names]}


# Nouns that name the asked quantity clearly enough to CONFIRM a parse, though they never
# raise the flag above: card_unused_knowns stays quiet when the question already names
# what the card solved (a distractor given, not a misread question).
_CONFIRM_ONLY = (
    (r"wavelengths?", ("m",)), (r"radi(?:us|i)", ("m",)), (r"diameters?", ("m",)),
    (r"amplitudes?", ("m",)), (r"displacements?", ("m",)), (r"positions?", ("m",)),
    (r"range", ("m",)), (r"depths?", ("m",)), (r"widths?", ("m",)),
    (r"periods?", ("s",)), (r"temperatures?", ("K",)), (r"heat", ("J",)),
    (r"emf", ("V",)), (r"weights?", ("N", "kg")), (r"how\s{1,3}heavy", ("kg", "N")),
)
_CONFIRM = re.compile(
    r"\b(?:" + "|".join(f"({p})" for p, _ in _CONFIRM_ONLY) + r")\b", re.IGNORECASE)


def question_confirms(problem_text, unknowns):
    """True when a question clause names a quantity (any quantity word, in any use, or one
    of _CONFIRM_ONLY) whose unit fits an asked unknown: the parse read the question."""
    text = problem_text if isinstance(problem_text, str) else ""
    units = [u for n in (unknowns or []) if isinstance(n, str)
             for u in (_asked_units(n) or [])]
    if not text or not units:
        return False
    allowed = set()
    for clause in _question_clauses(_scan_copy(text)):
        for m in _QUANTITY.finditer(clause):
            i = next(i for i, g in enumerate(m.groups()) if g is not None)
            allowed.update(_QUANTITY_WORDS[i][2])
        for m in _CONFIRM.finditer(clause):
            i = next(i for i, g in enumerate(m.groups()) if g is not None)
            allowed.update(_CONFIRM_ONLY[i][1])
    return any(_unit_allowed(u, allowed) for u in units)


def question_reason(mismatch):
    """ "the question asks for energy, but the engine solved for L_self (H); check what
    is being asked", or "" for none."""
    if not isinstance(mismatch, dict) or not mismatch.get("words"):
        return ""
    words = list(mismatch["words"])
    said = words[0] if len(words) == 1 else ", ".join(words[:-1]) + " or " + words[-1]
    solved = ", ".join(f"{n} ({u})" for n, u in mismatch.get("asked") or [])
    return (f"the question asks for {said}, but the engine solved for {solved}; "
            "check what is being asked")


# ---------------------------------------------------------------------------
# Stated ratios the parse left out
# ---------------------------------------------------------------------------
# A relation written as a ratio is a given value too, though it has no unit for
# given_quantities() to see. Shape (held-out checkpoint): a damped oscillator whose two
# frequencies were related by a √3/2 ratio; the parse left the ratio out and the
# critical-damping card answered 8 where the truth was 4.
#
# A STATED RATIO is one of
#   * a number or small written expression followed by "times the / as / that / its"
#     or a comparative ("3 times larger", "√3/2 times the natural one");
#   * "twice / double / triple / thrice the (as, that, its...)";
#   * "half (of) the", "a third of", "two thirds of", "a quarter of", "three quarters of";
#   * a fraction or root expression followed by "of the / its" ("1/3 of the length").
# Left out: "twice as many" and "N times as often" (counts), "N times" not followed by
# one of those words ("bounces 3 times"), "the first / second / other half of", and
# "N times 10^k" (a power of ten, not a ratio).
#
# A stated ratio is USED when a parsed known is within REL_TOL of it, its reciprocal,
# twice or half it, 2 pi times either, its square or square root (either way up), or
# 1 - r / 1 + r ("loses a third" kept as 2/3, "3 times larger" as 4); or when the parse
# folded it into a value: two values (parsed knowns or given quantities) whose ratio is
# r, r^2 or sqrt(r), either way up. Same safety rules as the rest of this module. The
# display strings hold the ratio as written: for the student-facing message only.
_RATIO_DETERMINER = r"(?:the|its|their|that|those|his|her|this)\b"
_TIMES_AFTER = re.compile(
    r"\s{0,3}(?:\\\)|\\\])?\s{0,3}times\s{1,3}(?!as\s{1,3}(?:many|often)\b)"
    r"(?:" + _RATIO_DETERMINER + r"|as\b|larger\b|greater\b|smaller\b|bigger\b|higher\b"
    r"|lower\b|more\b|less\b|longer\b|shorter\b|heavier\b|lighter\b|faster\b|slower\b)",
    re.IGNORECASE)
_OF_AFTER = re.compile(r"\s{0,3}(?:\\\)|\\\])?\s{0,3}of\s{1,3}" + _RATIO_DETERMINER,
                       re.IGNORECASE)
_RATIO_WORD = re.compile(
    r"\b(?:(twice|double|triple|thrice)\s{1,3}(?!as\s{1,3}(?:many|often)\b)"
    r"(?=" + _RATIO_DETERMINER + r"|as\b)"
    r"|(one\s{1,3}half|half|(?:a|one)\s{1,3}third|two\s{1,3}thirds"
    r"|(?:a|one)\s{1,3}(?:quarter|fourth)|three\s{1,3}quarters)"
    r"\s{1,3}(?:of\s{1,3})?(?=" + _RATIO_DETERMINER + r"))", re.IGNORECASE)
_RATIO_WORD_VALUES = {"twice": 2.0, "double": 2.0, "triple": 3.0, "thrice": 3.0,
                      "half": 0.5, "third": 1 / 3, "thirds": 2 / 3, "quarter": 0.25,
                      "fourth": 0.25, "quarters": 0.75}
_HALF_PART = re.compile(r"\b(?:first|second|other|upper|lower|top|bottom|left|right|each"
                        r"|front|back|latter|former|last)\s{1,3}$", re.IGNORECASE)

StatedRatio = namedtuple("StatedRatio", "text values")


def stated_ratios(problem_text):
    """Every ratio the problem states, once per value, in text order, as
    StatedRatio(text, values): text is the ratio as written plus its connector ("√3/2
    times …"), values the readings it allows (both, for "3 times larger")."""
    text = problem_text if isinstance(problem_text, str) else ""
    if not text:
        return []
    scan = _scan_copy(text)
    low = scan.lower()
    if not any(w in low for w in ("times", "twice", "double", "triple", "thrice", "half",
                                  "third", "quarter", "fourth", " of ")):
        return []
    found = []   # (start, text, values)
    spans = []
    if any(mark in low for mark in ("/", "√", "π", "sqrt", "pi", "frac")):
        for m in _EXPRESSION.finditer(scan):
            num, den = ((m.group(1), m.group(2)) if m.group(1) is not None
                        else (m.group(3), m.group(6)))
            value = _term_value(num)
            if den is not None:
                d = _term_value(den)
                value = value / d if d and math.isfinite(d) else float("nan")
            spans.append((m.start(), m.end()))
            if not math.isfinite(value) or value <= 0 or value == 1:
                continue
            t = _TIMES_AFTER.match(scan, m.end())
            o = None if t else _OF_AFTER.match(scan, m.end())
            if t or o:
                shown = _SPACE_RUN.sub(" ", scan[m.start():m.end()]).strip()
                found.append((m.start(), f"{shown} {'times' if t else 'of'} …",
                              (value, value + 1) if t else (value,)))
    for num in _numbers_in_scan(scan):
        if any(lo <= num.start < hi for lo, hi in spans) or num.value in (0, 1):
            continue
        t = _TIMES_AFTER.match(scan, num.core_end)
        if not t or _TIMES_TEN.match(scan, num.core_end):
            continue
        shown = _SPACE_RUN.sub(" ", scan[num.start:num.core_end]).strip()
        found.append((num.start, f"{shown} times …", (num.value, num.value + 1)))
    for m in _RATIO_WORD.finditer(scan):
        if m.group(1):
            word, value = m.group(1), _RATIO_WORD_VALUES[m.group(1).lower()]
        else:
            word = _SPACE_RUN.sub(" ", m.group(2))
            last = word.lower().split()[-1]
            value = _RATIO_WORD_VALUES[last]
            if last == "half" and _HALF_PART.search(scan, max(0, m.start() - 12), m.start()):
                continue
        shown = _SPACE_RUN.sub(" ", m.group(0)).strip()
        found.append((m.start(), f"{shown} …", (value,)))
    out, seen = [], set()
    for _, shown, values in sorted(found):
        key = tuple(round(v, 6) for v in values)
        if key in seen:
            continue
        seen.add(key)
        out.append(StatedRatio(shown, values))
    return out


def _ratio_readings(r):
    out = [r, 2 * r, r / 2, _TWO_PI * r, r * r, math.sqrt(r)]
    out += [1 / x for x in out if x]
    if r < 1:
        out.append(1 - r)
    out.append(1 + r)
    return out


def _ratio_used(ratio, values):
    for r in ratio.values:
        if any(_close(x, t) for x in _ratio_readings(r) for t in values):
            return True
        folds = (r, r * r, math.sqrt(r))
        for i, a in enumerate(values):
            for j, b in enumerate(values):
                if i != j and b and any(_close(a / b, f) or _close(b / a, f) for f in folds):
                    return True
    return False


def unused_ratios(problem_text, knowns):
    """The ratios the problem states that no parsed known uses, as display strings
    ("√3/2 times …"), in text order. [] when every stated ratio is accounted for."""
    ratios = stated_ratios(problem_text)
    if not ratios:
        return []
    knowns = knowns if isinstance(knowns, dict) else {}
    values = [x for x in (_number(v) for v in knowns.values()) if x]
    for q in given_quantities(problem_text):
        values += [v for v in q.values if v]
    return [r.text for r in ratios if not _ratio_used(r, values)]


def ratio_reason(texts):
    """ "the problem states a ratio (√3/2 times …) that the parse did not use", or ""."""
    texts = list(texts or [])
    if not texts:
        return ""
    if len(texts) == 1:
        return f"the problem states a ratio ({texts[0]}) that the parse did not use"
    return ("the problem states ratios (" + "; ".join(texts)
            + ") that the parse did not use")
