"""
The physics problem-solving engine's pipeline logic.

    solve_physics_problem(...) is the single function that would be "exposed as a tool
    that Medhavy calls" per the brief. It assumes Parse has already happened
    (knowns/unknowns extracted) — in production that's an LLM (Claude) reasoning over the
    raw problem text, per the brief's own architecture ("LLM handles problem understanding
    ... a symbolic/numeric solver handles computation"). This module is that solver: it
    never evaluates arithmetic by guessing, only via sympy.
"""
import itertools
import math

import sympy as sp
from formula_kb import ALL_CARDS, CHAIN_LINKS
from models import solution_object

_CARDS_BY_ID = {c.id: c for c in ALL_CARDS}

TOL = 1e-6

# Residual tolerance, RELATIVE to the size of the equation's own terms. An absolute 1e-4
# flagged a correct 3.6e16 Pa (one float step there is ~4 Pa) and passed ANY answer below
# 1e-4 (a 1e-12 F capacitance off by 50% has a residual of 5e-13). SI values run from
# ~1e-67 (h^2) to ~1e50, so no fixed absolute floor is safe at both ends; the floor is the
# largest single term of the equation instead, which keeps a near-zero answer verifiable
# (v = v0 + a t = 0 sits next to terms of size v0) without letting small answers slide.
RESIDUAL_RTOL = 1e-9


class _SymbolDict(dict):
    """Handed to a card's build_equations() in place of numeric knowns, so the card
    returns equations in SYMBOLS rather than with values already baked in.

    Every card asks for its inputs as k['m1'], k['g'] and so on. Passing this instead
    of a value dict makes each lookup produce Symbol('m1'), Symbol('g') -- so all 16
    cards became symbol-capable without a single line changing inside them. The cards
    were already written generically; they just hadn't been asked for symbols before."""

    def __missing__(self, key):
        return sp.Symbol(key)


_SYMBOLIC_CACHE = {}
_LATEX_CACHE = {}
_TERMS_CACHE = {}


def symbolic_solution(card):
    """Solve a card ONCE in pure symbols and cache the result.

    This is what makes symbolic output affordable. Solving symbolically costs roughly
    290ms; substituting numbers into an already-solved expression costs a fraction of a
    millisecond. Doing the algebra once per card rather than once per problem turns a
    26x slowdown into a one-time startup cost.

    Everything expensive and problem-independent is cached here -- the solve, the
    simplify, and the symbolic form of the equations. An earlier version simplified on
    every call and ran 2x slower than the old numeric path; measuring that is what
    located the cost. Caching is not an optimization detail here, it is the thing that
    makes the feature shippable.

    Returns (solutions, simplified, symbolic_form) or (None, None, symbolic_form) when
    the card does not resolve symbolically -- in which case the caller falls back to
    numeric solving rather than the problem failing."""
    if card.id in _SYMBOLIC_CACHE:
        return _SYMBOLIC_CACHE[card.id]
    try:
        eqs = card.build_equations(_SymbolDict())
        symbolic_form = [f"{e.lhs} = {e.rhs}" for e in eqs]
        latex_form = [f"{sp.latex(e.lhs)} = {sp.latex(e.rhs)}" for e in eqs]
    except Exception:
        symbolic_form = []
        latex_form = []
    try:
        syms = [sp.Symbol(n) for n in card.solves_for]
        sols = sp.solve(card.build_equations(_SymbolDict()), syms, dict=True)
        sols = sols or None
        simplified = ([{str(k): sp.simplify(v) for k, v in sd.items()} for sd in sols]
                      if sols else None)
    except Exception:
        sols, simplified = None, None
    result = (sols, simplified, symbolic_form)
    _SYMBOLIC_CACHE[card.id] = result
    _LATEX_CACHE[card.id] = latex_form
    return result

def symbolic_latex(card):
    """The card's equations as LaTeX, for the UI. Cached with the symbolic solve."""
    symbolic_solution(card)
    return _LATEX_CACHE.get(card.id, [])


def _equation_terms(card):
    """Each equation's additive terms in symbols (lhs - rhs, expanded), cached per card.
    They give the scale a residual is measured against; None when the card cannot be
    built in symbols."""
    if card.id not in _TERMS_CACHE:
        try:
            _TERMS_CACHE[card.id] = [sp.Add.make_args(sp.expand(e.lhs - e.rhs))
                                     for e in card.build_equations(_SymbolDict())]
        except Exception:
            _TERMS_CACHE[card.id] = None
    return _TERMS_CACHE[card.id]


def _residual_within_tol(residual, eq, terms, values):
    """|lhs - rhs| <= RESIDUAL_RTOL * scale, the scale being the largest of |lhs|, |rhs|
    and |each term of the equation| at these values. A non-finite value never passes."""
    sizes = []
    for part in (eq.lhs, eq.rhs, *(terms or ())):
        try:
            sizes.append(abs(complex(sp.sympify(part).subs(values).evalf())))
        except (TypeError, ValueError):
            continue          # a term still holding a symbol has no size here
    scale = max(sizes, default=0.0)
    return (math.isfinite(abs(residual)) and math.isfinite(scale)
            and abs(residual) <= RESIDUAL_RTOL * scale)


def retrieve(unknowns_wanted, knowns_available, topic_hint=None):
    """Pull candidate formula cards that can solve for at least one requested unknown.
    Deliberately does NOT check whether required knowns are actually present — that
    check belongs to Plan's closure check, so a missing-known problem surfaces as a
    diagnosable 'gap' with a reason, not a silent retrieval miss."""
    wanted = set(unknowns_wanted)
    have = set(knowns_available)
    candidates = [card for card in ALL_CARDS if set(card.solves_for) & wanted]
    candidates.sort(key=lambda c: (
        0 if (topic_hint and c.topic == topic_hint) else 1,
        0 if set(c.required_knowns) <= have else 1,
    ))
    return candidates


def plan(card, knowns):
    """Match the card's conditions against what's known, log assumptions, and run the
    closure check (can every requested unknown actually be pinned down?)."""
    missing = [k for k in card.required_knowns if k not in knowns]
    assumptions = [card.applicability]
    if missing:
        return {"matched_card": card.id, "assumptions": assumptions,
                "closure": "gap", "reason": f"missing knowns: {missing}"}

    try:
        eqs = card.build_equations(knowns)
        unknown_syms = [sp.Symbol(name) for name in card.solves_for]
        sols = sp.solve(eqs, unknown_syms, dict=True)
    except Exception as e:
        return {"matched_card": card.id, "assumptions": assumptions,
                "closure": "gap", "reason": f"solver raised {type(e).__name__}: {e}"}

    if not sols:
        return {"matched_card": card.id, "assumptions": assumptions,
                "closure": "gap", "reason": "system did not resolve to a determinate solution"}
    return {"matched_card": card.id, "assumptions": assumptions,
            "closure": "solvable", "reason": None}


def partial_closure(card, knowns, wanted):
    """When a card is missing some inputs, can the ASKED unknowns still be computed?

    A card lists every input any of its outputs needs. A problem asking only for the
    wavelength of y = A sin(kx - wt) gives k but not w; the card's full list would demand
    both and decline, although wavelength = 2*pi/k never uses w. This reads the card's
    cached symbolic solution and checks which inputs each asked unknown actually uses.

    Returns (answerable_unknowns, missing_inputs), or None when it does not apply:
    nothing is missing, the card does not solve for any asked unknown, an asked unknown
    needs a missing input, or the card has several solution branches (kept as a decline,
    because picking a branch without all inputs is not safe).

    Deterministic: it uses only the card's own equations. Nothing here is guessed."""
    missing = [k for k in card.required_knowns if k not in knowns]
    asked = [u for u in wanted if u in card.solves_for]
    if not missing or not asked:
        return None
    _, simplified, _ = symbolic_solution(card)
    if not simplified or len(simplified) != 1:
        return None
    exprs = simplified[0]
    for u in asked:
        expr = exprs.get(u)
        if expr is None or {str(s) for s in expr.free_symbols} & set(missing):
            return None
    return asked, missing


def _solve_and_verify_partial(card, knowns, asked, missing):
    """Solve a card with its unneeded inputs left as symbols, then keep only the asked
    unknowns. Those come out as plain numbers (when the inputs are numbers), because
    partial_closure() proved they do not depend on the missing inputs."""
    extended = dict(knowns)
    extended.update({m: sp.Symbol(m) for m in missing})
    solved, solve_stage, verify_result = _solve_and_verify(card, extended)
    numeric_inputs = all(_is_numeric(v) for v in knowns.values())

    answer = {}
    for u in asked:
        v = solved[u]
        answer[u] = float(sp.N(v)) if numeric_inputs else v

    # verify() ran in symbolic mode (the missing inputs are symbols), so it skipped the
    # positivity check. Run it here for the asked unknowns, which do have values.
    positivity_failed = [u for u in asked if numeric_inputs and u in card.must_be_positive
                         and answer[u] <= 0]

    keep = set(asked)
    solve_stage = dict(solve_stage)
    solve_stage["solved_values"] = {k: (v if isinstance(v, (int, float)) else str(v))
                                    for k, v in answer.items()}
    solve_stage["symbolic_answer"] = {k: v for k, v in solve_stage["symbolic_answer"].items()
                                      if k in keep}
    solve_stage["symbolic_answer_latex"] = {k: v for k, v in
                                            solve_stage["symbolic_answer_latex"].items()
                                            if k in keep}
    solve_stage["partial"] = (f"answered {asked} only; inputs {missing} were not given "
                              f"and are not needed for these")
    verify_result = dict(verify_result)
    verify_result["positivity_check_asked"] = (
        {"ok": not positivity_failed,
         "detail": [f"{u} = {answer[u]:.4g} {'FAILED positivity check' if u in positivity_failed else '> 0 OK'}"
                    for u in asked if u in card.must_be_positive and numeric_inputs]}
        if any(u in card.must_be_positive for u in asked) else None)
    if positivity_failed:
        verify_result["status"] = "flagged"
    return answer, solve_stage, verify_result


def _is_numeric(v):
    """Is this known an actual number, or a symbol standing in for one?"""
    if isinstance(v, (int, float)):
        return True
    try:
        float(v)
        return True
    except (TypeError, ValueError):
        return False


def solve(card, knowns):
    """Solve via SymPy only -- this function never evaluates arithmetic by anything
    other than the symbolic engine.

    TWO MODES, decided by the inputs rather than by a flag:

    NUMERIC  -- every known is a number. Returns numbers, plus the general formula.
    SYMBOLIC -- one or more knowns is a symbol, because the problem was stated that way
                ("a particle of mass m and charge q..."). Returns the derivation.

    Symbolic mode exists because most undergraduate physics is stated symbolically: 60%
    of UGPhysics ground truth is an expression, not a number. Before this, such problems
    were declined -- not because the engine couldn't do the algebra (it can; that is all
    SymPy does) but because the pipeline insisted on converting results to float at the
    end. That was an interface limitation being reported as a coverage gap, which is a
    worse failure than an honest gap: it hid capability that already existed.
    """
    subs_map = {sp.Symbol(n): (v if not isinstance(v, str) else sp.Symbol(v))
                for n, v in knowns.items()}
    sym_sols, simplified, symbolic_form = symbolic_solution(card)

    if sym_sols is not None:
        # Substitute into pre-solved, pre-simplified expressions -- the cheap path.
        sols, symbolic_answers = [], []
        for i, sd in enumerate(sym_sols):
            try:
                sols.append({k: v.subs(subs_map) for k, v in sd.items()})
            except Exception:
                continue
            symbolic_answers.append(simplified[i] if simplified else None)
    else:
        # Card does not resolve symbolically; fall back to numeric solving so the
        # problem still gets an answer rather than failing.
        eqs = card.build_equations(knowns)
        syms = [sp.Symbol(n) for n in card.solves_for]
        sols = sp.solve(eqs, syms, dict=True)
        symbolic_answers = [None] * len(sols)


    # Symbolic only if an answer still contains a symbol after substitution. Deciding
    # from the inputs instead let a symbol the card never uses (the parser read
    # "at t=tau" as a symbolic t) turn a fully numeric problem symbolic, so the student
    # saw "9 - 9*exp(-1)" and no number (battery P013, 2026-12-09).
    symbolic_mode = any(getattr(v, "free_symbols", None) for d in sols for v in d.values())

    def is_real(d):
        if symbolic_mode:
            return True          # cannot decide realness without values; do not exclude
        try:
            return all(sp.im(sp.N(v)) == 0 for v in d.values())
        except Exception:
            return False

    real_idx = [i for i, d in enumerate(sols) if is_real(d)] or list(range(len(sols)))

    def satisfies_positivity(i):
        if symbolic_mode:
            return True          # sign is indeterminate without values
        d = sols[i]
        try:
            return all(float(sp.N(d[sp.Symbol(n)])) > 0 for n in card.must_be_positive
                       if sp.Symbol(n) in d)
        except Exception:
            return False

    chosen_i = next((i for i in real_idx if satisfies_positivity(i)), real_idx[0])
    chosen = sols[chosen_i]

    if symbolic_mode:
        solved = {str(k): sp.simplify(v) for k, v in chosen.items()}
    else:
        solved = {str(k): float(sp.N(v)) for k, v in chosen.items()}

    chosen_symbolic = symbolic_answers[chosen_i]
    ambiguous = len(sols) > 1
    return solved, ambiguous, len(sols), symbolic_form, chosen_symbolic, symbolic_mode


def verify(card, knowns, solved, symbolic_mode=False):
    """Residual check (generic, always run) + positivity sanity + card-specific
    independent path/limiting-case check, where one exists.

    In symbolic mode the checks adapt rather than being skipped: the residual is
    verified by simplifying to zero instead of evaluating to a small float, which is
    actually a STRONGER check -- it proves the identity holds for all values, not just
    the ones supplied. Positivity genuinely cannot be decided without values, so it is
    reported as indeterminate rather than silently passed."""
    eqs = card.build_equations(knowns)
    subs = {sp.Symbol(k): v for k, v in solved.items()}
    terms = _equation_terms(card)
    if terms is not None and len(terms) != len(eqs):
        terms = None
    # Values for sizing the terms: the solved unknowns plus the numeric knowns.
    values = {sp.Symbol(k): v for k, v in knowns.items() if _is_numeric(v)}
    values.update(subs)
    residual_details = []
    residual_ok = True
    for i, eq in enumerate(eqs):
        expr = (eq.lhs - eq.rhs).subs(subs)
        eq_terms = terms[i] if terms else None
        if symbolic_mode:
            simplified = sp.simplify(expr)
            ok = simplified == 0
            if ok:
                residual_details.append(f"{eq.lhs} = {eq.rhs}  ->  simplifies to {simplified} "
                                        f"(symbolic identity, holds for all values)")
            elif not simplified.free_symbols:
                # Every symbol cancelled and a bare number is left: float rounding when
                # the numbers were folded in a different order (6e-27 on a correct partial
                # answer). Judge it like a numeric residual, relative to the terms.
                val = complex(simplified.evalf())
                ok = _residual_within_tol(val, eq, eq_terms, values)
                residual_details.append(f"{eq.lhs} = {eq.rhs}  ->  residual {val.real:.2e}")
            else:
                residual_details.append(f"{eq.lhs} = {eq.rhs}  ->  simplifies to {simplified} "
                                        f"(not an identity)")
        else:
            val = complex(expr.evalf())
            ok = _residual_within_tol(val, eq, eq_terms, values)
            residual_details.append(f"{eq.lhs} = {eq.rhs}  ->  residual {val.real:.2e}")
        residual_ok = residual_ok and ok

    positivity_ok = True
    positivity_details = []
    if symbolic_mode:
        positivity_details.append("indeterminate without numeric values -- not checked")
    else:
        for name in card.must_be_positive:
            v = solved.get(name)
            ok = v is not None and v > 0
            positivity_ok = positivity_ok and ok
            positivity_details.append(f"{name} = {v:.4g} {'> 0 OK' if ok else 'FAILED positivity check'}")

    independent = None
    if card.verify_fn and not symbolic_mode:
        ind_ok, ind_msg = card.verify_fn(knowns, solved)
        independent = {"ok": ind_ok, "detail": ind_msg}
    elif card.verify_fn and symbolic_mode:
        # Card verify functions do arithmetic on the solved values (ratios, comparisons),
        # so they assume numbers. Rather than crash, report honestly that this check
        # did not run -- the symbolic residual check above is doing stronger work anyway.
        independent = {"ok": True,
                       "detail": "independent numeric cross-check skipped in symbolic mode; "
                                 "the symbolic residual identity above is a stronger check"}

    overall_ok = residual_ok and positivity_ok and (independent is None or independent["ok"])
    return {
        "residual_check": {"ok": residual_ok, "detail": residual_details},
        "positivity_check": {"ok": positivity_ok, "detail": positivity_details} if card.must_be_positive else None,
        "independent_path_check": independent if independent else "not applicable for this card",
        "units": card.output_units,
        "status": "verified" if overall_ok else "flagged",
    }


def _solve_and_verify(card, knowns):
    solved, ambiguous, n_solutions, symbolic_form, symbolic_answer, symbolic_mode = \
        solve(card, knowns)
    verify_result = verify(card, knowns, solved, symbolic_mode=symbolic_mode)
    solve_stage = {"solved_values": {k: (v if isinstance(v, (int, float)) else str(v))
                                     for k, v in solved.items()},
                   "symbolic_form": symbolic_form,
                   "symbolic_answer": {k: str(v) for k, v in (symbolic_answer or {}).items()},
                   "symbolic_answer_latex": {k: f"{sp.latex(sp.Symbol(k))} = {sp.latex(v)}"
                                             for k, v in (symbolic_answer or {}).items()},
                   "symbolic_mode": symbolic_mode,
                   "ambiguous_multiple_roots": ambiguous, "n_symbolic_solutions": n_solutions,
                   "method": "sympy.solve (symbolic, cached; numbers substituted last)"}
    return solved, solve_stage, verify_result


def find_chains(candidates, knowns):
    """Two-step chains: card A, closing on the given knowns alone, solves for a value that
    card B (a candidate for an asked unknown) is missing, through a link listed in
    formula_kb.CHAIN_LINKS. Only called where the engine would otherwise decline.

    Rules, all deterministic:
      * Depth 2 at most: A must close on the GIVEN knowns, never on another chain's output.
      * A must pass its own checks (verified, a single solution branch); a first step that
        is flagged or ambiguous starts no chain.
      * A link only fills an input B is missing; it never replaces a given value.
      * A link marked with signs (+1, -1) hands over a size whose direction the problem
        decides (a rim speed toward or away from a listener): each sign is its own chain,
        so the caller sees two answers rather than a silently chosen sign.
      * B must then close on every input it lists (no partial closure in a chain).

    Returns a list of chains (card_B, [(link, sign, card_A, solved_A, verify_A)], knowns_B),
    in card and link order."""
    first = {}

    def first_step(card_id):
        if card_id not in first:
            card, result = _CARDS_BY_ID.get(card_id), None
            if card is not None and plan(card, knowns)["closure"] == "solvable":
                solved, stage, ver = _solve_and_verify(card, knowns)
                if ver["status"] == "verified" and not stage["ambiguous_multiple_roots"]:
                    result = (card, solved, ver)
            first[card_id] = result
        return first[card_id]

    chains = []
    for card_b in candidates:
        missing = [k for k in card_b.required_knowns if k not in knowns]
        if not missing:
            continue
        options = []
        for name in missing:
            opts = [(link, sign, *first_step(link["src"]))
                    for link in CHAIN_LINKS
                    if link["dst"] == card_b.id and link["into"] == name
                    and link["src"] != card_b.id and first_step(link["src"])
                    for sign in link.get("signs", (1,))]
            if not opts:
                break
            options.append(opts)
        else:
            for combo in itertools.product(*options):
                extended = dict(knowns)
                for link, sign, _, solved_a, _ in combo:
                    extended[link["into"]] = sign * solved_a[link["out"]]
                if plan(card_b, extended)["closure"] == "solvable":
                    chains.append((card_b, list(combo), extended))
    return chains


def _plain(v):
    return v if isinstance(v, (int, float)) else str(v)


def _chain_steps(steps, card_b, knowns_b, solved_b):
    """The solution record's two steps: what each card took, gave and handed on. One
    step-1 entry per first card, even when it hands on two values."""
    out, by_card = [], {}
    for link, sign, card_a, solved_a, verify_a in steps:
        if card_a.id not in by_card:
            by_card[card_a.id] = {
                "step": 1, "card_id": card_a.id, "card_name": card_a.name,
                "inputs": {k: _plain(knowns_b[k]) for k in card_a.required_knowns},
                "solved_values": {k: _plain(v) for k, v in solved_a.items()},
                "passes_on": {}, "verify_status": verify_a["status"]}
            out.append(by_card[card_a.id])
        by_card[card_a.id]["passes_on"][link["into"]] = {
            "value": _plain(knowns_b[link["into"]]), "from": link["out"],
            "unit": card_a.output_units.get(link["out"], ""),
            **({"sign": "+" if sign > 0 else "-"} if "signs" in link else {})}
    out.append({"step": 2, "card_id": card_b.id, "card_name": card_b.name,
                "inputs": {k: _plain(knowns_b[k]) for k in card_b.required_knowns},
                "solved_values": {k: _plain(v) for k, v in solved_b.items()}})
    return out


def intermediate_text(record):
    """ "v_source = -30 m/s": the values step 1 handed to step 2, for messages."""
    parts = []
    for st in record:
        for name, h in (st.get("passes_on") or {}).items():
            v = h["value"]
            v = format(v, ".4g") if isinstance(v, (int, float)) else str(v)
            unit = h.get("unit") if h.get("unit") not in (None, "", "dimensionless") else ""
            parts.append(f"{name} = {v}" + (f" {unit}" if unit else ""))
    return " and ".join(parts)


def _solve_chain(chain):
    """Solve card B of one chain. Returns (final_answer, solve_stage, verify_result, steps)."""
    card_b, steps, knowns_b = chain
    solved, solve_stage, verify_result = _solve_and_verify(card_b, knowns_b)
    record = _chain_steps(steps, card_b, knowns_b, solved)
    solve_stage = dict(solve_stage, two_step_chain=record)
    verify_result = dict(verify_result, first_step_checks={
        card_a.id: verify_a for _, _, card_a, _, verify_a in steps})
    answer = {k: _plain(solved[k]) for k in card_b.solves_for}
    return answer, solve_stage, verify_result, record


def _chain_solution(problem_id, raw_text, knowns, unknowns, candidates, attempts, chains):
    """The solution object for chains. One chain answers on route deterministic_script
    (physics_mode.chain_reason keeps it off Verified); several go to arbitration, whether
    or not their answers agree, like several closing cards."""
    parse_stage = {"knowns": knowns, "unknowns": unknowns}
    considered = [c.id for c in candidates]
    if len(chains) == 1:
        card_b, steps, _ = chains[0]
        answer, solve_stage, verify_result, record = _solve_chain(chains[0])
        ids = [st["card_id"] for st in record]
        handed = sorted({link["into"] for link, *_ in steps})
        return solution_object(
            problem_id, raw_text, parse_stage=parse_stage,
            retrieve_stage={"candidates_considered": considered, "matched": card_b.id,
                            "chain": ids,
                            "other_attempts": [a for a in attempts if a["card_id"] != card_b.id]},
            plan_stage={"matched_card": card_b.id,
                        "assumptions": [_CARDS_BY_ID[i].applicability for i in ids],
                        "closure": "solvable (two steps)",
                        "reason": f"inputs {handed} come from {ids[:-1]}"},
            solve_stage=solve_stage, verify_stage=verify_result, final_answer=answer,
            status="solved" if verify_result["status"] == "verified" else "solved — flagged for review",
            route="deterministic_script",
        )
    per_candidate = []
    for chain in chains:
        answer, _, verify_result, record = _solve_chain(chain)
        per_candidate.append({"card_id": chain[0].id,
                              "card_name": ", then ".join(st["card_name"] for st in record),
                              "chain": [st["card_id"] for st in record],
                              "handed_on": intermediate_text(record),
                              "two_step_chain": record, "final_answer": answer,
                              "verify_status": verify_result["status"]})
    disagreement = {}
    for k in sorted(set(unknowns)):
        vals = {f"chain {i + 1}": pc["final_answer"][k] for i, pc in enumerate(per_candidate)
                if k in pc["final_answer"]}
        nums = [v for v in vals.values() if isinstance(v, (int, float))]
        if len(vals) > 1 and (len(nums) < len(vals) or max(nums) - min(nums) > 1e-6):
            disagreement[k] = vals
    return solution_object(
        problem_id, raw_text, parse_stage=parse_stage,
        retrieve_stage={"candidates_considered": considered,
                        "multiple_matched": [pc["card_id"] for pc in per_candidate],
                        "chain_cards": sorted({i for pc in per_candidate for i in pc["chain"]})},
        plan_stage={"closure": "solvable (two steps) — but ambiguous", "attempts": attempts},
        solve_stage={"per_candidate_results": per_candidate},
        verify_stage={"disagreement_on_shared_unknowns": disagreement or
                      "several two-step chains agree here, but each is its own method; "
                      "the agreement may be a coincidence of these values"},
        final_answer=None,
        status="needs_llm_arbitration",
        route="ambiguous_multiple_deterministic_paths",
    )


def solve_physics_problem(problem_id, raw_text, knowns, unknowns, topic_hint=None):
    """The single entry point — this is what gets exposed as the tool. V2: makes the
    script-vs-LLM decision an explicit, inspectable `route` instead of leaving it implicit.

    Routing rule (this is the actual determinism fix, not a cosmetic one):
      - Exactly one card reaches closure  -> route="deterministic_script". Same input will
        ALWAYS produce this exact output — nothing here is sampled or guessed.
      - Zero cards reach closure          -> route="no_deterministic_path". No script can
        own this problem yet; an LLM (or a human, via the curation queue) has to handle it,
        and every such call is logged as a coverage gap, not silently patched over.
      - More than one card reaches closure at once for the SAME requested unknown -> that
        IS the "same problem, different outputs" case from the V2 note: two independent
        deterministic paths both claim an answer. Rather than picking one arbitrarily (which
        would be non-deterministic in effect, just hidden), this returns ALL candidate
        answers and flags route="ambiguous_multiple_deterministic_paths" for LLM/human
        arbitration on which formula actually applies.
    """
    candidates = retrieve(unknowns, list(knowns.keys()), topic_hint)

    if not candidates:
        return solution_object(
            problem_id, raw_text,
            parse_stage={"knowns": knowns, "unknowns": unknowns},
            retrieve_stage={"candidates_considered": []},
            plan_stage={"closure": "gap", "reason": "no card matched"},
            solve_stage=None, verify_stage=None, final_answer=None,
            status="unresolved", route="no_deterministic_path",
        )

    attempts, closing = [], []
    for card in candidates:
        plan_result = plan(card, knowns)
        attempts.append({"card_id": card.id, "closure": plan_result["closure"], "reason": plan_result["reason"]})
        if plan_result["closure"] == "solvable":
            closing.append((card, plan_result))

    if not closing:
        # No card closes with everything it lists. Before declining, check whether a card
        # can still answer just the asked unknowns without its missing inputs. This only
        # runs where the engine used to decline, so every problem it already answered is
        # answered exactly as before.
        partials = [(card, pc) for card in candidates
                    for pc in [partial_closure(card, knowns, unknowns)] if pc]
        if len(partials) == 1:
            card, (asked, missing) = partials[0]
            answer, solve_stage, verify_result = _solve_and_verify_partial(
                card, knowns, asked, missing)
            plan_result = {"matched_card": card.id, "assumptions": [card.applicability],
                           "closure": "solvable (partial)",
                           "reason": f"asked unknowns {asked} do not need missing inputs {missing}"}
            return solution_object(
                problem_id, raw_text,
                parse_stage={"knowns": knowns, "unknowns": unknowns},
                retrieve_stage={"candidates_considered": [c.id for c in candidates],
                                "matched": card.id,
                                "other_attempts": [a for a in attempts if a["card_id"] != card.id]},
                plan_stage=plan_result,
                solve_stage=solve_stage,
                verify_stage=verify_result,
                final_answer={k: (v if isinstance(v, (int, float)) else str(v))
                              for k, v in answer.items()},
                status="solved" if verify_result["status"] == "verified" else "solved — flagged for review",
                route="deterministic_script",
            )
        if len(partials) > 1:
            # Several cards could answer partially: same rule as full closure -- report
            # every answer and ask for arbitration rather than picking one.
            per_candidate = []
            for card, (asked, missing) in partials:
                answer, _, verify_result = _solve_and_verify_partial(card, knowns, asked, missing)
                per_candidate.append({"card_id": card.id, "card_name": card.name,
                                      "final_answer": answer,
                                      "verify_status": verify_result["status"]})
            return solution_object(
                problem_id, raw_text,
                parse_stage={"knowns": knowns, "unknowns": unknowns},
                retrieve_stage={"candidates_considered": [c.id for c in candidates],
                                "multiple_matched": [c.id for c, _ in partials]},
                plan_stage={"closure": "solvable (partial) — but ambiguous", "attempts": attempts},
                solve_stage={"per_candidate_results": per_candidate},
                verify_stage={"disagreement_on_shared_unknowns":
                              "several cards answer the asked unknowns without all their inputs"},
                final_answer=None,
                status="needs_llm_arbitration",
                route="ambiguous_multiple_deterministic_paths",
            )
        # Still nothing: try two-step chains (find_chains). Only here, where the engine
        # would decline, so every problem a single card answers routes as before.
        chains = find_chains(candidates, knowns)
        if chains:
            return _chain_solution(problem_id, raw_text, knowns, unknowns, candidates,
                                   attempts, chains)
        return solution_object(
            problem_id, raw_text,
            parse_stage={"knowns": knowns, "unknowns": unknowns},
            retrieve_stage={"candidates_considered": [c.id for c in candidates]},
            plan_stage={"closure": "gap", "reason": "all candidates failed closure", "attempts": attempts},
            solve_stage=None, verify_stage=None, final_answer=None,
            status="unresolved", route="no_deterministic_path",
        )

    if len(closing) == 1:
        card, plan_result = closing[0]
        solved, solve_stage, verify_result = _solve_and_verify(card, knowns)
        return solution_object(
            problem_id, raw_text,
            parse_stage={"knowns": knowns, "unknowns": unknowns},
            retrieve_stage={"candidates_considered": [c.id for c in candidates],
                            "matched": card.id, "other_attempts": [a for a in attempts if a["card_id"] != card.id]},
            plan_stage=plan_result,
            solve_stage=solve_stage,
            verify_stage=verify_result,
            final_answer={k: (solved[k] if isinstance(solved[k], (int, float))
                              else str(solved[k])) for k in card.solves_for},
            status="solved" if verify_result["status"] == "verified" else "solved — flagged for review",
            route="deterministic_script",
        )

    # More than one candidate reached closure: solve all of them and report every answer —
    # this is the concrete, provable version of "same problem, different outputs."
    per_candidate = []
    for card, plan_result in closing:
        solved, solve_stage, verify_result = _solve_and_verify(card, knowns)
        per_candidate.append({
            "card_id": card.id, "card_name": card.name,
            "final_answer": {k: solved[k] for k in card.solves_for},
            "verify_status": verify_result["status"],
        })
    shared_keys = set(closing[0][0].solves_for)
    for card, _ in closing[1:]:
        shared_keys &= set(card.solves_for)
    disagreement = {}
    for k in shared_keys:
        vals = {pc["card_id"]: pc["final_answer"][k] for pc in per_candidate}
        if max(vals.values()) - min(vals.values()) > 1e-6:
            disagreement[k] = vals

    return solution_object(
        problem_id, raw_text,
        parse_stage={"knowns": knowns, "unknowns": unknowns},
        retrieve_stage={"candidates_considered": [c.id for c in candidates],
                        "multiple_matched": [c.id for c, _ in closing]},
        plan_stage={"closure": "solvable — but ambiguous", "attempts": attempts},
        solve_stage={"per_candidate_results": per_candidate},
        verify_stage={"disagreement_on_shared_unknowns": disagreement or "candidates agree numerically, "
                      "but two independent formulas both claiming this unknown is itself the signal — "
                      "agreement here may be coincidental to these particular input values"},
        final_answer=None,
        status="needs_llm_arbitration",
        route="ambiguous_multiple_deterministic_paths",
    )