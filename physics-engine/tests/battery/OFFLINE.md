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
reasonable parse changes the result.

| alt | what changes | result | what would fix it |
|---|---|---|---|
| P002.alt1 | reports the stated `g = 9.8` | pass | - |
| P006.alt1 | adds `v2 = 0` for "stationary" | needs_review: "could not place v2" | `v2` isn't in the glossary. Add it as a glossary name, accepted when it is 0, because the inelastic card assumes the second cart is at rest. |
| P008.alt1 | gives Earth's M and Re itself | pass (the engine replaces them with its table values) | - |
| P012.alt1 | source voltage as `V0` | pass (V0 -> V rename) | - |
| P015.alt1 | adds `theta_deg = 90`, quoting "perpendicular" | same P015 downgrade | same fix as P015 |
| P017.alt1 | unknown named `t1`, as the problem writes it | unverified: naming mismatch | `t1` isn't a glossary name. A bare `t1` alias is risky, so tell the prompt to use the glossary name for "time to the highest point", or map `t1` to `t_stop` only when the incline-up knowns are present. |
| P018.alt1 | leaves out `n_harmonic` ("fundamental" not turned into 1) | unverified: no card closes (string card is missing `n_harmonic`) | Make "fundamental" a named object that supplies `n_harmonic = 1`, the way "perpendicular" supplies 90. |
| P018.alt2 | asks for `v_wave` instead of `v` | unverified: no card makes `v_wave` | Let WAVE-STRING-FIXED answer `v_wave`, or map `v_wave` to `v` when `L_string` is given. |
| P020.alt1 | uses the problem's own letters `R`, `V`, `Q` | unverified: no card | The sphere card only accepts `R_sphere`, `V_surface` and `Q_sphere`. Map `Q` with `R` and `V` to the sphere card, or make the prompt's glossary entry clearer. |
| P023.alt1 | asks for `R`, as the problem writes it | unverified: no card makes `R` | Map an asked `R` to `R_dc` when `V` and `I` are given and there is no `C`, like the existing V0 -> V rule. |

## Compared with the live run of 2026-12-09

The live run (build 406e4da) passed 15 of 23 and failed P012, P013, P017, P018, P020, P021,
P022 and P023. All eight pass offline today. P012 and P013 were fixed in the engine after
that run (6857331), and the cards for P017-P023 were added after it (4b4af89, a9e3984).
So these offline passes don't show whether those live failures came from the parse. A new
live run on the current build will. If a case fails live but passes here, the cause is the
parse, and the case's alternatives show the likely misreads.
