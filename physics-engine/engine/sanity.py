"""
Physical-sense checks on a solved problem. Each one returns plain-language reasons, and
any reason keeps the answer off the Verified badge (physics_mode.review_reasons) and
out of Grade mode (server.api_parse).

These catch problems the solver can't: the algebra is right, but the problem itself
doesn't make physical sense, or a number was read without its unit. All three are plain
code, not model calls, so they can be tested and they don't change the parse prompt.

Decided 2026-12-09 for battery cases V003, V004, V005 and V012: show the answer under
Needs review with the reason, rather than refusing (refusing needs a new API state).
"""
import re

SPEED_OF_LIGHT = 299_792_458.0  # m/s, exact by definition

# Inputs that can never be negative, with a short name for the message. Zero is allowed
# (0 s is valid physics; battery V006). Left out on purpose because a sign is meaningful:
# velocities, accelerations, positions/displacements (x), signed charges (q, Q),
# voltages, currents, torque, temperature and energy CHANGES, heat and work.
# PHYSICS REVIEW: Prof. Sri to confirm this list.
NONNEGATIVE = {
    "t": "time", "s": "distance", "d": "distance", "t_flight": "time of flight",
    "m": "mass", "m1": "mass", "m2": "mass", "M": "mass",
    "mu": "friction coefficient", "k": "spring constant", "T": "tension or period",
    "KEi": "kinetic energy", "KEf": "kinetic energy",
    "R": "radius or resistance", "h": "altitude", "Re": "radius", "r": "distance or radius",
    "r_in": "radius", "r_out": "radius", "d_plane": "distance", "L": "length", "A": "area",
    "f": "frequency", "f_source": "frequency", "lambda_": "wavelength",
    "T_period": "period", "A_amp": "amplitude", "c_damp": "damping coefficient",
    "v_sound": "speed of sound", "n_harmonic": "harmonic number",
    "T_temp": "absolute temperature", "T_hot": "absolute temperature",
    "T_cold": "absolute temperature", "P": "pressure", "n_moles": "amount of substance",
    "c_specific": "specific heat", "L_latent": "latent heat", "efficiency": "efficiency",
    "q1_abs": "charge magnitude", "q2_abs": "charge magnitude", "q_abs": "charge magnitude",
    "R1": "resistance", "R2": "resistance", "R3": "resistance", "C": "capacitance",
    "B": "magnetic field magnitude", "E": "electric field magnitude", "F": "force magnitude",
}

# Units that mean "no unit to give": these are never flagged as missing a unit.
UNITLESS = {"dimensionless", ""}

# LaTeX in UGPhysics-style text: unit commands (\Omega, \mu, \circ...) count as a unit;
# every other command, spacing ("\ ", "\,") and brace or dollar sign is dropped.
_LATEX_UNIT = re.compile(r"\\(?:Omega|ohm|mu|micro|circ|degree|AA)(?![a-zA-Z])")
_LATEX = re.compile(r"\\[a-zA-Z]+|\\[ ,;:!]|[{}$~]")
_NUMBER = re.compile(r"(?<![\w.])[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")
_AFTER = re.compile(r"\s*([a-zA-Zµμ°Ω%^/*×]+)")
# English words that can follow a number without being its unit ("2.5 for 12").
_NOT_UNITS = {"for", "and", "to", "at", "of", "in", "from", "with", "is", "are", "the",
              "a", "an", "by", "on", "or", "then", "times", "after", "before", "until"}


def _has_unit(phrase):
    """True if some number in the phrase is followed by a unit (letters or a unit sign)."""
    text = _LATEX.sub(" ", _LATEX_UNIT.sub("u", phrase))
    for m in _NUMBER.finditer(text):
        after = _AFTER.match(text, m.end())
        # A capital "A" after a number is the ampere, not the article "a" ("I = 5 A").
        if after and (after.group(1) == "A" or after.group(1).lower() not in _NOT_UNITS):
            return True
    return False


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def negative_inputs(knowns, used):
    return [f"the {NONNEGATIVE[n]} ({n} = {knowns[n]:g}) can't be negative"
            for n in used if n in NONNEGATIVE and _is_number(knowns.get(n)) and knowns[n] < 0]


def missing_units(knowns, sources, used, injected, glossary):
    names = []
    for n in used:
        unit = (glossary.get(n) or {}).get("unit", "")
        phrase = sources.get(n) or ""
        if (n in injected or unit in UNITLESS or not _is_number(knowns.get(n))
                or not any(ch.isdigit() for ch in phrase)):
            continue  # constants, unitless values, symbols, "starts from rest"
        if not _has_unit(phrase):
            names.append(n)
    if not names:
        return []
    return [f"no unit was given for {', '.join(names)}, so SI units were assumed"]


def faster_than_light(knowns, answer, card, glossary):
    speeds = {n: v for n, v in (answer or {}).items()
              if card.output_units.get(n) == "m/s" and _is_number(v)}
    speeds.update({n: v for n, v in knowns.items()
                   if (glossary.get(n) or {}).get("unit") == "m/s" and _is_number(v)})
    fast = [n for n, v in speeds.items() if abs(v) > SPEED_OF_LIGHT]
    if not fast:
        return []
    return [f"{', '.join(sorted(fast))} would be faster than light, so classical formulas "
            "don't apply"]


def problems(card, parsed, answer):
    """Every physical-sense problem with this solved problem, or []."""
    from variable_glossary import GLOSSARY
    knowns = parsed.get("knowns") or {}
    used = [n for n in card.required_knowns if n in knowns]
    return (negative_inputs(knowns, used)
            + missing_units(knowns, parsed.get("sources") or {}, used,
                            parsed.get("injected") or {}, GLOSSARY)
            + faster_than_light(knowns, answer, card, GLOSSARY))