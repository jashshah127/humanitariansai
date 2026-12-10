# Physics problem-solving engine

A deterministic-first physics solver Medhavy calls as a tool. SymPy/SciPy do every
calculation; a language model is used only for reading the problem. Every call returns an
explicit **route** — so "did this get verified, or not?" is always answered, never implied.

**Live app:** https://physics-engine-hr0x.onrender.com/app (sign-in or guest access; Solve,
Tutor and Grade modes).

Design reasoning: [`docs/Physics_Engine_Brief_v2.md`](docs/Physics_Engine_Brief_v2.md) ·
[`docs/Gru_SDD_Physics_Engine.md`](docs/Gru_SDD_Physics_Engine.md)

| Doc | What it answers |
|---|---|
| [`EVALUATION.md`](EVALUATION.md) | How to verify every claim yourself in two minutes |
| [`MEASUREMENT.md`](MEASUREMENT.md) | Automated benchmark assessment — what UGPhysics can and can't measure |
| [`COVERAGE.md`](COVERAGE.md) | The card library against 1,226 real problems, by topic (dated measurement) |
| [`MARKET.md`](MARKET.md) | Commercial read, including the MATLAB/Mathematica question |
| [`PHASE1.md`](PHASE1.md) · [`PHASE2.md`](PHASE2.md) | What each phase added and what was left open |
| [`DEPLOY.md`](DEPLOY.md) | Running the server locally and on Render |
| [`tests/battery/`](tests/battery/) | The 62-case test battery run by people against the live app, and its results |
| [`docs/`](docs/) | API contract, auth architecture, backend guide, frontend IA, admin dashboard, weekly digest, data retention, security review, load test, production readiness |

## Quick start

```bash
pip install -r requirements.txt
python3 eval/ci_check.py        # every invariant: engine, grade mode, auth, logging, serving
python3 eval/demo_phase1.py     # raw problem text -> rendered answer
python3 eval/demo.py            # golden set: 16/16 + determinism + ambiguity
python3 server.py               # API on http://localhost:8000 (see DEPLOY.md)
cd frontend && npm install && npm run dev    # the web app (Vite)
```

## See it working

Real output from `python3 eval/demo_phase1.py` (abridged) — raw problem text in, routed answer
out. Note **P6**, which is deliberately outside the formula library and refuses to guess rather
than inventing a confident answer:

```
[P1] A car starts from rest and accelerates uniformly at 2.5 m/s^2 for ...
   badge      : Verified - solved symbolically
   answer     : v=30, s=180
   formula    : Constant-acceleration kinematics (1D)
   verified against golden set: OK

[P3] Two blocks of 4 kg and 6 kg hang from a frictionless pulley. Find ...
   badge      : Verified - solved symbolically
   answer     : a=1.96, T=47.04
   formula    : Atwood machine
   verified against golden set: OK

[P6] A 0.5 kg mass on a spring of constant 200 N/m has a damping consta...
   badge      : Unverified - AI reasoning, not symbolically checked
   -> handed back to Medhavy's model, labelled unverified

5/5 problems parsed from raw text AND solved correctly (0 mismatched)
```

The parser emits natural names and the system maps them onto card vocabulary:

```
=== Did normalization actually fire (or did the demo cheat)? ===
  LLM emitted   : initial_velocity, acceleration, time / final_velocity, distance
  card received : ['a', 't'] / ['s', 'v']
  renamed       : {'initial_velocity': 'v0', 'acceleration': 'a', 'time': 't', 'final_velocity': 'v', 'distance': 's'}
```

Tutor mode renders the same solution object as a hint ladder and withholds the answer:

```
  hint 4: The relationship you need: $T - g m_{1} = a m_{1}$; $- T + g m_{2} = a m_{2}$
  hint 6: Rearranged for what you're solving for: $T = \frac{2 g m_{1} m_{2}}{m_{1} + m_{2}}$; ...
  hint 7: Worked result: $a = 1.96$, $T = 47.04$
  answer field withheld: True
```

## Formula cards

`engine/formula_kb.py` holds 54 cards across mechanics, electricity and magnetism, waves and
thermodynamics. Every card solves symbolically (a general formula, not just a number); 34 also
carry an independent check that re-derives the answer by a different route. New cards are
tested against values printed in a textbook, not against themselves (`book-checked` lines in
`eval/ci_check.py`), and each comes with a case that must still decline when an input is
missing. [`eval/dev_gap_analysis.md`](eval/dev_gap_analysis.md) reads the 83 DEV-split problems
by hand and records which a card covers, which a new card could cover, and which are out of
reach (an engine-side analysis, not an accuracy number).

## Structure

```
engine/      Solver core, parse, grounding, event log, mode layer (solve/tutor/grade), units
eval/        ci_check.py, demos, benchmark + baseline harnesses, frozen UGPhysics dev/test split
frontend/    React web app (Vite), Playwright E2E suite
supabase/    Database migrations: profiles/roles, problem log, guests, dashboard, retention
tests/       Test battery cases and results
golden_set/  16 verified problems, locked topic scope
docs/        Brief, design writeup, backend/frontend/security/ops docs
server.py    HTTP API (standard library; deployed on Render, see render.yaml)
```

## Open, and not papered over

- **No baseline number yet.** `eval/baseline_eval.py` exists, but how a plain model does on the
  same problems has not been measured, so "better than plain chain-of-thought" is unquantified.
- **The UGPhysics benchmark has not been run end to end.** A dev/test split was frozen on 30 Nov
  (`eval/split_dev.txt`, `eval/split_test.txt`); the test side should be run only at
  checkpoints. The run needs a model key for the parse stage.
- **Live parse quality is measured only by the test battery** (first physics run: 15/23 on
  9 Dec). New cards are checked with fixed inputs in CI; whether the live model emits their
  variable names shows only in the next battery run.
- **Data governance (brief Q6):** the data-retention policy is agreed (`docs/data-retention-policy.md`);
  the question of a data processing agreement / IRB is not answered in this repo.

## Data licensing

UGPhysics is CC-BY-NC-SA-4.0 (NonCommercial). Fine to pull locally and evaluate against;
the accuracy numbers are ours to keep. The raw problem text shouldn't be committed here —
hence `ugphysics_*.csv` in `.gitignore`. Worth a second look before this repo ever goes public.
