# Why the engine declines: DEV split, real parses (2026-12-13)

**What this is.** For each of the 55 DEV problems the engine declined in the
`gemini-3.1-flash-lite` run (`eval/dev_results_2026-12-13.md`, "after naming fixes" column:
36 "declined, missing knowns" + 19 "declined, no card"), this file gives the reason, read
from the saved reply, the replay's `cards_considered` / `plan_attempts`, and the problem
itself. Its purpose is to choose what to build next.

**What this is NOT.** It is not an accuracy number. These are DEV problems, already used to
build cards and rename rules, so every count below says where to work next, not how well
the engine does. TEST was not opened. No model calls were made: the saved replies were
replayed offline through this branch's code (62 cards), giving the same 16 + 1 Verified,
11 Needs review, 36 + 19 declined as the results file.

**What-if replays.** Where a row says "sim", the saved reply was edited the way the
proposed fix would change it (a name, an added known, an intermediate value a chain would
hand over), and the edited reply was run through the real pipeline (parse, normalize,
solve, review, score), still offline. "Verified match" / "Needs review" is what that
replay returned. A sim shows the fix is sufficient *if the parse does it*; it does not
show a model will. Hand-checked formulas ("hand") were computed outside the engine.

Licensing: UGPhysics is CC-BY-NC-SA. Only IDs, card and variable names, dataset answer
values and our own paraphrases (at most ~8 words) appear here. CM-n = ClassicalMechanics-n,
CE-n = ClassicalElectromagnetism-n. MK = declined, missing knowns; NC = declined, no card.

## Categories

- **A** the problem states the value but the parse left it out.
- **B** the value is stated as a word or relation the parse cannot express (a ratio,
  "doubled", "stands still", "open-circuited", a harmonic implied by the setup).
- **C** the value has to come from an earlier step: a chain of cards, or arithmetic on
  given values, with no single card.
- **D** the parse used a name no card reads (naming gap; names listed).
- **E** out of scope for the engine: derivation, calculus, vectors, scaling argument,
  conceptual answer. **E-data**: the row lacks the data (it continues an earlier part or
  needs a figure), so no parse can fix it.
- **F** parse error: the wrong quantity or value.
- **G** (added here) one standard formula answers it, but no card computes it: a new-card
  candidate. Kept apart from C and E because the fix is a card, not a parse change.

Each row has one primary category (the first blocker a fix must remove); secondary ones
follow in brackets.

## Summary

| Category | Mechanics | E&M | Total |
|---|---|---|---|
| A parse omitted a stated value | 0 | 0 | 0 (secondary in 3) |
| B value in words / a relation | 4 | 1 | 5 |
| C needs an earlier step (chain) | 9 | 0 | 9 |
| D naming gap | 2 | 4 | 6 |
| E derivation, calculus, vectors, conceptual | 15 | 4 | 19 |
| E-data data not in the row | 8 | 4 | 12 |
| F parse error | 1 | 0 | 1 |
| G single formula, no card | 2 | 1 | 3 |
| **total declined** | **41** | **14** | **55** |

- **31 of 55 (E + E-data) are out of reach** for a formula-card engine whatever the parse
  does. 24 are addressable.
- **Pure omission (A) is never the first blocker.** Where the parse dropped a stated value
  (CM-1592, CM-2039, CM-2108) there was no card or chain that could use it, and in
  CM-2108 the omitted solar constant had no glossary name to go under.
- **All 6 D rows are the pass-4 cards.** The replies were written before those cards'
  names were in the prompt's glossary, so the names did not exist for the model. The
  three renames already in `normalize_parse` cover the older naming gaps.
- **The model often knew the missing value and wrote it in `notes`**: "second overtone is
  n=3 / n=5" (CM-1545), "assuming the fundamental" (CM-2223), "the observer is stationary"
  (CM-2239), "d_gap_final = 2 * d_gap_initial" (CE-87), "the fundamental" (CM-1573). The
  prompt gives it no way to state such a value: only a number with a quoted source.

## Per problem

### Mechanics (41)

| ID | Outcome | Nearest card(s) | Missing / what blocks it | Cat. | Evidence |
|---|---|---|---|---|---|
| CM-1533 | MK | MECH-KIN-1D | v0, a, t; motion is not constant acceleration (cubic x(t), velocity reverses) | E | calculus |
| CM-1539 | NC | none (no card outputs P) | resistive force from a given v(t) law, then power | E | calculus |
| CM-1545 | MK | WAVE-PIPE-CLOSED-LENGTH | f, n_harmonic: f = 3 x 300 Hz (open pipe's 2nd overtone), n = 5 for the closed pipe. Parse wrote `f_fundamental_open` | C [D, B] | sim chain: 0.4583 m vs 0.458, Needs review |
| CM-1552 | NC | none (MECH-KIN-PROJ has no impact angle) | impact angle after a horizontal launch from height; parse computed v0 = 7.1 itself | C [F] | hand: horizontal-launch card gives 54.1 deg vs 54 |
| CM-1553 | MK | MECH-KIN-1D (7 considered) | relative-velocity triangle, rain vs train | E | vectors |
| CM-1573 | MK | WAVE-STRING-FIXED | n_harmonic; names `L_string`, `v` (card reads `L_rod`, `v_rod`) | D [B] | sim with L_rod, n = 1: 5000 vs 5000, Verified match (also via WAVE-STRING-FIXED with n = 1) |
| CM-1578 | MK | MECH-MOM-INELASTIC | energy bookkeeping, answer as a multiple of m g; parse used `d_stop`, `KEi` | E [F] | symbolic in mg |
| CM-1591 | NC | none (WAVE-STRING-TENSION is the nearest) | hanging weight given as "100 times the string's mass" (a ratio); no card for pulse time on such a string | B [G] | hand: L = 100 g t^2 = 9.8 m vs 9.8 |
| CM-1592 | NC | none | phase difference 45 deg omitted; no card for d = 2A sin(dphi/2) | G [A] | hand: 0.0153 vs 0.0153 |
| CM-1596 | MK | SHM-AMPLITUDE-COMBINE | coef_cos = 0 implied by a pure-sine wave; amplitude is read straight off | B | low value: nothing to compute |
| CM-1600 | MK | WAVE-ECHO-BEAT | parse wrote `f_beat` (known and unknown); card reads `N_beats`, `t_count` | D [F: model put its own 1.5 in the knowns] | sim with N_beats, t_count: 1.5 vs 1.5, Needs review (t_count from "half a minute" is not a written number) |
| CM-1629 | MK | MECH-KIN-PROJ | theta_deg ("horizontal" = 0), but the card is level-ground; needs fall time from h, then horizontal motion; parse's ground-frame v0 = -7.1 is the wrong frame for the separation asked | C [B, F] | hand: 12 m/s x 1 s = 12 vs 12 |
| CM-1638 | MK | WAVE-FROM-EQUATION, SHM-SPRING-PERIOD | period ratio for a pipe in moving air | E | derivation |
| CM-1645 | MK | EM-ELEC-COULOMB, EM-MAG-FORCE-WIRE, EM-ELEC-IMAGE-PLANE | momentum flux with components | E | vectors |
| CM-1662 | MK | MECH-ROT-TORQUE | inertia tensor projected on an axis | E | tensor |
| CM-1670 | MK | WAVE-STRING-TENSION | n_harmonic, f: two consecutive resonances (`f1`, `f2`, unrecognized) give f1 = 1320 - 880 = 440 Hz | C [D] | sim (f = 440, n = 1): 50.26 N vs 50.3, Needs review |
| CM-1747 | MK | WAVE-PIPE-CLOSED | list of higher odd harmonics of a stated lowest one (3 values) | G | hand: 21, 35, 49 vs 21, 35, 49 |
| CM-1990 | MK | WAVE-DOPPLER-SOURCE-SPEED | v_observer = 0 (the listener stands still) | B | sim: 17.37 vs 17.4, Needs review (a stated distance unused) |
| CM-2006 | NC | none; WAVE-DOPPLER after a step | v_source = omega r, then Doppler; asked `f_approach` (an input of WAVE-DOPPLER-PASSBY) instead of `f_observed` | C [D, B] | sim chain: 550 vs 550, Needs review. Note: the dataset uses the full omega r although the listener sits inside the circle |
| CM-2039 | NC | none | wavelength from v and f, then phase from path difference and source phases; distances and source phases omitted; `delta_phi` unrecognized | C [A, D] | hand: 0 vs 0 |
| CM-2045 | NC | none | lambda is defined in an earlier part; `epsilon` unrecognized | E-data | - |
| CM-2056 | NC | none | centroid by symmetry | E | conceptual |
| CM-2061 | MK | SHM-AMPLITUDE-COMBINE | superposition with polarization geometry | E | vectors |
| CM-2066 | NC | none | phasor triangle, two trig steps; `A1`, `phase_difference` unrecognized | E | geometry |
| CM-2108 | MK | MECH-ROT-TORQUE | energy in (solar constant x area x time x efficiency), then rotational KE, then omega; solar constant omitted (no glossary name) | C [A] | hand: 1136 vs 1.1e3 |
| CM-2187 | MK | MECH-KIN-1D | a: slides up, stops, slides back (MECH-DYN-INCLINE-UP, then down-slope kinematics) | C | hand chain: 0.0641 vs 0.064 |
| CM-2206 | MK | MECH-GRAV-ORBIT, MECH-CIRC-FRICTION, EM-MAG-LORENTZ-CIRCULAR | radius of curvature in polar coordinates | E | calculus |
| CM-2221 | MK | WAVE-STRING-FIXED | wave speed from an earlier part | E-data | - |
| CM-2223 | MK | WAVE-STRING-TENSION | n_harmonic = 1 ("form an antinode", one loop) | B | sim: 15.31 vs 15.3, Verified match (see the grounding note) |
| CM-2239 | MK | WAVE-ECHO-BEAT | asked `f_echo` (what the moving truck hears back); the listener hears `f_wall`; speed given as `v_source`, card reads `v_away_wall` | F [D, B] | sim (f_wall, v_away_wall): 996.98 vs 997, Verified match |
| CM-2256 | MK | WAVE-STRING-FIXED | wave speed from an earlier part | E-data | - |
| CM-2272 | NC | none | the other ball is described in an earlier part | E-data | - |
| CM-2301 | MK | MECH-MOM-INELASTIC | rigid cube about its body diagonal | E | derivation |
| CM-2306 | MK | MECH-MOM-INELASTIC | orbit energy ratio after a sudden charge change | E | derivation |
| CM-2330 | NC | none | base values from an earlier part, two equations | E-data | - |
| CM-2364 | NC | none | initial phase; depends on sin/cos convention | E | convention |
| CM-2589 | MK | MECH-DYN-ATWOOD, MECH-DYN-INCLINE | mechanism geometry not in the row | E-data | - |
| CM-2632 | MK | WAVE-DOPPLER | v_observer (listener at rest) and v_source = omega r | C [B] | sim chain: 458.3 vs 458, Needs review; same inside-the-circle note as CM-2006 |
| CM-2666 | MK | MECH-ROT-TORQUE | two hinged rods, initial angular accelerations | E | derivation |
| CM-2705 | MK | MECH-KIN-1D | flywheel energy comes from an earlier part | E-data | - |
| CM-2819 | MK | MECH-MOM-INELASTIC | flywheel energy comes from an earlier part | E-data | - |

### Electromagnetism (14)

| ID | Outcome | Nearest card(s) | Missing / what blocks it | Cat. | Evidence |
|---|---|---|---|---|---|
| CE-17 | MK | EM-CAP-PARALLEL-IDENTICAL, EM-CAP-PARALLEL-THREE | C scales with linear size | E | scaling |
| CE-23 | NC | none reached; EM-IND-BALLISTIC-COIL fits | names `A`, `R1`, `R2`, `q1_abs`, `B` (card reads `A_coil`, `R_winding`, `R_galv`, `q_ballistic`, `B_search`) and the two normal-to-field angles (words) | D [B] | sim with card names: 0.05 vs 0.05, Needs review (angles from words) |
| CE-30 | NC | none reached; EM-ELEC-IMAGE-PLANE-INDUCED fits | names `q_abs`, `Q` (card reads signed `q_near_plane`, `Q_induced_plane`) | D | sim: -2e-6 C vs -2 uC, Needs review |
| CE-50 | MK | THERMO-FIRST-LAW (via `delta_U`) | two connected spheres share charge; energy change. Parse is good (`R_sphere`, `R_shell`, `Q`, `delta_U`); no card | G | hand: -1.87e-4 J vs -1.9e-4 |
| CE-62 | MK | EM-IND-SOLENOID | L scales with linear size | E | scaling |
| CE-87 | MK | EM-CAP-ISOLATED-GAP-WORK | d_gap_final: "double the gap" | B | sim (d_gap_final = 0.02): 8.85e-5 vs 8.9e-5, Needs review (0.02 is not written) |
| CE-265 | NC | none reached; EM-TLINE-REFLECTION-Y fits | `K_terminal` (card output `Gamma_refl`) and Y_term = 0 for the open far end | D [B] | sim: 1 vs 1, Verified match |
| CE-304 | MK | EM-IND-SOLENOID | the solenoid is from an earlier part; parse asked `L_self` for a mutual inductance | E-data [F] | - |
| CE-335 | MK | EM-ELEC-FIELD-POINT | field inside the conducting wall | E | conceptual |
| CE-344 | NC | none | field outside an ideal core | E | conceptual |
| CE-395 | NC | none | circuit is from an earlier part | E-data | - |
| CE-405 | MK | EM-CIRC-OHM-DC | circuit figure not in the row | E-data | - |
| CE-482 | NC | none | field value not in the row; relativistic deflection | E-data | - |
| CE-519 | NC | none reached; EM-TLINE-REFLECTION fits | `K_input` (card output `Gamma_refl`) and Z_term = 0 for the ideal source end | D [B] | sim: -1 vs -1, Verified match |

## Grounding note (affects how much the sims can be trusted)

Three sims came back Verified on a value the model wrote from words, not digits:
n_harmonic = 1 (CM-2223, CM-1573) and Y_term / Z_term = 0 (CE-265, CE-519). Their source
phrases hold no digit, so grounding falls back to every number in the text (as its
docstring says), and an unrelated "1" (a 1 m length) or "0" (t = 0 in a pulse definition)
grounds them. CM-1990's v_observer = 0 is grounded the same way. That is a coincidence,
not a check: a value from words that no stray number happens to match comes back
Needs review (CM-2239's v_observer = 0, whose text has no lone 0; CE-87's d_gap_final =
0.02). So a fix that adds values
from words should give them explicit engine provenance (a named object or word rule,
like "from rest"), not leave them to the model plus grounding. `grounding.py` is being
edited on another branch, so this is reported, not changed.

## Top 5 next steps, by problems unlocked

"Unlock" means the answer would match the dataset in a sim or a hand check. Whether it
is Verified or Needs review is stated. 31 of the 55 cannot be unlocked by any of these.

### 1. Re-parse the six pass-4 problems with the current glossary, plus one prompt line (6)

Unlocks CM-1573, CE-265, CE-519 (sim: Verified match), CM-1600, CE-23, CE-30 (sim: right
answer, Needs review). The cards exist; the saved replies predate their names. Add to
`PARSE_PROMPT` (in `engine/parse.py`, not edited here) after the "starts from rest" rule:

> - A reflection coefficient (K, Γ, ρ at an end of a line) is `Gamma_refl`. An
>   open-circuited end is `Y_term` = 0; a short circuit, or a source with negligible
>   internal resistance at that end, is `Z_term` = 0. Report only the end the question
>   asks about, and quote the words.

Cost: 6 model calls (needs the owner's go-ahead). Risk: low for the engine (no code); the
model may still pick old names, and CE-265's text names both an ideal source and an open
end, so a parse that reports both closes both reflection cards and the engine will ask
for arbitration rather than answer. That is the safe failure.

### 2. Two-step chains for the chains that recur (6)

One card's output, or a product of two givens, feeds the next card. Seen in DEV:

| Chain | IDs | Evidence |
|---|---|---|
| v_source = omega r, then WAVE-DOPPLER | CM-2006, CM-2632 | sim: 550 and 458.3, both match, Needs review |
| f_n = n f_1 (overtone or consecutive resonances), then a pipe/string card | CM-1545, CM-1670 | sim: 0.4583 m and 50.26 N, match, Needs review |
| MECH-DYN-INCLINE-UP (t_stop, d_up), then down-slope kinematics for the rest of the time | CM-2187 | hand: 0.0641 vs 0.064 |
| power x area x time x efficiency, then rotational KE = I omega^2 / 2 | CM-2108 | hand: 1136 vs 1.1e3 |

Risk: medium. Each link can compound a misread, so chained answers should stay Needs
review until each link has its own check, and the intermediate values must be shown. The
omega r chain matches a dataset key that uses the full rim speed although the listener
is inside the circle (the line-of-sight component there is smaller); building it would
fit the key, not necessarily the physics. CM-2632 also needs step 4's v_observer = 0.
The harmonic-arithmetic chain is the narrowest and cleanest to start with.

### 3. New cards that the existing parse vocabulary already reaches (5)

| Card (proposed) | Inputs -> output | IDs | Evidence |
|---|---|---|---|
| Horizontal launch from a height | v0, h, g -> t_fall, x_land, theta_impact_deg | CM-1552, CM-1629 | hand: 54.1 deg, 12 m |
| Two conducting spheres joined | Q, R_1, R_2 -> energy change (new output name, not `delta_U`) | CE-50 | hand: -1.87e-4 J |
| Separation of one point's positions at a phase difference | A_amp, dphi -> distance | CM-1592 | hand: 0.0153 |
| Closed-pipe higher resonances from the lowest one | f_1 -> 3 f_1, 5 f_1, 7 f_1 | CM-1747 | hand: 21, 35, 49 |

Risk: low to medium. Each needs the same treatment as passes 1-4 (new output names,
independent verify route) and a fresh parse to reach it. CE-50's parse asked `delta_U`,
which THERMO-FIRST-LAW already owns, so the card must use a new output name and the
glossary must say so. CM-1629 and CM-1552 need the frame stated (the separation from the
helicopter uses the 12 m/s relative speed; the impact angle uses the ground-frame 7.1),
and the parse in CM-1552 did that subtraction itself, which the prompt forbids. CM-1747
needs the scorer to accept a list. CM-1592 also needs the parse to keep the 45 deg.

### 4. Word-value fills with engine provenance: stationary listener, single loop (2, plus 2 enabled)

Unlocks CM-2223 (sim: Verified match) and CM-1990 (sim: right, Needs review because a
stated distance is unused). Also supplies v_observer = 0 for the step-2 chains CM-2632
and CM-2006. Two `NAMED_OBJECTS` entries in `engine/variable_glossary.py`, both
`only_if_missing` and, like every named object, filled only for a card that solves for
something asked:

- `stationary_listener`: words "stands", "standing", "stationary observer",
  "stationary listener" -> {v_observer: 0}. Only Doppler cards read v_observer.
- `single_loop`: words "one loop", "a single loop", "one antinode", "an antinode" ->
  {n_harmonic: 1}, with an `unless` for "antinodes" and any harmonic or overtone word.

Risk: low to medium. An observer standing on a moving platform would be filled wrongly
(only_if_missing keeps a stated speed). "An antinode" is weaker than "one loop": CM-2223
asks for the condition to form one, and a problem saying "an antinode at the free end" is
not n = 1. Counter-cases must be in CI. A transmission-line fill (open end -> Y_term = 0,
ideal source -> Z_term = 0) should NOT be a named object: CE-265's text contains both
phrases, both reflection cards are needed for `Gamma_refl`, so both would fill. Keep that
one in the prompt (step 1).

### 5. Two prompt rules: the echo quantity and stated factors (2)

- CM-2239 (sim: Verified match once the parse asks `f_wall` with `v_away_wall`). Add:

  > - Sound reflected from a wall or building: a listener standing still hears the
  >   frequency arriving at the wall, `f_wall`. `f_echo` is only what the moving source
  >   itself hears back. The source's speed away from the wall is `v_away_wall`.

- CE-87 (sim: right answer, Needs review). "Double the gap" has no number to quote. Better
  than asking the model to multiply (the prompt forbids computing) is a factor form the
  engine applies: `"d_gap_final": {"factor": 2, "of": "d_gap_initial", "source": "double
  the gap"}`, with the product recorded as engine provenance so grounding does not flag
  it. The same form expresses CM-1591's "100 times the string's mass" (which also needs a
  card) and the harmonic arithmetic in step 2.

Risk: the echo rule is low (one card, wording only). The factor form is a parse-format
change touching `parse.py` and grounding, both being edited elsewhere: medium, and it
should land after those branches.

## Code changes

None. No category-D gap has a safe narrow rename that unlocks anything on its own:

- `K_terminal`, `K_input` -> `Gamma_refl` closes nothing without Y_term / Z_term (step 1).
- CE-30's `q_abs` -> signed `q_near_plane` would assume a positive charge; a negative one
  would flip the sign of a Verified answer.
- CM-2239's `f_echo` / `v_source` -> `f_wall` / `v_away_wall` changes the asked quantity,
  not its name; a problem that really asks what the moving source hears would answer
  wrongly.
- CE-23's `A`, `R1`, `R2`, `q1_abs`, `B` are too generic to rename from the parse alone,
  and the two angles would still be missing.
- CM-1600's parse has no beat count or time to rename.

## How to reproduce

Offline replay: `eval/run_benchmark.py`'s `full_run(..., replay_only=True)` on the saved
`gemini-3.1-flash-lite` replies for the 83 DEV IDs (the replies are not committed). The
what-if replays replace one saved reply at a time with the edited parse described in the
Evidence column and run the same `full_run`. No model calls, no TEST data.
