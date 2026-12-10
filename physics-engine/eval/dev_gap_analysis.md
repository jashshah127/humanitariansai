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
| (b) new card, BUILT here | 11 |
| (b) coverable by a new card, not built | 16 |
| (c) out of reach for one card | 46 |
| total | 83 |

| Subject / topic (dataset labels) | (a) | (b) built | (b) not built | (c) | total |
|---|---|---|---|---|---|
| Classical Electromagnetism / Circuit Analysis | 1 | 3 | 2 | 6 | 12 |
| Classical Electromagnetism / Electrostatics | 2 | 0 | 3 | 2 | 7 |
| Classical Electromagnetism / Magstatics | 0 | 0 | 4 | 1 | 5 |
| Classical Mechanics / Central Force Motion | 0 | 0 | 0 | 2 | 2 |
| Classical Mechanics / Particle Dynamics | 2 | 0 | 1 | 13 | 16 |
| Classical Mechanics / Rigid-Body Dynamics | 0 | 0 | 0 | 7 | 7 |
| Classical Mechanics / Vibrations and Waves | 5 | 8 | 6 | 15 | 34 |

The 46 in (c), by our own reading: several chained steps, a derivation or a scaling
argument (22); vectors, rigid bodies or calculus (12); data missing from the row because it
continues an earlier part or needs a figure (8); conceptual or convention-only answers (4).

## Hand-parse check: before and after the new cards

| Set | DEV problems | BEFORE (40 cards) | AFTER (45 cards) |
|---|---|---|---|
| (a) existing cards | 10 | 9 match, 1 mismatch (CE-21, dataset slip), all verified | unchanged |
| (b) built here | 11 | 0 answered (all `no_deterministic_path`) | 11 match, all `verified` |
| **total answered and matching** | 83 | **9** | **20** |

Informational, not counted: CM-1573 (a rod clamped at its middle) gives the dataset's
5000 m/s through WAVE-STRING-FIXED, but that card's applicability is a string, so it is
listed under (b) as "widen the card", not as covered.

CE-21: the engine's 1.113e-10 C is right. The dataset's own solution writes Q = 4 pi eps0 r V
with r = 1 cm and V = 100 V, which is 1.11e-10 C, and then prints 1.11e-11. It stays a
mismatch here because that is what the dataset says.

## Cards built from (b)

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

External checks are hand computations from the same textbook formulas with different
numbers (stated in the test comments); no printed textbook value was verified without
network access, so none is claimed.

Not built, best next candidates: a pipe-length card (CM-1657, and CM-1545 chained), the
Doppler card solved for a speed (CM-1572, CM-1990), mutual inductance (CE-54) and the gapped
toroid (CE-6).

## Per-problem table

|---|---|---|---|---|---|---|
| ClassicalElectromagnetism-101 | Circuit Analysis | b (built) | EM-IND-SOLENOID | {mu_0, N_turns, l_coil, r_coil} -> L_self | declined (no card) | 1.974e-2 H vs 1.97e-2: match |
| ClassicalElectromagnetism-109 | Circuit Analysis | b (built) | EM-TLINE-LOSSLESS | {Z0, v_wave} -> C_per_m, L_per_m (partial closure: no pulse data needed) | declined (no card) | 40 pF/m, 4.0e-7 H/m vs 40, 4e-7: match |
| ClassicalElectromagnetism-11 | Electrostatics | a | EM-ELEC-IMAGE-PLANE | {k_e, q_abs, d_plane} -> F | 0.8988 N vs 0.9: match | unchanged |
| ClassicalElectromagnetism-165 | Circuit Analysis | b (built) | EM-TLINE-LOSSLESS | {Z0, v_wave, V_pulse, t_pulse} -> E_pulse | declined (no card) | 2.25e-8 J vs 2.25e-8: match |
| ClassicalElectromagnetism-17 | Circuit Analysis | c | - | scaling argument (C goes as linear size) | not run | - |
| ClassicalElectromagnetism-21 | Electrostatics | a | EM-ELEC-SPHERE-POTENTIAL | {k_e, R_sphere, V_surface} -> Q_sphere | 1.113e-10 C vs 1.11e-11: MISMATCH, dataset slip (its own formula 4 pi eps0 r V gives 1.11e-10) | unchanged |
| ClassicalElectromagnetism-23 | Magstatics | b | ballistic search-coil card (proposed) | B = q (R_coil + R_g) / (N A) | not run | - |
| ClassicalElectromagnetism-246 | Circuit Analysis | a | EM-CIRC-OHM-DC | {V, I} -> R_dc | 1000 ohm vs 1 kOhm: match | unchanged |
| ClassicalElectromagnetism-265 | Circuit Analysis | b | reflection-coefficient card (proposed) | open-end reflection coefficient (+1); needs a way to state an infinite load | not run | - |
| ClassicalElectromagnetism-30 | Electrostatics | b | extra output on EM-ELEC-IMAGE-PLANE (proposed) | total induced charge on the grounded plane = -q | not run | - |
| ClassicalElectromagnetism-304 | Circuit Analysis | c | - | missing data: refers to a solenoid from an earlier part | not run | - |
| ClassicalElectromagnetism-335 | Electrostatics | c | - | conceptual (field inside a conductor) | not run | - |
| ClassicalElectromagnetism-344 | Magstatics | c | - | conceptual (field outside an ideal core) | not run | - |
| ClassicalElectromagnetism-38 | Magstatics | b | electrostatic-pressure card (proposed) | force per area on a charged sphere, sigma^2 / (2 eps0) | not run | - |
| ClassicalElectromagnetism-395 | Circuit Analysis | c | - | missing data: the circuit is from an earlier part | not run | - |
| ClassicalElectromagnetism-405 | Circuit Analysis | c | - | missing data: circuit figure not in this row | not run | - |
| ClassicalElectromagnetism-482 | Circuit Analysis | c | - | relativistic deflection, several steps; field value not in this row | not run | - |
| ClassicalElectromagnetism-50 | Electrostatics | c | - | charge sharing between two spheres, energy change (several steps) | not run | - |
| ClassicalElectromagnetism-519 | Circuit Analysis | b | reflection-coefficient card (proposed) | input reflection coefficient at an ideal zero-impedance source (-1) | not run | - |
| ClassicalElectromagnetism-54 | Magstatics | b | coaxial mutual-inductance card (proposed) | M = mu0 N1 N2 pi r2^2 / l1; the outer coil's length equals its radius, so the long-solenoid formula the dataset uses is a poor approximation | not run | - |
| ClassicalElectromagnetism-58 | Electrostatics | b | RC = eps/sigma card (proposed) | capacitance from resistance in a conducting dielectric | not run | - |
| ClassicalElectromagnetism-6 | Magstatics | b | EM-IND-TOROID-GAP (proposed) | iron ring with an air gap: L = mu0 N^2 A / (l_iron/mu_r + gap) | not run | - |
| ClassicalElectromagnetism-62 | Circuit Analysis | c | - | scaling argument (L goes as linear size) | not run | - |
| ClassicalElectromagnetism-87 | Electrostatics | b | isolated-capacitor work card (proposed) | work to widen the gap at fixed charge = change in stored energy | not run | - |
| ClassicalMechanics-1533 | Particle Dynamics | c | - | position polynomial; distance over an interval where the velocity reverses (calculus) | not run | - |
| ClassicalMechanics-1536 | Particle Dynamics | a | MECH-CIRC-FRICTION | {mu, g, omega} -> r | 0.98 m vs 0.98: match | unchanged |
| ClassicalMechanics-1539 | Particle Dynamics | c | - | resistive force from a given v(t) law, then power (calculus) | not run | - |
| ClassicalMechanics-1544 | Vibrations and Waves | a | WAVE-FROM-EQUATION | {k_wave, omega} (SI) -> lambda_ | 4 cm vs 4: match | unchanged |
| ClassicalMechanics-1545 | Vibrations and Waves | c | (pipe-length card, proposed) | closed-pipe length from an open pipe's overtone: two steps, and no card solves for a pipe length | not run | - |
| ClassicalMechanics-1552 | Particle Dynamics | c | - | relative velocity + projectile, landing angle (vectors, two steps) | not run | - |
| ClassicalMechanics-1553 | Particle Dynamics | c | - | relative-velocity triangle (vectors) | not run | - |
| ClassicalMechanics-1561 | Vibrations and Waves | a | SHM-AMPLITUDE-COMBINE | {coef_sin, coef_cos} -> A_amp | 0.5 vs 0.5: match | unchanged |
| ClassicalMechanics-1565 | Particle Dynamics | c | - | two projectiles meeting at their apexes (multi-step) | not run | - |
| ClassicalMechanics-1566 | Particle Dynamics | a | MECH-GRAV-ESCAPE | {G, M, R} -> v_escape | 2375 m/s vs 2.37e3: match | unchanged |
| ClassicalMechanics-1572 | Vibrations and Waves | b | WAVE-DOPPLER-PASSBY (proposed) | source speed from approaching/receding pitches, v = c(f1-f2)/(f1+f2) | not run | - |
| ClassicalMechanics-1573 | Vibrations and Waves | b | widen WAVE-STRING-FIXED (proposed) | rod clamped at its middle, free ends: lambda_1 = 2L, same algebra as the string card but outside its stated applicability | informational run via WAVE-STRING-FIXED: 5000 m/s vs 5000 | unchanged |
| ClassicalMechanics-1578 | Particle Dynamics | c | - | energy bookkeeping with an answer in units of m*g | not run | - |
| ClassicalMechanics-1583 | Vibrations and Waves | a | WAVE-FROM-EQUATION | {k_wave, omega} (SI) -> v | 60 cm/s vs 60: match | unchanged |
| ClassicalMechanics-1591 | Vibrations and Waves | c | - | tension set by the string's own mass ratio; self-consistent solve for the length | not run | - |
| ClassicalMechanics-1592 | Vibrations and Waves | c | - | largest separation of one point's positions 45 deg apart in phase (one-off trig) | not run | - |
| ClassicalMechanics-1593 | Vibrations and Waves | b | WAVE-POINT-SOURCE (proposed) | distance from an isotropic source given power and average energy density (I = u v = P/4 pi r^2) | not run | - |
| ClassicalMechanics-1596 | Vibrations and Waves | c | - | amplitude read straight off the wave equation; no computation for a card to do | not run | - |
| ClassicalMechanics-1600 | Vibrations and Waves | b | (trivial, not worth a card) | beat frequency = beats counted / time | not run | - |
| ClassicalMechanics-1608 | Vibrations and Waves | b (built) | WAVE-TUBE-ENERGY | {I_wave, v_wave, f, d_tube} -> E_lambda | declined (no card) | 4.618e-7 J vs 4.62e-7: match |
| ClassicalMechanics-1624 | Vibrations and Waves | b (built) | WAVE-TUBE-ENERGY | {I_wave, v_wave, f, d_tube} -> u_avg, u_max | declined (no card) | 3.0e-5, 6.0e-5 J/m^3 vs 3.0e-5, 6.0e-5: match |
| ClassicalMechanics-1629 | Particle Dynamics | c | - | fall time then relative horizontal motion (two steps) | not run | - |
| ClassicalMechanics-1634 | Particle Dynamics | b | MECH-STOPPING-FORCE (proposed) | average stopping force after a fall, F = m g (1 + h/d) | not run | - |
| ClassicalMechanics-1638 | Vibrations and Waves | c | - | organ pipe in moving air (Doppler in a moving medium), period ratio | not run | - |
| ClassicalMechanics-1643 | Vibrations and Waves | a | WAVE-FROM-EQUATION | {k_wave, omega} -> f | 15 Hz vs 15: match | unchanged |
| ClassicalMechanics-1645 | Particle Dynamics | c | - | momentum flux with vector components | not run | - |
| ClassicalMechanics-1650 | Vibrations and Waves | b (built) | SHM-Q-ENERGY-DECAY | {f, t_decay, energy_fraction} -> Q_factor | declined (no card) | 2321 vs 2.32e3: match |
| ClassicalMechanics-1657 | Vibrations and Waves | b | pipe-length card (proposed) | open-pipe length from its fundamental (WAVE-PIPE-OPEN only solves for f) | not run | - |
| ClassicalMechanics-1662 | Rigid-Body Dynamics | c | - | inertia tensor, axis projection | not run | - |
| ClassicalMechanics-1670 | Vibrations and Waves | b (built) | WAVE-STRING-TENSION | {L_string, n_harmonic=2, f=880, mu_linear} -> T_string; the parse must infer that 880/1320 Hz are harmonics 2 and 3 | declined (no card) | 50.26 N vs 50.3: match |
| ClassicalMechanics-1684 | Vibrations and Waves | b (built) | WAVE-STRING-TENSION | {L_string, n_harmonic=2, f, mu_linear, g} -> m_hang | declined (no card) | 3.827 kg vs 3.8: match |
| ClassicalMechanics-1717 | Central Force Motion | c | - | Moon escape speed from Earth ratios (scaling, several steps) | not run | - |
| ClassicalMechanics-1747 | Vibrations and Waves | c | - | closed-tube resonances from a lowest one (list of odd multiples; two steps via a length) | not run | - |
| ClassicalMechanics-1990 | Vibrations and Waves | b | Doppler solved for v_source (proposed) | line-of-sight source speed from a heard pitch (WAVE-DOPPLER only solves for f_observed) | not run | - |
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
- Hand parses were written by the same person who classified the problems, after reading
  the dataset answers. That is the opposite of blind, and is why this is labelled engine-side.
