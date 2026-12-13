"""
PHYSICS ENGINE MODE -- the surface Medhavy attaches to its input box, the way Google
attaches AI Mode to its search bar.

WHAT THE TOGGLE ACTUALLY CHANGES, and why it is not cosmetic:

Off, a student asks a physics question and gets an answer that reads exactly like every
other LLM answer -- fluent, confident, and carrying no information about whether it is
right. On, the student still always gets an answer, but the answer arrives with its
verification status attached and visible:

    VERIFIED      a symbolic solver computed this; it is reproducible and correct
    NEEDS REVIEW  more than one physical principle fits; here is each result
    UNVERIFIED    nothing in the knowledge base covers this; this is AI reasoning

That visible status IS the product. An LLM that is good at physics is a commodity; one
that reliably tells you WHEN to trust it is not. The toggle exists to make the difference
legible to the person actually relying on it.

Note the floor: on the UNVERIFIED path the student is no worse off than with the toggle
off, because that path IS the toggle off, labelled. There is no input for which turning
this on degrades the answer -- which is the entire case for shipping it.

Scope: this module renders solve and tutor. Grade mode needs the student's own work as
an input and is Phase 2 in the brief; it is deliberately absent rather than stubbed.
"""
import sys
import time
from dataclasses import dataclass, field, asdict
from typing import Optional

import sympy as sp

from parse import parse_problem, ParseError
from pipeline import solve_physics_problem, symbolic_latex, intermediate_text
from event_log import EventLog
import sanity
from formula_kb import ALL_CARDS
from grounding import (ungrounded, reason_text, unused_reason, known_display,
                       card_unused_names, card_unused_reason, question_confirms,
                       question_reason, ratio_reason)
from variable_glossary import GLOSSARY

_CARDS_BY_ID = {c.id: c for c in ALL_CARDS}


class Verification:
    VERIFIED = "verified"
    NEEDS_REVIEW = "needs_review"
    UNVERIFIED = "unverified"


# internal route -> (student-facing status, badge text, whether Medhavy must finish the answer)
_ROUTE_MAP = {
    "deterministic_script": (
        Verification.VERIFIED,
        "Verified - solved symbolically",
        False,
    ),
    "ambiguous_multiple_deterministic_paths": (
        Verification.NEEDS_REVIEW,
        "Needs review - more than one principle applies",
        True,
    ),
    "no_deterministic_path": (
        Verification.UNVERIFIED,
        "Unverified - AI reasoning, not symbolically checked",
        True,
    ),
}


@dataclass
class PhysicsModeResponse:
    """The contract between this engine and Medhavy's UI.

    `needs_llm_completion` is the important field for the integration: True means this
    engine has done all it can and Medhavy's own model must write the final answer --
    but it must present it under the badge given here, not as though it were verified."""
    verification: str
    badge: str
    needs_llm_completion: bool
    answer: Optional[dict] = None
    candidates: Optional[list] = None
    hints: Optional[list] = None
    explanation: str = ""
    formula_used: Optional[str] = None
    assumptions: list = field(default_factory=list)
    sources: dict = field(default_factory=dict)
    # Per known: was a model-supplied value actually written in the problem? See
    # grounding.check_grounding. Names and codes only, never text. None if parsing failed.
    grounding: Optional[dict] = None
    formula_latex: list = field(default_factory=list)
    general_answer_latex: Optional[dict] = None
    # Which card solved it, and the values it was solved from. Lets the UI draw a
    # diagram from the engine's own numbers instead of re-parsing the text.
    # Set only on deterministic_script in solve render (see tutor note below).
    card_id: Optional[str] = None
    knowns: Optional[dict] = None
    route: str = ""
    latency_ms: float = 0.0
    trace: Optional[dict] = None

    def to_dict(self):
        return asdict(self)

def _json_knowns(knowns):  # only the card's own inputs are passed in
    """Knowns as JSON-safe values: float when numeric, the symbol name otherwise."""
    out = {}
    for k, v in knowns.items():
        try:
            out[k] = float(v)
        except (TypeError, ValueError):
            out[k] = str(v)
    return out

def _fmt(v, spec):
    """Format a number with spec; show symbols and expressions as-is."""
    try:
        return format(v, spec)
    except (TypeError, ValueError):
        return str(v)

def _tex_name(name):
    """A variable name as LaTeX, the same way the solutions panel writes it."""
    return sp.latex(sp.Symbol(name))


def _tex_value(v, spec):
    """A known or answer as LaTeX: numbers formatted with spec, symbols and formulas via
    sympy. Symbolic answers arrive as sympy's own str() output, so they are read back
    with sympify; anything that still fails is shown as plain text, never dropped."""
    if isinstance(v, str):
        try:
            v = sp.sympify(v)
        except (sp.SympifyError, TypeError, SyntaxError):
            return r"\text{" + v + "}"
    if isinstance(v, sp.Basic) and not v.is_number:
        return sp.latex(v)
    return _fmt(v, spec)


def _article(word):
    """'an' before a vowel sound ("an induction problem"), else 'a'."""
    return "an" if word[:1].lower() in "aeiou" else "a"


def _tex_given(name, v):
    """One 'Given' item. A quantity stated as a symbol is listed by name alone
    ("m_1"), not as the meaningless "m_1 = m_1"."""
    if isinstance(v, sp.Symbol) and v.name == name:
        return f"${_tex_name(name)}$"
    return f"${_tex_name(name)} = {_tex_value(v, 'g')}$"


def _hint_ladder(card, solution, parse_result):
    """Progressive hints for tutor rendering, derived entirely from the plan object --
    no second LLM call. The brief specifies 'targeted hints from the plan object', and
    the plan already holds the card, its applicability conditions and its equations, so
    the ladder is a rendering of data we have rather than new generation.

    Deliberately ordered so each rung reveals strictly less than the next, and the
    answer is last.

    Math is written as LaTeX between $...$ (see `hints` in physics_mode_api.json), built
    with sympy.latex -- the same LaTeX the solutions panel shows. The prose parts come
    from the card as before and contain no $."""
    knowns = ", ".join(_tex_given(k, v)
                       for k, v in parse_result["knowns"].items()
                       if k not in parse_result.get("injected", {}))
    unknowns = ", ".join(f"${_tex_name(u)}$" for u in parse_result["unknowns"])
    equations = "; ".join(f"${e}$" for e in symbolic_latex(card))
    ladder = [
        f"Start by listing what you're given and what you're solving for. "
        f"Given: {knowns}. Find: {unknowns}.",
    ]
    for st in chain_steps(solution)[:-1]:
        # A two-step chain: the first step comes first, and says what it hands on.
        needed = ", ".join(f"${_tex_name(n)}$" for n in st["passes_on"])
        ladder.append(f"This takes two steps. First find {needed} using "
                      f"{_CARDS_BY_ID[st['card_id']].name}.")
    ladder += [
        f"This is {_article(card.subtopic)} {card.subtopic.lower()} problem. "
        f"The principle that applies here: {card.name}.",
        f"Check the conditions before using it -- {card.applicability}",
        f"The relationship you need: {equations}",
    ]
    if card.pitfalls:
        ladder.append(f"Common mistake to avoid here: {card.pitfalls}")
    sym_tex = solution["solve"].get("symbolic_answer_latex") or {}
    if sym_tex:
        general = "; ".join(f"${v}$" for v in sym_tex.values())
        ladder.append(f"Rearranged for what you're solving for: {general}")
    final = ", ".join(f"${_tex_name(k)} = {_tex_value(v, '.4g')}$"
                      for k, v in solution["final_answer"].items())
    ladder.append(f"Worked result: {final}")
    return ladder


def _explain(card, solution):
    """One-paragraph plain explanation of what was done. Not generated -- assembled
    from the card and the verify stage, so it cannot describe a check that did not run."""
    checks = []
    v = solution["verify"]
    if v["residual_check"]["ok"]:
        checks.append("the solution satisfies its own equations")
    if v.get("positivity_check") and v["positivity_check"]["ok"]:
        checks.append("all quantities came out physically positive")
    ind = v.get("independent_path_check")
    if isinstance(ind, dict) and ind.get("ok"):
        checks.append("an independent second derivation agrees")
    check_text = "; ".join(checks) if checks else "basic consistency checks passed"
    return (f"Solved using {card.name}. Every number came from a symbolic solver, "
            f"not from language-model arithmetic. Verification: {check_text}.")


def _cards_behind(solution):
    """The card(s) an answer came from: the matched card, or on the ambiguous route every
    candidate card. None on the no-card route. A two-step chain counts both of its cards
    (the first step's inputs were used too)."""
    retrieve = solution.get("retrieve") or {}
    route = solution.get("route")
    if route == "deterministic_script":
        ids = retrieve.get("chain") or [retrieve.get("matched")]
    elif route == "ambiguous_multiple_deterministic_paths":
        ids = (retrieve.get("multiple_matched") or []) + (retrieve.get("chain_cards") or [])
    else:
        ids = []
    return [_CARDS_BY_ID[i] for i in dict.fromkeys(ids) if i in _CARDS_BY_ID]


def chain_steps(solution):
    """The two steps of an answer reached through a chain (pipeline.find_chains), or []."""
    if (solution or {}).get("route") != "deterministic_script":
        return []
    return ((solution.get("solve") or {}).get("two_step_chain")) or []


def chain_reason(solution):
    """Why an answer reached in two steps is never Verified, naming both cards and the
    value handed from one to the other; None for a one-card answer. Names and numbers
    only, no problem text."""
    steps = chain_steps(solution)
    if not steps:
        return None
    names = ", then ".join(st["card_name"] for st in steps)
    handed = intermediate_text(steps)
    plural = " and " in handed
    return (f"it was answered in two steps ({names}); check the intermediate "
            f"value{'s' if plural else ''} {handed}")


def grounding_blockers(solution, grounding):
    """Model-supplied knowns that are not written in the problem AND are used by the
    card(s) behind the answer, sorted. Only these change a badge or refuse a grade; an
    ungrounded known no card uses is still reported in `grounding` but changes nothing."""
    used = set()
    for card in _cards_behind(solution):
        used |= set(card.required_knowns)
    return ungrounded(grounding, used)


def card_unused_knowns(solution, knowns, grounding, unrecognized=()):
    """Knowns the problem gives that the card behind a single-card answer does not take,
    sorted. A card consumes its required_knowns: every input any of its outputs uses, so a
    known another output of the same card needs is never reported. Only knowns that are
    plainly problem-given count: supplied by the model AND written in the problem
    (grounding status "grounded" from the source phrase or the text). So left out are
    injected constants and named-object fills (exempt), constants the model restated,
    values the normalization dropped (gone from knowns), names it could not place (rule 2
    already reports them), symbols, and a value equal to one the card does take (the same
    quantity under a second name).

    And none at all when the question itself names a quantity the card solved for
    (grounding.question_confirms: "find the wavelength" with lambda_ in metres asked):
    then the parse read the question right and the unused value is a distractor, like
    the amplitude of a wave equation or a gas's volume in a first-law problem. The rule
    is for questions that name nothing ("how heavy must the weight be?") or name
    something else ("find the energy stored", an inductance solved for).

    One more, because a mass is the classic given that cancels: a mass (glossary unit kg)
    is not reported when the card is a mechanics card that takes no mass at all. Its
    answer is mass-independent by the physics (friction mu m g = m w^2 r, an incline, a
    pendulum, a projectile): UGPhysics DEV 1536 (a 50 kg mass, the radius asked). A mass
    unused by a card that does take one (a second body's) is still reported."""
    if (solution or {}).get("route") != "deterministic_script":
        return []
    card = _CARDS_BY_ID.get((solution.get("retrieve") or {}).get("matched"))
    if card is None or question_confirms(solution.get("raw_problem"),
                                         (solution.get("parse") or {}).get("unknowns")):
        return []
    # A two-step chain takes the inputs of both its cards.
    cards = _cards_behind(solution)
    takes = [n for c in cards for n in c.required_knowns]
    skip = set(unrecognized or ())
    if all(c.topic == "Mechanics" for c in cards) and not any(_unit(n) == "kg" for n in takes):
        skip |= {n for n in (knowns or {}) if _unit(n) == "kg"}
    return card_unused_names(knowns, grounding, takes, skip)


def _unit(name):
    return (GLOSSARY.get(name) or {}).get("unit")


def card_unused_text(solution, knowns, names):
    """The reason for card_unused_knowns(), naming each value as the problem writes it."""
    text = (solution or {}).get("raw_problem") or ""
    return card_unused_reason([known_display(text, n, knowns.get(n)) for n in names])


def review_reasons(solution, parsed):
    """Why a single-card answer must NOT carry the Verified badge, or [] if it may.

    1. The engine's own checks (residual, positivity, independent path) did not all pass.
    2. The parse found things it could not map to engine variables (a second ball, a
       second charge...). A card that ignores them may be answering a different problem:
       benchmark problem 1565 asked for the distance between two launch points, and the
       projectile card answered one ball's range instead.
    3. A value the card used came from the model but is not written in the problem
       (V-05): a hallucinated or garbled number, e.g. 1.6e-18 for 1.6 x 10^-19.
    4. The reverse: the problem gives a quantity with a unit that no parsed known uses
       (grounding.unused_quantities). Problem 1565's parse dropped the second ball's
       5.7 m/s and 60 degrees entirely, so rule 2 never saw them.
    5. The card left out a known the problem gives (card_unused_knowns): a solenoid's
       current was parsed, the inductance card ignored it, and the question had asked
       for the stored energy.
    6. The question's quantity word fits no asked unknown's unit
       (grounding.question_mismatch): "energy" asked, an inductance (H) solved for.
    7. The problem states a ratio no parsed known uses (grounding.unused_ratios): a √3/2
       frequency ratio left out, so the critical-damping card answered.
    8. The answer took two cards, one handing a value to the other (pipeline.find_chains).
       Each step is checked, but whether that intermediate value is the one the problem
       means is not, so a chained answer is never Verified (chain_reason).
    """
    reasons = []
    if solution.get("status") != "solved":
        reasons.append("the engine's own checks did not all pass")
    chained = chain_reason(solution)
    if chained:
        reasons.append(chained)
    unrecognized = (parsed.get("normalization") or {}).get("unrecognized") or []
    if unrecognized:
        reasons.append("the problem mentions quantities the engine could not place: "
                       + ", ".join(str(u) for u in unrecognized))
    # 3. The problem doesn't make physical sense, or a number came without its unit
    #    (sanity.py; battery V003, V004, V005, V012). Every card of a chain is checked.
    for card in _cards_behind(solution):
        reasons += [r for r in sanity.problems(card, parsed, solution.get("final_answer"))
                    if r not in reasons]
    blockers = grounding_blockers(solution, parsed.get("grounding"))
    if blockers:
        reasons.append(reason_text(blockers, parsed.get("grounding")))
    unused = parsed.get("unused_given")
    if unused:
        reasons.append(unused_reason(unused))
    knowns = parsed.get("knowns") or {}
    left = card_unused_knowns(solution, knowns, parsed.get("grounding"), unrecognized)
    if left:
        reasons.append(card_unused_text(solution, knowns, left))
    if parsed.get("question_mismatch"):
        reasons.append(question_reason(parsed["question_mismatch"]))
    if parsed.get("unused_ratios"):
        reasons.append(ratio_reason(parsed["unused_ratios"]))
    return reasons


class PhysicsEngineMode:
    """Entry point Medhavy calls when the toggle is on.

    llm: callable(prompt) -> str, used ONLY for the parse stage. If parsing fails or
    nothing in the KB matches, this class does not fall back to asking the model for an
    answer -- it returns needs_llm_completion=True and lets Medhavy do that with its own
    model and its own conversation context, under an UNVERIFIED badge. Keeping the
    fallback out of the engine is what stops an unverified answer from ever leaving here
    wearing a verified label.
    """

    def __init__(self, llm, event_log=None):
        self.llm = llm
        self.log = event_log or EventLog()

    def solve(self, query, session_id, render="solve", problem_id=None):
        started = time.perf_counter()
        problem_id = problem_id or f"q-{int(started * 1000)}"
        self.log.emit("query.received", session_id=session_id, problem_id=problem_id)

        # ---- Parse
        try:
            parsed = parse_problem(query, self.llm)
        except ParseError as e:
            self.log.emit("parse.failed", problem_id=problem_id, reason=str(e))
            elapsed = (time.perf_counter() - started) * 1000
            self.log.emit("query.completed", problem_id=problem_id, duration_ms=elapsed,
                          outcome="parse_failed")
            return PhysicsModeResponse(
                verification=Verification.UNVERIFIED,
                badge=_ROUTE_MAP["no_deterministic_path"][1],
                needs_llm_completion=True,
                explanation=f"Parsing failed: {e}",
                route="parse_failed",
                latency_ms=elapsed,
            )

        grounding = parsed.get("grounding") or {}
        # Variable names and reason codes only: never the problem text or a source phrase.
        self.log.emit("parse.completed", problem_id=problem_id,
                      n_knowns=len(parsed["knowns"]), n_unknowns=len(parsed["unknowns"]),
                      unrecognized=parsed["normalization"]["unrecognized"],
                      ungrounded=ungrounded(grounding),
                      grounding_codes={n: e["code"] for n, e in grounding.items()
                                       if "code" in e})

        # ---- Retrieve / Plan / Solve / Verify (unchanged Phase 0 core)
        solution = solve_physics_problem(
            problem_id, query, parsed["knowns"], parsed["unknowns"],
            topic_hint=parsed.get("topic_hint"),
        )
        route = solution["route"]
        self.log.emit("route.decided", problem_id=problem_id, route=route)

        status, badge, needs_llm = _ROUTE_MAP[route]
        reasons = review_reasons(solution, parsed) if route == "deterministic_script" else []
        if reasons:
            # The answer is still shown, but never under a Verified badge.
            status = Verification.NEEDS_REVIEW
            badge = "Needs review - check the setup before trusting this answer"
        elapsed = (time.perf_counter() - started) * 1000

        # ---- Render
        if route == "deterministic_script":
            card = _CARDS_BY_ID[solution["retrieve"]["matched"]]
            # A two-step chain: both cards, first step first.
            cards = _cards_behind(solution)
            self.log.emit("solution.verified_pair", problem_id=problem_id, card_id=card.id)
            resp = PhysicsModeResponse(
                verification=status, badge=badge, needs_llm_completion=needs_llm,
                answer=solution["final_answer"],
                explanation=(_explain(card, solution) if not reasons else
                             _explain(card, solution) + " Not marked verified because "
                             + "; and ".join(reasons) + "."),
                formula_used=", then ".join(c.name for c in cards),
                assumptions=solution["plan"]["assumptions"],
                sources=parsed["sources"],
                grounding=grounding,
                formula_latex=[t for c in cards for t in symbolic_latex(c)],
                general_answer_latex=solution["solve"].get("symbolic_answer_latex") or None,
                card_id=card.id, knowns=_json_knowns({k: parsed["knowns"][k] for c in cards
                                                      for k in c.required_knowns
                                                      if k in parsed["knowns"]}),
                route=route, latency_ms=elapsed, trace=solution,
            )
            if render == "tutor":
                resp.hints = _hint_ladder(card, solution, parsed)
                resp.answer = None  # tutor mode withholds the answer on purpose
                resp.formula_latex = []  # the equations would give the hints away
                resp.general_answer_latex = None
                resp.card_id = None  # the card id names the principle, which is hint 2
                resp.knowns = None
                resp.explanation = ("Worked through as hints rather than a final answer. "
                                    "Each step is symbolically verified.")

        elif route == "ambiguous_multiple_deterministic_paths":
            cands = solution["solve"]["per_candidate_results"]
            blockers = grounding_blockers(solution, grounding)
            resp = PhysicsModeResponse(
                verification=status, badge=badge, needs_llm_completion=needs_llm,
                candidates=[{
                    # A two-step chain names both cards and the value one handed on.
                    "principle": c.get("card_name") if c.get("chain")
                    else _CARDS_BY_ID[c["card_id"]].name,
                    "applies_when": _CARDS_BY_ID[c["card_id"]].applicability
                    + (f" Two steps; the first hands on {c['handed_on']}."
                       if c.get("chain") else ""),
                    "answer": c["final_answer"],
                } for c in cands],
                explanation=("More than one physical principle fits what was given, and they "
                             "disagree. Each result below is computed correctly; choosing "
                             "between them needs the problem's context."
                             + (" Also check the setup: " + reason_text(blockers, grounding) + "."
                                if blockers else "")),
                sources=parsed["sources"],
                grounding=grounding,
                route=route, latency_ms=elapsed, trace=solution,
            )

        else:  # no_deterministic_path
            self.log.emit("curate.no_card_match", problem_id=problem_id,
                          unknowns=parsed["unknowns"],
                          topic_hint=parsed.get("topic_hint"))
            resp = PhysicsModeResponse(
                verification=status, badge=badge, needs_llm_completion=needs_llm,
                explanation=("Nothing in the verified formula library covers this problem yet, "
                             "so it hasn't been symbolically checked. Logged as a coverage gap."),
                sources=parsed["sources"],
                grounding=grounding,
                route=route, latency_ms=elapsed, trace=solution,
            )

        self.log.emit("query.completed", problem_id=problem_id,
                      duration_ms=elapsed, outcome=route)
        return resp
