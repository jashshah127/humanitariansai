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
does not -- and a power of ten with no unit to justify it is never grounded.

What is deliberately NOT checked:
  * values the engine supplied itself (injected constants, named objects, word rules such
    as "from rest") and symbolic values -- the caller says which these are, through an
    explicit provenance map, never by guessing from variable names;
  * signs, which come from conventions (charges are magnitudes, directions are not the
    parser's job);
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

from variable_glossary import CONSTANTS, NAMED_OBJECTS, _found_objects

# Relative tolerance. 1% lets 9.81 stand for 9.8 and 2.54 cm for 0.0254 m; a power of
# ten is 900% off, so it can never pass.
REL_TOL = 0.01

# Origins that are not checked: the engine supplied the value, or there is no value.
EXEMPT_ORIGINS = ("constant", "named_object", "symbolic")

# Temperature DIFFERENCES: a Celsius interval equals a kelvin interval, so a number
# written in degrees C grounds these without the 273.15 offset.
INTERVAL_QUANTITIES = {"delta_T"}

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
# only Celsius readings use it (-10 °C is 263.15 K, not 283.15 K).
_Num = namedtuple("_Num", "start core_end value factors celsius signed")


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
    scan = _scan_copy(text)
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
            out.append(_Num(m.start(), core_end, magnitude, factors, celsius, signed))
        pos = max(end, m.end())
    return out


def _minus_before(text, start):
    """Is a minus sign (-, −, –) written right before the number at `start`? Not when the
    dash itself follows a letter or digit: "5-10 °C" is a range, not minus ten."""
    if start < 1 or text[start - 1] not in _MINUS_SIGNS[:3]:
        return False
    return start < 2 or not text[start - 2].isalnum()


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
    reading converts its SIGNED value (-10 °C -> 263.15 K); an interval uses the size."""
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


def _check_one(name, value, source, numbers, starts, phrases):
    v = _number(value)
    if v is None:
        return {"origin": "model", "status": "not_grounded", "code": "no_matching_number"}
    pool, basis = numbers, "text"
    if phrases is not None:
        in_phrase = _numbers_in(numbers, starts, phrases.spans(source))
        if in_phrase:   # a phrase with no number in it falls back to the whole text
            pool, basis = in_phrase, "source"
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
        {"origin": "model", "status": "grounded", "basis": "source"|"text"|"engine_constant"}
        {"origin": "model", "status": "not_grounded",
         "code": "no_matching_number"|"off_by_power_of_ten"}
    Entries hold no problem text, no phrase and no value."""
    text = problem_text if isinstance(problem_text, str) else ""
    sources = sources if isinstance(sources, dict) else {}
    provenance = provenance if isinstance(provenance, dict) else {}
    numbers = extract_numbers(text)
    starts = [n.start for n in numbers]
    phrases = _Phrases(text) if any(isinstance(s, str) and s.strip()
                                    for s in sources.values()) else None
    out = {}
    for name in sorted(knowns, key=str):
        origin = provenance.get(name)
        if origin in EXEMPT_ORIGINS:
            out[name] = {"origin": origin, "status": "exempt"}
            continue
        out[name] = _check_one(name, knowns[name], sources.get(name), numbers, starts,
                               phrases)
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


def reason_text(names):
    """Short student-facing reason naming the quantities, e.g.
    "the value used for t doesn't match any number written in the problem"."""
    names = list(names)
    if len(names) == 1:
        return f"the value used for {names[0]} doesn't match any number written in the problem"
    return ("the values used for " + ", ".join(names)
            + " don't match any number written in the problem")
