# Physics battery, offline replay

`eval/battery_offline.py` runs the 23 physics cases (P001-P023) without the language model.

In the live app a model parses the question first, so a live failure can come from the
parse or from the engine, and the live run can't tell which. The offline replay takes the
model out. Each case gets a hand-written **correct** parse
(`eval/battery_offline_parses.json`), with canonical glossary names, SI values, exact
source quotes and a note on where each value comes from. A stub llm returns that parse to
`PhysicsEngineMode.solve()`, the same call `/solve` makes, with the real question text
from `cases.json`. Everything after the model runs as it does live: name normalization,
injected constants and named objects (proton, Earth, perpendicular), grounding against the
question, retrieval, solve, verify, sanity checks and the badge. The response is
serialized as the server sends it, and it is judged by the case's `pass_if`: the badge
matches and every expected value is a number within `relative_tolerance`, after unit
conversion. The value-must-be-a-number rule is the live runner's.

**This checks the engine only, and it assumes the parse is correct.** It does not replace
the live run. A case that passes here can still fail live if the model parses it
differently.

```
cd physics-engine
python3 eval/battery_offline.py          # the 23 cases
python3 eval/battery_offline.py --alt    # also the alternative parses (not counted)
```

CI: `battery replays offline` in `eval/ci_check.py` checks for exactly
`BATTERY_OFFLINE_PASS` passes and lists the failing ids. If the count changes, in either
direction, the check fails until you update the constant and this file.

## Result, 2026-12-10: 23/23 pass (22/23 before the P015 fix below)

| case | badge | values | result |
|---|---|---|---|
| P001 | verified | v=30, s=180 | pass |
| P002 | verified | t_flight=3.2795, h_max=13.175, range_=62.807 | pass |
| P003 | verified | a=1.96, T=47.04 | pass |
| P004 | verified | a=3.2026, v=5.0617 | pass |
| P005 | verified | v=2.3717 | pass |
| P006 | verified | vf=1.5, dKE=15 | pass |
| P007 | verified | alpha=9.6, omega=48 | pass |
| P008 | verified | v=7612.7, T=5676.8 | pass |
| P009 | verified | F=3.3703 | pass |
| P010 | verified | E=2.876e5 | pass |
| P011 | verified | E_in=1.7975e6, E_out=3.9945e5 | pass |
| P012 | verified | R_eq=5.4545, I_branch1=1.2, I_branch2=1 | pass |
| P013 | verified | tau=0.2, Vc=5.6891 | pass |
| P014 | verified | r=0.041759, T=1.3119e-7 | pass |
| P015 | verified | F=1.2 | pass (was: needs_review, badge downgraded; fixed below) |
| P016 | verified | EMF=0.0015708 | pass |
| P017 | verified | t_stop=0.2449 | pass |
| P018 | verified | v=200 | pass |
| P019 | verified | F=0.89876 | pass |
| P020 | verified | Q_sphere=1.1127e-10 | pass |
| P021 | verified | C_eq=4e-6, U_cap=0.08 | pass |
| P022 | verified | f_beat=3.1884 | pass |
| P023 | verified | R_dc=1000 | pass |

### The failure found, and the fix (applied)

- **P015, wrong downgrade from the missing-unit sanity check.** The reason given is "no unit
  was given for I, so SI units were assumed". The source is `I=5 A`. `sanity._has_unit`
  lowercases the word after the number, and `"a"` is in `_NOT_UNITS` as the article, so the
  ampere sign "A" is read as "a" and treated as no unit. `"5 A"` and `"current of 5 A,"` fail
  the same way, so this hits any current written in amps. The check came in with cf51a31
  (Dec 9), after the build used for the Dec 9 live run (406e4da), where P015 passed. **It will
  fail live once cf51a31 is deployed.** Fix: in `_has_unit`, match the stop-words
  case-sensitively, or treat an uppercase single `A` after a number as a unit. Then add
  `I=5 A` to the sanity tests.
- **Fixed on this branch:** `_has_unit` now treats a capital `A` after a number as the
  ampere; lowercase "a", "for", "and" still don't count as units. New CI line `ampere counts as a
  unit`; `battery replays offline` now expects 23/23.

## Alternative parses (`--alt`, not counted)

Other parses a model could reasonably produce. They show where a slightly different but
reasonable parse changes the result. "Before" is the build before the naming rules
(3f54826); "after" is with them. 9 of 10 pass now (was 4 of 10).

| alt | what changes | before | after | rule |
|---|---|---|---|---|
| P002.alt1 | reports the stated `g = 9.8` | pass | pass | - |
| P006.alt1 | adds `v2 = 0` for "stationary" | needs_review: "could not place v2" | pass | `v2` equal to 0 with `m1`, `m2`, `v1` given is dropped (reported in `normalization.dropped`): the inelastic card already assumes the second cart is at rest. Any other `v2` stays unrecognized and keeps Needs review. |
| P008.alt1 | gives Earth's M and Re itself | pass (engine replaces them with its table values) | pass | - |
| P012.alt1 | source voltage as `V0` | pass (V0 -> V rename) | pass | - |
| P015.alt1 | adds `theta_deg = 90`, quoting "perpendicular" | pass (after the P015 fix) | pass | - |
| P017.alt1 | unknown named `t1`, as the problem writes it | unverified: naming mismatch | **unchanged** | Not fixed, on purpose. `normalize_parse()` never sees the text, and `theta_deg`, `v0`, `mu` alone also fit "time to return to the start" (up and back down) or a block sliding DOWN until it stops; mapping `t1` to `t_stop` there would give a verified wrong answer. Fix it in the prompt (use `t_stop` for "time to the highest point"), or in `parse.py` with the text in hand. |
| P018.alt1 | leaves out `n_harmonic` ("fundamental" not turned into 1) | unverified: string card missing `n_harmonic` | pass | Named object "fundamental" -> `n_harmonic = 1`. Fills only a MISSING `n_harmonic` (never replaces a parsed one), and is not found when the text also names a harmonic, overtone or mode, or says "fundamental charge/constant/unit/force/law/theorem/particle". |
| P018.alt2 | asks for `v_wave` instead of `v` | unverified: no card makes `v_wave` | pass | Asked `v_wave` -> `v` when `L_string` is given and `v` is not already asked (`v_wave` is only ever an input; `L_string` is on string cards only). |
| P020.alt1 | uses the problem's own letters `R`, `V`, `Q` | unverified: no card | pass | Asked `Q` -> `Q_sphere`, `R` -> `R_sphere`, `V` -> `V_surface` only when `R` and `V` are the ONLY given quantities (constants aside), were written as `R` (or radius) and `V` (not V0, voltage or resistance), and `R` is not the gas constant 8.314. |
| P023.alt1 | asks for `R`, as the problem writes it | unverified: no card makes `R` | pass | Asked `R` -> `R_dc` only when `V` and `I` are the ONLY given quantities (no C, R1..R3, L or f) and the asked name was not "radius". |

Every rule fires only on a name no card could use before (an asked `Q`, `R` or `v_wave`
has no card; `v2` was unplaceable; `n_harmonic` was missing), so no parse that routed
before routes differently. CI `alternative parses reach the card` replays the five fixed
alternatives and checks the counter-cases: a Gauss sphere with `R` radius and `Q` charge
still goes to EM-ELEC-GAUSS-SPHERE; thermo problems with `V` volume and `Q_heat` keep their
cards; R1..R3, C, V0, "resistance" and `R = 8.314` block the renames; "third harmonic"
keeps `n_harmonic = 3`; no "fundamental" means no fill; a moving `v2` stays unplaced; `t1`
is not guessed.

## Compared with the live run of 2026-12-09

The live run (build 406e4da) passed 15 of 23 and failed P012, P013, P017, P018, P020, P021,
P022 and P023. All eight pass offline today. P012 and P013 were fixed in the engine after
that run (6857331), and the cards for P017-P023 were added after it (4b4af89, a9e3984).
So these offline passes don't show whether those live failures came from the parse. A new
live run on the current build will. If a case fails live but passes here, the cause is the
parse, and the case's alternatives show the likely misreads.
