# DEV-split gap analysis (hand parse, engine side)

**What this is.** A reading of the 83 problems in the frozen DEV split (`eval/split_dev.txt`),
done by hand on 2026-12-10, with no model calls. For each problem: is it (a) already covered by
an existing formula card, (b) coverable by a new card that is clean, general and safe, or (c)
out of reach for a single card (needs a derivation, several chained steps, vectors, calculus,
or data the row does not contain)?

**What this is NOT.** It is not an accuracy number and must not be quoted as one. Where a
problem was run, the knowns/unknowns were written **by hand** as a correct parse would emit
them and fed straight to `solve_physics_problem`; the real parser (an LLM) was not involved,
so parse errors, which dominate real-world misses, are excluded by construction. It covers
the DEV split only. The TEST split was not opened. Answers were compared with
`eval/answer_match.compare` (2% relative tolerance), with the engine's SI value scaled into
the dataset's stated unit.

Licensing: UGPhysics is CC-BY-NC-SA. This file holds only problem IDs, dataset topic labels,
dataset answer values, and our own short descriptions. No problem or solution text.
Short ids in the text: CM-n = ClassicalMechanics-n, CE-n = ClassicalElectromagnetism-n.

## Summary

| Category | DEV problems |
|---|---|
| (a) covered by an existing card | 10 |
| (b) new card, BUILT (pass 1: 11, pass 2: 8, pass 3: 1, pass 4: 7) | 27 |
| (b) coverable by a new card, not built | 0 |
| (c) out of reach for one card | 46 |
| total | 83 |

| Subject / topic (dataset labels) | (a) | (b) built | (b) not built | (c) | total |
|---|---|---|---|---|---|
| Classical Electromagnetism / Circuit Analysis | 1 | 5 | 0 | 6 | 12 |
| Classical Electromagnetism / Electrostatics | 2 | 3 | 0 | 2 | 7 |
| Classical Electromagnetism / Magstatics | 0 | 4 | 0 | 1 | 5 |
| Classical Mechanics / Central Force Motion | 0 | 0 | 0 | 2 | 2 |
| Classical Mechanics / Particle Dynamics | 2 | 1 | 0 | 13 | 16 |
| Classical Mechanics / Rigid-Body Dynamics | 0 | 0 | 0 | 7 | 7 |
| Classical Mechanics / Vibrations and Waves | 5 | 14 | 0 | 15 | 34 |

The 46 in (c), by our own reading: several chained steps, a derivation or a scaling
argument (22); vectors, rigid bodies or calculus (12); data missing from the row because it
continues an earlier part or needs a figure (8); conceptual or convention-only answers (4).

## Hand-parse check: before and after the new cards

| Set | DEV problems | BEFORE (40 cards) | AFTER pass 1 (45 cards) | AFTER pass 2 (54 cards) | AFTER pass 3 (55 cards) | AFTER pass 4 (62 cards) |
|---|---|---|---|---|---|---|
| (a) existing cards | 10 | 9 match, 1 mismatch (CE-21, dataset slip), all verified | unchanged | unchanged | unchanged | unchanged |
| (b) built in pass 1 | 11 | 0 answered (all `no_deterministic_path`) | 11 match, all `verified` | unchanged | unchanged | unchanged |
| (b) built in pass 2 | 8 | 0 answered (all `no_deterministic_path`) | 0 answered | 8 match, all `verified` | unchanged | unchanged |
| (b) built in pass 3 | 1 | 0 answered (`no_deterministic_path`) | 0 answered | 0 answered | 1 match, `verified` | unchanged |
| (b) built in pass 4 | 7 | 0 answered (all `no_deterministic_path`) | 0 answered | 0 answered | 0 answered | 6 match, 1 mismatch (CE-54, dataset error), all `verified` |
| **total answered and matching** | 83 | **9** | **20** | **28** | **29** | **35** (36 answered) |

Same caveat as before: these are hand parses run through the engine, so 35/83 says which
DEV problems the cards can answer when the parse is right. It is not an accuracy number.

Pass 4 built: WAVE-ROD-CLAMPED-MIDDLE (CM-1573), WAVE-BEATS-COUNT (CM-1600),
EM-IND-BALLISTIC-COIL (CE-23), EM-TLINE-REFLECTION (CE-519), EM-TLINE-REFLECTION-Y (CE-265),
EM-ELEC-IMAGE-PLANE-INDUCED (CE-30), EM-IND-COAXIAL-MUTUAL (CE-54, answers the derivation,
not the dataset; see pass 4 below).

Informational, not counted: CM-1573 (a rod clamped at its middle) also gives the dataset's
5000 m/s through WAVE-STRING-FIXED, as before; it is now counted through its own card,
WAVE-ROD-CLAMPED-MIDDLE, which allows only odd modes. CM-1545 gives the dataset's 0.458 m
through the new WAVE-PIPE-CLOSED-LENGTH only if the parse does the first step itself (the
open pipe's second overtone is 3 x 300 = 900 Hz, and a closed pipe's second overtone is
n = 5), so it stays in (c).

CE-21: the engine's 1.113e-10 C is right. The dataset's own solution writes Q = 4 pi eps0 r V
with r = 1 cm and V = 100 V, which is 1.11e-10 C, and then prints 1.11e-11. It stays a
mismatch here because that is what the dataset says.

## Cards built from (b)

### Pass 1 (11 DEV problems)

Chosen by how many DEV problems each covers and how standard the physics is. Every one uses
new output names, so `retrieve()` never pulls it into an existing problem; all checks are in
`dev_split_cards()` in `eval/ci_check.py`.

| Card | Knowns -> outputs | DEV ids | Independent verify route |
|---|---|---|---|
| WAVE-STRING-TENSION | L_string, n_harmonic, f, mu_linear, g -> T_string, m_hang | CM-1670, CM-1684, CM-2223, CM-2255 | v = sqrt(T/mu) run forwards must give back f_n = n v / 2L; m g = T |
| WAVE-TUBE-ENERGY | I_wave, v_wave, f, d_tube -> u_avg, u_max, E_lambda | CM-1624, CM-1608 | power x period for the energy per wavelength; numeric average of u_max sin^2 for u_avg |
| SHM-Q-ENERGY-DECAY | f, t_decay, energy_fraction -> Q_factor | CM-1650, CM-2213 | amplitude envelope exp(-omega t / 2Q), squared, must equal the energy fraction |
| EM-TLINE-LOSSLESS | Z0, v_wave, V_pulse, t_pulse -> C_per_m, L_per_m, E_pulse | CE-109, CE-165 | sqrt(L'/C') = Z0 and 1/sqrt(L'C') = v; pulse energy from stored E and B field energy over its length v t |
| EM-IND-SOLENOID | mu_0, N_turns, l_coil, r_coil -> L_self | CE-101 | field energy B^2/(2 mu0) x volume = L I^2 / 2 |

### Pass 2 (9 cards, 8 DEV problems)

Chosen from the 16 unbuilt (b) rows for being clean, general textbook physics. Same rules:
new output names (no new output collision; `audit_symbol_collisions` shows none involving
these cards), equations built in symbols with inputs substituted last, an independent
verify route, `must_be_positive` where the sign is fixed. All checks are in
`dev_split_cards_2()` in `eval/ci_check.py`.

| Card | Knowns -> outputs | DEV ids | Independent verify route |
|---|---|---|---|
| WAVE-PIPE-OPEN-LENGTH | v_sound, f, n_harmonic -> L_pipe_open | CM-1657 | the existing WAVE-PIPE-OPEN equation run forwards gives back f |
| WAVE-PIPE-CLOSED-LENGTH | v_sound, f, n_harmonic -> L_pipe_closed | (CM-1545, parse-chained, not counted) | WAVE-PIPE-CLOSED run forwards gives back f; an even n is flagged |
| WAVE-DOPPLER-PASSBY | f_approach, f_recede, v_sound -> v_passby, f_source | CM-1572 | both pitches come back through WAVE-DOPPLER; speed >= sound flagged |
| WAVE-DOPPLER-SOURCE-SPEED | f_source, f_observed, v_sound, v_observer -> v_source (signed), v_source_abs | CM-1990 | WAVE-DOPPLER forwards gives back f_observed; speed >= sound flagged |
| WAVE-POINT-SOURCE-DISTANCE | P_source, u_avg, v_wave -> r_source | CM-1593 | energy in a shell of thickness v dt equals P dt |
| MECH-STOPPING-FORCE | m, g, h_fall, d_stop -> F_stop | CM-1634 | kinematics: v^2 = 2gh, a = v^2/2d, F = m(g + a) |
| EM-IND-TOROID-GAP | mu_0, N_turns, A_core, r_ring, gap_width, mu_r -> L_toroid | CE-6 | magnetic energy in iron + gap = L I^2 / 2; gap longer than the ring flagged |
| EM-CAP-ISOLATED-GAP-WORK | epsilon_0, A_plate, d_gap_initial, d_gap_final, V_charged -> W_gap (signed) | CE-87 | plate attraction Q sigma / 2 eps0 times the gap change |
| EM-ELEC-SHELL-PRESSURE | epsilon_0, Q_shell, R_shell -> sigma_shell, p_shell | CE-38 | virtual work: -dU/dR of Q^2/(8 pi eps0 R), numerically, over 4 pi R^2 |

CE-38 needed one change to pass: the pipeline's residual check is absolute (1e-4), and at
3.6e16 Pa one float step is about 4 Pa, so `p = sigma^2/(2 eps0)` was flagged on rounding
alone. The card writes the same equation as `2 eps0 p = sigma^2`, which keeps the checked
residual at the scale of sigma^2. Other cards with very large outputs could hit the same
limit; the pipeline was not changed here. (Later fixed in the pipeline: the residual check
is now relative to the size of the equation's terms, and the card is back to the plain
`p = sigma^2/(2 eps0)`; see the "relative residual tolerance" CI check.)

A mutation test was run: dropping the `1 +` in MECH-STOPPING-FORCE (the classic "forgot the
weight" slip) made `dev_split_cards_2` FAIL. Its DEV value moved only 1% (inside the 2%
match tolerance), so the failure came from the independent verify route and the hand
check, not from the dataset comparison. Restored afterwards.

External checks are hand computations from the same textbook formulas with different
numbers (stated in the test comments); no printed textbook value was verified without
network access, so none is claimed.

### Pass 3 (1 card, 1 DEV problem)

The "best next" row left over from pass 2. Same rules; checks in `dev_split_cards_3()`.

| Card | Knowns -> outputs | DEV ids | Independent verify route |
|---|---|---|---|
| EM-CAP-LEAKY-MEDIUM | epsilon_0, epsilon_r, sigma_cond, R_leak -> C_leak, tau_relax | CE-58 | concentric spheres with the same R give C from the capacitor formula; a parallel-plate cell's R x C gives tau; epsilon_r < 1 flagged |

C R = eps/sigma holds for any electrode shape because R and C come from the same field
pattern, so the card takes no geometry. tau_relax = eps/sigma needs no R, and partial
closure answers it alone. A 1% error put into the card's C (inside the 2% DEV match
tolerance) made `dev_split_cards_3` FAIL through the verify route and the hand checks.

### Pass 4 (7 cards, 7 DEV problems)

The seven rows earlier passes had left "coverable, not built". Each one turned out to fit a
clean, general card once its awkward part was given a proper input name (an open end as a
conductance, the flux change as two angles, the induced charge as a signed input). Same
rules: new output names, equations in symbols with inputs substituted last, an independent
verify route; where a division by zero is possible (no flux change, a load of exactly -Z0,
a zero distance) the equation is written in product form, so those inputs decline instead
of returning an infinity. All checks are in `dev_split_cards_4()` in `eval/ci_check.py`.

| Card | Knowns -> outputs | DEV ids | Independent verify route |
|---|---|---|---|
| WAVE-ROD-CLAMPED-MIDDLE | L_rod, n_harmonic (odd), f -> v_rod, lambda_rod | CM-1573 | mode shape cos(2 pi x / lambda): no strain at the far free end, no motion at the clamp (fails for even n); v / lambda gives back f |
| WAVE-BEATS-COUNT | N_beats, t_count -> delta_f_beat | CM-1600 | two cosines delta_f apart are synthesised over t_count and their quiet dips counted; must equal the stated count |
| EM-IND-BALLISTIC-COIL | q_ballistic, N_turns, A_coil, R_winding, R_galv, theta_n_initial_deg, theta_n_final_deg -> B_search, dPsi_link | CE-23 | Faraday's emf N B A sin(theta) dtheta/dt integrated over the turn (midpoint sum) gives back the charge read; non-positive resistance, turns or area flagged |
| EM-TLINE-REFLECTION | Z0, Z_term -> Gamma_refl | CE-519 | at the terminal V = 1 + Gamma, I = (1 - Gamma)/Z0 must obey V = Z_term I, and the absorbed power must equal incident minus reflected; a negative load flagged |
| EM-TLINE-REFLECTION-Y | Z0, Y_term -> Gamma_refl | CE-265 | same, with I = Y_term V (an open end is Y_term = 0) |
| EM-ELEC-IMAGE-PLANE-INDUCED | q_near_plane (signed), d_plane -> Q_induced_plane, sigma_foot_plane | CE-30 | Coulomb field of q and its image just above the plane, eps0 E_z integrated over the plane (quadrature) gives the total, and at the foot the density; d <= 0 flagged |
| EM-IND-COAXIAL-MUTUAL | mu_0, N_outer, l_outer, r_outer, N_inner, r_inner -> M_coax | CE-54 (derivation) | Neumann's loop-to-loop mutual inductance summed over the solenoid as a current sheet (elliptic integrals, quadrature); more than 1% apart means the inner coil is too big for a uniform-field card, and it is flagged |

The two reflection cards share the output Gamma_refl on purpose (an open end has no finite
impedance but a conductance of 0, a short the reverse). They never both close unless a
parse gives both Z_term and Y_term, and then the engine asks for arbitration; this is one
new entry in `audit_symbol_collisions` (13 now, was 12).

CE-54 is a dataset error. The dataset uses the long-solenoid field mu0 N1 I / l1 for an
outer coil 1 m long and 1 m in radius. At the centre of such a coil the field is
(l/2)/sqrt((l/2)^2 + r^2) = 0.447 of that, so M = 17.66 uH, not 39.5 uH; an exact Neumann
sum over the discrete turns gives 17.68 uH and over a current sheet with the small coil as
one loop 17.70 uH. The card answers the derivation, is tested against it, and the CI check
asserts it does NOT reproduce 39.5. It stays a mismatch in the count above, as CE-21 does.

Choices behind the other rows:
- CE-23: the flux change comes from two angles between the coil's NORMAL and the field, so
  the parse never has to state a factor. Both readings of the row's orientation wording (0 -> 90
  or 90 -> 0 deg) give the same flux change B A, and the CI check runs both.
- CE-519 / CE-265: the input reflection sees the generator's internal resistance as the
  termination (Z_term = 0 for an ideal source); the open far end is Y_term = 0.
- CE-30: a new card with a SIGNED input, rather than a sign added to EM-ELEC-IMAGE-PLANE
  (built on |q|, left untouched). The total -q needs no distance: partial closure answers
  it from q alone.
- CM-1573: its own card with an odd-n check, rather than widening WAVE-STRING-FIXED.
- CM-1600: small, but clean and general; its own output name, so the echo card's f_beat
  problems never retrieve it.

Mutation tests, each made, run, and restored with `git checkout`: swapping the reflection
sign (the current-coefficient slip), dropping the galvanometer's resistance, putting the
long-solenoid field into the mutual-inductance card, and halving the beat frequency each
made `dev_split_cards_4` FAIL, through the verify route as well as the DEV and hand values.
The long-solenoid mutation also failed the hand case of a long solenoid (1.1% off, over the
verify's 1%).

## Per-problem table

| DEV id | Dataset topic | Category | Card | Hand parse | BEFORE (40 cards) | AFTER (62 cards) |
|---|---|---|---|---|---|---|
| ClassicalElectromagnetism-101 | Circuit Analysis | b (built) | EM-IND-SOLENOID | {mu_0, N_turns, l_coil, r_coil} -> L_self | declined (no card) | 1.974e-2 H vs 1.97e-2: match |
| ClassicalElectromagnetism-109 | Circuit Analysis | b (built) | EM-TLINE-LOSSLESS | {Z0, v_wave} -> C_per_m, L_per_m (partial closure: no pulse data needed) | declined (no card) | 40 pF/m, 4.0e-7 H/m vs 40, 4e-7: match |
| ClassicalElectromagnetism-11 | Electrostatics | a | EM-ELEC-IMAGE-PLANE | {k_e, q_abs, d_plane} -> F | 0.8988 N vs 0.9: match | unchanged |
| ClassicalElectromagnetism-165 | Circuit Analysis | b (built) | EM-TLINE-LOSSLESS | {Z0, v_wave, V_pulse, t_pulse} -> E_pulse | declined (no card) | 2.25e-8 J vs 2.25e-8: match |
| ClassicalElectromagnetism-17 | Circuit Analysis | c | - | scaling argument (C goes as linear size) | not run | - |
| ClassicalElectromagnetism-21 | Electrostatics | a | EM-ELEC-SPHERE-POTENTIAL | {k_e, R_sphere, V_surface} -> Q_sphere | 1.113e-10 C vs 1.11e-11: MISMATCH, dataset slip (its own formula 4 pi eps0 r V gives 1.11e-10) | unchanged |
| ClassicalElectromagnetism-23 | Magstatics | b (built, pass 4) | EM-IND-BALLISTIC-COIL | {q_ballistic, N_turns, A_coil, R_winding, R_galv, theta_n_initial_deg = 0, theta_n_final_deg = 90} -> B_search | not run | 0.05 T vs 0.05: match (90 -> 0 also 0.05) |
| ClassicalElectromagnetism-246 | Circuit Analysis | a | EM-CIRC-OHM-DC | {V, I} -> R_dc | 1000 ohm vs 1 kOhm: match | unchanged |
| ClassicalElectromagnetism-265 | Circuit Analysis | b (built, pass 4) | EM-TLINE-REFLECTION-Y | {Z0, Y_term = 0 (open end)} -> Gamma_refl | not run | 1 vs 1: match |
| ClassicalElectromagnetism-30 | Electrostatics | b (built, pass 4) | EM-ELEC-IMAGE-PLANE-INDUCED | {q_near_plane = +2e-6, d_plane} -> Q_induced_plane | not run | -2e-6 C vs -2 uC: match |
| ClassicalElectromagnetism-304 | Circuit Analysis | c | - | missing data: refers to a solenoid from an earlier part | not run | - |
| ClassicalElectromagnetism-335 | Electrostatics | c | - | conceptual (field inside a conductor) | not run | - |
| ClassicalElectromagnetism-344 | Magstatics | c | - | conceptual (field outside an ideal core) | not run | - |
| ClassicalElectromagnetism-38 | Magstatics | b (built, pass 2) | EM-ELEC-SHELL-PRESSURE | {epsilon_0, Q_shell, R_shell} -> p_shell | declined (no card) | 3.576e16 Pa vs 3.6e16: match |
| ClassicalElectromagnetism-395 | Circuit Analysis | c | - | missing data: the circuit is from an earlier part | not run | - |
| ClassicalElectromagnetism-405 | Circuit Analysis | c | - | missing data: circuit figure not in this row | not run | - |
| ClassicalElectromagnetism-482 | Circuit Analysis | c | - | relativistic deflection, several steps; field value not in this row | not run | - |
| ClassicalElectromagnetism-50 | Electrostatics | c | - | charge sharing between two spheres, energy change (several steps) | not run | - |
| ClassicalElectromagnetism-519 | Circuit Analysis | b (built, pass 4) | EM-TLINE-REFLECTION | {Z0, Z_term = 0 (ideal source at the input)} -> Gamma_refl | not run | -1 vs -1: match |
| ClassicalElectromagnetism-54 | Magstatics | b (built, pass 4) | EM-IND-COAXIAL-MUTUAL | {mu_0, N_outer, l_outer, r_outer, N_inner, r_inner} -> M_coax | not run | 17.66 uH vs 39.5: MISMATCH, dataset error (long-solenoid field used for a coil as long as it is wide; Neumann sum gives 17.7) |
| ClassicalElectromagnetism-58 | Electrostatics | b (built, pass 3) | EM-CAP-LEAKY-MEDIUM | {epsilon_0, epsilon_r, sigma_cond, R_leak} -> C_leak | declined (no card) | 7.083e-11 F vs 7.08e-11: match |
| ClassicalElectromagnetism-6 | Magstatics | b (built, pass 2) | EM-IND-TOROID-GAP | {mu_0, N_turns, A_core, r_ring, gap_width, mu_r} -> L_toroid | declined (no card) | 1.145 H vs 1.14: match |
| ClassicalElectromagnetism-62 | Circuit Analysis | c | - | scaling argument (L goes as linear size) | not run | - |
| ClassicalElectromagnetism-87 | Electrostatics | b (built, pass 2) | EM-CAP-ISOLATED-GAP-WORK | {epsilon_0 = 8.9e-12 (stated), A_plate, d_gap_initial, d_gap_final, V_charged} -> W_gap | declined (no card) | 8.9e-5 J vs 8.9e-5: match (8.854e-5 with CODATA eps0, also a match) |
| ClassicalMechanics-1533 | Particle Dynamics | c | - | position polynomial; distance over an interval where the velocity reverses (calculus) | not run | - |
| ClassicalMechanics-1536 | Particle Dynamics | a | MECH-CIRC-FRICTION | {mu, g, omega} -> r | 0.98 m vs 0.98: match | unchanged |
| ClassicalMechanics-1539 | Particle Dynamics | c | - | resistive force from a given v(t) law, then power (calculus) | not run | - |
| ClassicalMechanics-1544 | Vibrations and Waves | a | WAVE-FROM-EQUATION | {k_wave, omega} (SI) -> lambda_ | 4 cm vs 4: match | unchanged |
| ClassicalMechanics-1545 | Vibrations and Waves | c | (WAVE-PIPE-CLOSED-LENGTH, parse-chained) | closed-pipe length from an open pipe's overtone: two steps. Informational: {v_sound, f = 900 (parse computes 3 x 300), n_harmonic = 5} -> L_pipe_closed | not run | informational 0.4583 m vs 0.458, not counted |
| ClassicalMechanics-1552 | Particle Dynamics | c | - | relative velocity + projectile, landing angle (vectors, two steps) | not run | - |
| ClassicalMechanics-1553 | Particle Dynamics | c | - | relative-velocity triangle (vectors) | not run | - |
| ClassicalMechanics-1561 | Vibrations and Waves | a | SHM-AMPLITUDE-COMBINE | {coef_sin, coef_cos} -> A_amp | 0.5 vs 0.5: match | unchanged |
| ClassicalMechanics-1565 | Particle Dynamics | c | - | two projectiles meeting at their apexes (multi-step) | not run | - |
| ClassicalMechanics-1566 | Particle Dynamics | a | MECH-GRAV-ESCAPE | {G, M, R} -> v_escape | 2375 m/s vs 2.37e3: match | unchanged |
| ClassicalMechanics-1572 | Vibrations and Waves | b (built, pass 2) | WAVE-DOPPLER-PASSBY | {f_approach, f_recede, v_sound} -> v_passby | declined (no card) | 37.78 m/s vs 37.8: match |
| ClassicalMechanics-1573 | Vibrations and Waves | b (built, pass 4) | WAVE-ROD-CLAMPED-MIDDLE | {L_rod, n_harmonic = 1, f} -> v_rod | informational run via WAVE-STRING-FIXED: 5000 m/s vs 5000 | 5000 m/s vs 5000: match |
| ClassicalMechanics-1578 | Particle Dynamics | c | - | energy bookkeeping with an answer in units of m*g | not run | - |
| ClassicalMechanics-1583 | Vibrations and Waves | a | WAVE-FROM-EQUATION | {k_wave, omega} (SI) -> v | 60 cm/s vs 60: match | unchanged |
| ClassicalMechanics-1591 | Vibrations and Waves | c | - | tension set by the string's own mass ratio; self-consistent solve for the length | not run | - |
| ClassicalMechanics-1592 | Vibrations and Waves | c | - | largest separation of one point's positions 45 deg apart in phase (one-off trig) | not run | - |
| ClassicalMechanics-1593 | Vibrations and Waves | b (built, pass 2) | WAVE-POINT-SOURCE-DISTANCE | {P_source, u_avg, v_wave} -> r_source | declined (no card) | 3.45e4 m vs 3.45e4: match |
| ClassicalMechanics-1596 | Vibrations and Waves | c | - | amplitude read straight off the wave equation; no computation for a card to do | not run | - |
| ClassicalMechanics-1600 | Vibrations and Waves | b (built, pass 4) | WAVE-BEATS-COUNT | {N_beats, t_count} -> delta_f_beat | not run | 1.5 Hz vs 1.5: match |
| ClassicalMechanics-1608 | Vibrations and Waves | b (built) | WAVE-TUBE-ENERGY | {I_wave, v_wave, f, d_tube} -> E_lambda | declined (no card) | 4.618e-7 J vs 4.62e-7: match |
| ClassicalMechanics-1624 | Vibrations and Waves | b (built) | WAVE-TUBE-ENERGY | {I_wave, v_wave, f, d_tube} -> u_avg, u_max | declined (no card) | 3.0e-5, 6.0e-5 J/m^3 vs 3.0e-5, 6.0e-5: match |
| ClassicalMechanics-1629 | Particle Dynamics | c | - | fall time then relative horizontal motion (two steps) | not run | - |
| ClassicalMechanics-1634 | Particle Dynamics | b (built, pass 2) | MECH-STOPPING-FORCE | {m, g, h_fall, d_stop} -> F_stop | declined (no card) | 7.918e4 N vs 7.9e4: match |
| ClassicalMechanics-1638 | Vibrations and Waves | c | - | organ pipe in moving air (Doppler in a moving medium), period ratio | not run | - |
| ClassicalMechanics-1643 | Vibrations and Waves | a | WAVE-FROM-EQUATION | {k_wave, omega} -> f | 15 Hz vs 15: match | unchanged |
| ClassicalMechanics-1645 | Particle Dynamics | c | - | momentum flux with vector components | not run | - |
| ClassicalMechanics-1650 | Vibrations and Waves | b (built) | SHM-Q-ENERGY-DECAY | {f, t_decay, energy_fraction} -> Q_factor | declined (no card) | 2321 vs 2.32e3: match |
| ClassicalMechanics-1657 | Vibrations and Waves | b (built, pass 2) | WAVE-PIPE-OPEN-LENGTH | {v_sound, f, n_harmonic = 1} -> L_pipe_open | declined (no card) | 0.55 m vs 0.55: match |
| ClassicalMechanics-1662 | Rigid-Body Dynamics | c | - | inertia tensor, axis projection | not run | - |
| ClassicalMechanics-1670 | Vibrations and Waves | b (built) | WAVE-STRING-TENSION | {L_string, n_harmonic=2, f=880, mu_linear} -> T_string; the parse must infer that 880/1320 Hz are harmonics 2 and 3 | declined (no card) | 50.26 N vs 50.3: match |
| ClassicalMechanics-1684 | Vibrations and Waves | b (built) | WAVE-STRING-TENSION | {L_string, n_harmonic=2, f, mu_linear, g} -> m_hang | declined (no card) | 3.827 kg vs 3.8: match |
| ClassicalMechanics-1717 | Central Force Motion | c | - | Moon escape speed from Earth ratios (scaling, several steps) | not run | - |
| ClassicalMechanics-1747 | Vibrations and Waves | c | - | closed-tube resonances from a lowest one (list of odd multiples; two steps via a length) | not run | - |
| ClassicalMechanics-1990 | Vibrations and Waves | b (built, pass 2) | WAVE-DOPPLER-SOURCE-SPEED | {f_source, f_observed, v_sound, v_observer = 0} -> v_source_abs (v_source = -17.37, receding) | declined (no card) | 17.37 m/s vs 17.4: match |
| ClassicalMechanics-2006 | Vibrations and Waves | c | - | source on a circle: v = omega R, then Doppler (two steps); the dataset uses the full omega R although the listener sits inside the circle | not run | - |
| ClassicalMechanics-2039 | Vibrations and Waves | c | - | phase difference from path lengths and source phases | not run | - |
| ClassicalMechanics-2045 | Particle Dynamics | c | - | planetary flattening (needs the theory, not a formula card) | not run | - |
| ClassicalMechanics-2056 | Particle Dynamics | c | - | centroid by symmetry / integration | not run | - |
| ClassicalMechanics-2061 | Vibrations and Waves | c | - | superposition with polarization geometry | not run | - |
| ClassicalMechanics-2066 | Vibrations and Waves | c | - | phasor triangle | not run | - |
| ClassicalMechanics-2108 | Rigid-Body Dynamics | c | - | solar energy -> flywheel angular speed (several steps) | not run | - |
| ClassicalMechanics-2187 | Particle Dynamics | c | MECH-DYN-INCLINE-UP + MECH-DYN-INCLINE chained | slides up, stops, slides back; distance after a fixed time (two cards chained) | not run | - |
| ClassicalMechanics-2206 | Particle Dynamics | c | - | radius of curvature in polar coordinates (calculus) | not run | - |
| ClassicalMechanics-2213 | Vibrations and Waves | b (built) | SHM-Q-ENERGY-DECAY | {f, t_decay, energy_fraction} -> Q_factor | declined (no card) | 4641 vs 4.64e3: match |
| ClassicalMechanics-2221 | Vibrations and Waves | c | - | missing data: needs a wave speed from an earlier part not in this row | not run | - |
| ClassicalMechanics-2223 | Vibrations and Waves | b (built) | WAVE-STRING-TENSION | {L_string, n_harmonic=1, f, mu_linear, g} -> m_hang | declined (no card) | 15.31 kg vs 15.3: match |
| ClassicalMechanics-2239 | Vibrations and Waves | a | WAVE-DOPPLER | {f_source, v_sound, v_observer=0 (the building), v_source=-1 (receding)} -> f_observed | 997.0 Hz vs 997: match | unchanged |
| ClassicalMechanics-2255 | Vibrations and Waves | b (built) | WAVE-STRING-TENSION | {L_string, n_harmonic=3, f, mu_linear, g} -> m_hang | declined (no card) | 1.701 kg vs 1.7: match |
| ClassicalMechanics-2256 | Vibrations and Waves | c | - | missing data (as CM-2221) | not run | - |
| ClassicalMechanics-2272 | Particle Dynamics | c | - | projectile meeting; depends on another ball not described in this row | not run | - |
| ClassicalMechanics-2301 | Rigid-Body Dynamics | c | - | rigid body about a body diagonal | not run | - |
| ClassicalMechanics-2306 | Central Force Motion | c | - | orbit energy after a sudden change of central charge | not run | - |
| ClassicalMechanics-2330 | Vibrations and Waves | c | - | missing data from an earlier part + two simultaneous equations | not run | - |
| ClassicalMechanics-2364 | Vibrations and Waves | c | - | initial phase; convention-dependent (sin vs cos form) | not run | - |
| ClassicalMechanics-2589 | Rigid-Body Dynamics | c | - | mechanism geometry not given in this row | not run | - |
| ClassicalMechanics-2632 | Vibrations and Waves | c | - | as CM-2006 (lowest pitch) | not run | - |
| ClassicalMechanics-2666 | Rigid-Body Dynamics | c | - | two hinged rods, initial angular accelerations | not run | - |
| ClassicalMechanics-2705 | Rigid-Body Dynamics | c | - | flywheel sliding on release (several steps) | not run | - |
| ClassicalMechanics-2819 | Rigid-Body Dynamics | c | - | heat dissipated as the flywheel stops slipping (several steps) | not run | - |

## Caveats

- CM-1670 needs the parse to infer n = 2 from two consecutive resonances (880 and 1320 Hz are
  harmonics 2 and 3 of 440 Hz). A parser that emits the fundamental instead (n = 1, f = 440)
  gets the same tension; one that guesses n = 1 with f = 880 does not.
- CM-1684/2223/2255 depend on reading "two antinodes" as n = 2, and so on (the fork end is
  treated as a node, as the problems say).
- CE-109's per-metre values come through partial closure (no pulse data needed); verified.
- CM-1990 asks for a line-of-sight velocity component; the dataset reports its size
  (17.4), and the card's signed v_source is -17.37 (receding, in WAVE-DOPPLER's convention).
  The hand parse asks for v_source_abs.
- CE-87 states its own eps0 (8.9e-12); the hand parse uses it. The CODATA value the engine
  injects when none is stated gives 8.854e-5 J, still within 2%.
- CE-6 holds whether the iron path is 2 pi r - gap (the card) or 2 pi r (1.144 H).
- Pass 4 parses: CE-23 needs the two normal-to-field angles (either reading of the row's
  orientation wording works here); CE-519 needs the generator's internal resistance read as Z_term = 0 at the
  input end; CE-265 needs the open far end read as Y_term = 0; CE-30 needs the charge in
  the signed input q_near_plane, not the force card's q_abs (which declines).
- Hand parses were written by the same person who classified the problems, after reading
  the dataset answers. That is the opposite of blind, and is why this is labelled engine-side.
