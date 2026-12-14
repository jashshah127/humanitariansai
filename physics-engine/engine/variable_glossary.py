"""
The shared vocabulary between the LLM parser (Phase 1) and the formula-card KB (Phase 0).

WHY THIS EXISTS -- the failure mode it prevents:
The cards expect exact variable names: `v0`, `theta_deg`, `k_e`, `range_`. An LLM reading
raw problem text will naturally emit `initial_velocity`, `angle`, `coulomb_constant`,
`horizontal_range`. Both are "correct"; they just don't match, and the closure check would
report a gap for a problem the KB actually covers. That is a silent capability loss --
exactly the class of failure this project exists to avoid -- so the vocabulary is made
explicit here rather than left to prompt luck.

Two jobs:
  1. GLOSSARY  -- canonical name -> (description, unit, aliases). Fed into the parse prompt
                  so the LLM is told the vocabulary instead of guessing it, and used to
                  normalize whatever it returns anyway.
  2. CONSTANTS -- physical constants a student never states but a card requires. "Launched
                  at 25 m/s at 40 degrees" never mentions g=9.8, but MECH-KIN-PROJ needs it.
                  Injected automatically rather than expecting the LLM to remember.
"""
import re
import sympy as sp
from scipy import constants as C

# ---------------------------------------------------------------------------
# Physical constants -- injected automatically, never parsed from problem text.
# Values come from scipy.constants (CODATA), not from memory.
# ---------------------------------------------------------------------------
CONSTANTS = {
    "g": 9.8,                                    # standard gravity, textbook convention
    "G": C.G,                                    # gravitational constant
    "k_e": float(1 / (4 * sp.pi * C.epsilon_0)), # Coulomb constant, derived not memorized
    "epsilon_0": C.epsilon_0,
    "mu_0": C.mu_0,
    "e_charge": C.elementary_charge,
    "m_proton": C.proton_mass,
    "m_electron": C.electron_mass,
}

# Constants that are so routinely implicit we inject them whenever a card wants them.
AUTO_INJECT = {"g", "G", "k_e", "epsilon_0", "mu_0"}


# ---------------------------------------------------------------------------
# Canonical variable glossary.
# entry: canonical -> dict(desc, unit, aliases)
# ---------------------------------------------------------------------------
GLOSSARY = {
    # --- kinematics
    "v0":       dict(desc="initial speed / velocity at t=0", unit="m/s",
                     aliases=["initial_velocity", "initial_speed", "u", "vi", "v_initial", "v_0"]),
    "v":        dict(desc="final or instantaneous speed", unit="m/s",
                     aliases=["final_velocity", "final_speed", "vf", "v_final", "speed"]),
    "a":        dict(desc="linear acceleration", unit="m/s^2",
                     aliases=["acceleration", "accel", "linear_acceleration"]),
    "t":        dict(desc="elapsed time", unit="s",
                     aliases=["time", "duration", "elapsed_time"]),
    "s":        dict(desc="distance travelled along the path", unit="m",
                     aliases=["distance", "displacement", "d_travelled", "x"]),
    "d":        dict(desc="distance slid or travelled (incline problems)", unit="m",
                     aliases=["slide_distance", "path_length"]),
    "theta_deg": dict(desc="angle in DEGREES (not radians)", unit="deg",
                     aliases=["angle", "theta", "angle_deg", "incline_angle", "launch_angle",
                              "angle_degrees", "elevation_angle"]),
    "t_flight": dict(desc="total projectile time of flight", unit="s",
                     aliases=["time_of_flight", "flight_time", "total_time"]),
    "h_max":    dict(desc="maximum height reached by a projectile", unit="m",
                     aliases=["max_height", "maximum_height", "peak_height", "apex"]),
    "range_":   dict(desc="horizontal range of a projectile", unit="m",
                     aliases=["range", "horizontal_range", "horizontal_distance", "R"]),

    # --- dynamics
    "m":        dict(desc="mass of the single object in the problem", unit="kg",
                     aliases=["mass", "M_object"]),
    "m1":       dict(desc="mass of the first / lighter object", unit="kg",
                     aliases=["mass1", "mass_1", "m_1", "first_mass"]),
    "m2":       dict(desc="mass of the second / heavier object", unit="kg",
                     aliases=["mass2", "mass_2", "m_2", "second_mass"]),
    "mu":       dict(desc="coefficient of kinetic friction", unit="dimensionless",
                     aliases=["friction", "mu_k", "coefficient_of_friction", "friction_coefficient"]),
    # Block moving UP an incline (MECH-DYN-INCLINE-UP). Own names, not `a`/`t`/`d`: those
    # are the sliding-DOWN card's quantities, and a = g(sin - mu cos) there vs
    # g(sin + mu cos) here is exactly the slip the separate names guard against.
    "a_up":     dict(desc="deceleration MAGNITUDE of a block sliding UP an incline with "
                          "friction, g(sin(theta) + mu cos(theta))", unit="m/s^2",
                     aliases=["deceleration_up_incline", "a_up_incline"]),
    "t_stop":   dict(desc="time for a block sliding UP an incline to stop, i.e. to reach its "
                          "highest point", unit="s",
                     aliases=["time_to_stop", "stopping_time", "time_to_highest_point",
                              "time_to_top"]),
    "d_up":     dict(desc="distance a block slides UP an incline before it stops",
                     unit="m",
                     aliases=["distance_up_incline", "distance_to_highest_point"]),
    # `T` is the worst collision in the KB: string tension (N, force) on the Atwood card,
    # orbital period and cyclotron period (s, time) on two others. Force vs time is a
    # DIMENSIONAL contradiction, not just a naming overlap -- units.audit_units() detects
    # it automatically and independently, which is what makes it the objective trigger for
    # namespacing rather than a matter of taste. It is survivable today only because all
    # three are outputs and the ambiguity route arbitrates between them; the moment two of
    # them can close on the same problem, that route is the only thing standing between a
    # student and a tension value labelled as a period.
    "T":        dict(desc="string TENSION (N) in pulley/rope problems, OR orbital / cyclotron "
                          "PERIOD (s) in orbit and magnetic-field problems -- read which from "
                          "the problem",
                     unit="N or s",
                     aliases=["tension", "string_tension", "period", "orbital_period",
                              "cyclotron_period", "time_period"]),
    "M":        dict(desc="mass of an extended body (disk, sphere, planet)", unit="kg",
                     aliases=["body_mass", "planet_mass", "central_mass"]),

    # --- energy / momentum
    "k":        dict(desc="spring constant", unit="N/m",
                     aliases=["spring_constant", "stiffness", "k_spring"]),
    "x":        dict(desc="spring compression or extension", unit="m",
                     aliases=["compression", "extension", "displacement_spring", "x_compression"]),
    "v1":       dict(desc="initial velocity of the first object (collisions)", unit="m/s",
                     aliases=["velocity1", "v_1", "u1"]),
    "vf":       dict(desc="final common velocity after an inelastic collision", unit="m/s",
                     aliases=["final_common_velocity", "v_combined", "v_f"]),
    "KEi":      dict(desc="initial kinetic energy", unit="J", aliases=["KE_initial", "ke_i"]),
    "KEf":      dict(desc="final kinetic energy", unit="J", aliases=["KE_final", "ke_f"]),
    "dKE":      dict(desc="kinetic energy lost", unit="J",
                     aliases=["energy_lost", "KE_lost", "delta_KE", "kinetic_energy_lost"]),

    # --- rotation
    # `R` carries two unrelated meanings across this card set: radius (rotation,
    # Gauss's law) and resistance (RC circuits). Both are inputs, so retrieval never has
    # to choose -- the solves_for filter separates them. But the glossary MUST state both,
    # or a parser told "R = radius" never emits R for a 2 kOhm resistor and the RC card is
    # unreachable for a problem the KB actually covers. See SYMBOL_COLLISIONS.
    "R":        dict(desc="radius of a disk/sphere/loop (m), OR resistance in an RC circuit (ohm) "
                          "-- read which from the problem",
                     unit="m or ohm",
                     aliases=["radius", "disk_radius", "sphere_radius", "resistance",
                              "resistor", "R_resistance", "series_resistance"]),
    "tau":      dict(desc="applied torque (N*m) when GIVEN; RC time constant (s) when ASKED FOR",
                     unit="N*m or s", aliases=["torque", "moment", "time_constant", "RC_constant"]),
    # `I` covers BOTH moment of inertia and wire current, because the cards do
    # (MECH-ROT-TORQUE solves for inertia; EM-MAG-FORCE-WIRE takes current as an input).
    # Safe for the same reason as `tau`: inertia is always an output, current always an input.
    "I":        dict(desc="current in a wire (A) when GIVEN; moment of inertia (kg*m^2) when ASKED FOR",
                     unit="A or kg*m^2",
                     aliases=["moment_of_inertia", "rotational_inertia", "current",
                              "wire_current", "I_wire"]),
    "alpha":    dict(desc="angular acceleration", unit="rad/s^2",
                     aliases=["angular_acceleration", "ang_accel"]),
    "omega":    dict(desc="angular speed", unit="rad/s",
                     aliases=["angular_velocity", "angular_speed", "w"]),

    # --- gravitation
    "h":        dict(desc="altitude ABOVE a surface (not orbital radius)", unit="m",
                     aliases=["altitude", "height_above_surface"]),
    "Re":       dict(desc="radius of the central body (e.g. Earth)", unit="m",
                     aliases=["R_earth", "earth_radius", "planet_radius", "R_planet"]),
    "r":        dict(desc="radial distance / separation / loop radius", unit="m",
                     aliases=["separation", "distance_between", "radial_distance", "loop_radius"]),
    # Stopping a fall (MECH-STOPPING-FORCE). Not `h` (altitude for orbits) or `d` (incline
    # slide distance): new names so neither card can close on the other's problem.
    "h_fall":   dict(desc="height a body DROPS from rest before it first touches the ground",
                     unit="m", aliases=["drop_height", "fall_height", "height_of_fall"]),
    "d_stop":   dict(desc="distance over which a falling body is brought to rest after contact "
                          "(knees bending, sand)", unit="m",
                     aliases=["stopping_distance", "deceleration_distance"]),
    "F_stop":   dict(desc="average force the ground exerts while stopping a falling body, "
                          "weight included (ASKED FOR)", unit="N",
                     aliases=["stopping_force", "average_stopping_force", "landing_force"]),

    # --- vibrations & waves
    # `k` is spring constant and `A` is loop area elsewhere in this KB, so wave number
    # and amplitude take distinct names rather than overloading them. The collision
    # audit is what makes that discipline checkable rather than a convention someone
    # remembers.
    "f":         dict(desc="frequency", unit="Hz",
                      aliases=["frequency", "freq", "nu"]),
    "lambda_":   dict(desc="wavelength", unit="m",
                      aliases=["wavelength", "lambda", "wave_length"]),
    "k_wave":    dict(desc="wave NUMBER, the coefficient of x in y=A sin(kx-wt). NOT the "
                           "spring constant", unit="1/m",
                      aliases=["wave_number", "wavenumber", "k_w", "angular_wavenumber"]),
    "T_period":  dict(desc="period of oscillation or of a wave", unit="s",
                      aliases=["period", "oscillation_period", "wave_period", "time_period"]),
    "A_amp":     dict(desc="amplitude of an oscillation or wave. NOT loop area", unit="m",
                      aliases=["amplitude", "peak_displacement", "A_amplitude"]),
    "coef_sin":  dict(desc="coefficient of the sine term in a*sin(wt)+b*cos(wt)", unit="m",
                      aliases=["sine_coefficient", "a_sin", "sin_coeff"]),
    "coef_cos":  dict(desc="coefficient of the cosine term in a*sin(wt)+b*cos(wt)", unit="m",
                      aliases=["cosine_coefficient", "b_cos", "cos_coeff"]),
    "c_damp":    dict(desc="damping coefficient", unit="kg/s",
                      aliases=["damping", "damping_coefficient", "damping_constant", "b_damp"]),
    "f_source":  dict(desc="frequency emitted by the source (Doppler)", unit="Hz",
                      aliases=["source_frequency", "emitted_frequency", "f_emitted"]),
    "f_observed": dict(desc="frequency heard by the observer (Doppler)", unit="Hz",
                       aliases=["observed_frequency", "heard_frequency", "apparent_frequency"]),
    "v_sound":   dict(desc="speed of sound in the medium", unit="m/s",
                      aliases=["sound_speed", "speed_of_sound", "c_sound"]),
    "v_observer": dict(desc="observer's speed, POSITIVE when moving toward the source",
                       unit="m/s", aliases=["observer_speed", "v_obs", "listener_speed"]),
    "v_source":  dict(desc="source's speed, POSITIVE when moving toward the observer",
                      unit="m/s", aliases=["source_speed", "v_src"]),
    # Echo beats (WAVE-ECHO-BEAT): one person carries the source and listens, moving
    # relative to a stationary wall. Separate names from the one-step Doppler outputs so a
    # plain Doppler problem (which asks f_observed) can never reach the two-step card.
    "v_away_wall": dict(desc="speed of the person who CARRIES the source and listens, moving "
                             "straight relative to a stationary wall: POSITIVE when moving "
                             "AWAY from the wall, NEGATIVE when moving toward it",
                        unit="m/s", aliases=["speed_away_from_wall", "v_from_wall"]),
    "f_wall":    dict(desc="frequency arriving at (and re-emitted by) the stationary wall",
                      unit="Hz", aliases=["frequency_at_wall", "wall_frequency"]),
    "f_echo":    dict(desc="frequency of the echo as heard by the moving person", unit="Hz",
                      aliases=["echo_frequency", "reflected_frequency"]),
    "f_beat":    dict(desc="beat frequency, the difference between two heard frequencies",
                      unit="Hz", aliases=["beat_frequency", "beats_per_second", "f_beats"]),
    # String fixed at both ends (WAVE-STRING-FIXED). Not `L`: that is the wire/pipe length
    # of other cards, and a closed pipe's L must never reach the string formula.
    "L_string":  dict(desc="length of a string FIXED AT BOTH ENDS (violin, guitar, piano "
                           "wire). Not a pipe length", unit="m",
                      aliases=["string_length", "length_of_string", "L_str"]),
    # String tension / hanging mass (WAVE-STRING-TENSION). Not `T` (tension OR period
    # elsewhere) and not `m` (the single object's mass): the hanging weight is a new name.
    "mu_linear": dict(desc="LINEAR mass density of a string, mass per unit length (kg/m; "
                           "convert g/cm and g/m)", unit="kg/m",
                      aliases=["linear_density", "linear_mass_density", "mass_per_length",
                               "eta_linear"]),
    "T_string":  dict(desc="TENSION in a vibrating string (ASKED FOR)", unit="N",
                      aliases=["tension_in_string", "string_tension_force"]),
    "m_hang":    dict(desc="mass of the weight hanging over a pulley that tensions a string "
                           "(ASKED FOR)", unit="kg",
                      aliases=["hanging_mass", "suspended_mass", "mass_of_weight"]),
    # Wave energy in a tube (WAVE-TUBE-ENERGY).
    "I_wave":    dict(desc="wave INTENSITY, average power per unit area (W/m^2 = J/(m^2 s)). "
                           "Not a current", unit="W/m^2",
                      aliases=["intensity", "wave_intensity", "sound_intensity"]),
    "v_wave":    dict(desc="propagation speed of a wave along a tube or a transmission line",
                      unit="m/s",
                      aliases=["wave_speed", "propagation_speed", "phase_velocity", "v_line"]),
    "d_tube":    dict(desc="DIAMETER of the tube a plane wave travels along", unit="m",
                      aliases=["tube_diameter", "pipe_diameter", "diameter_of_tube"]),
    "u_avg":     dict(desc="AVERAGE energy density of a wave", unit="J/m^3",
                      aliases=["average_energy_density", "mean_energy_density", "w_avg"]),
    "u_max":     dict(desc="MAXIMUM energy density of a sinusoidal wave (twice the average)",
                      unit="J/m^3",
                      aliases=["maximum_energy_density", "peak_energy_density", "w_max"]),
    "E_lambda":  dict(desc="wave energy contained in ONE WAVELENGTH of a tube (between two "
                           "neighbouring surfaces vibrating in phase)", unit="J",
                      aliases=["energy_per_wavelength", "energy_in_one_wavelength"]),
    # Quality factor (SHM-Q-ENERGY-DECAY). Not `Q` (heat / source charge elsewhere).
    "t_decay":   dict(desc="time over which an oscillator's stored energy falls to "
                           "energy_fraction of its start", unit="s",
                      aliases=["decay_time", "ring_down_time"]),
    "energy_fraction": dict(desc="stored energy remaining after t_decay as a FRACTION of the "
                                 "start, between 0 and 1 ('halves' = 0.5). An amplitude "
                                 "fraction must be squared first", unit="dimensionless",
                            aliases=["energy_ratio", "fraction_of_energy_remaining"]),
    "Q_factor":  dict(desc="quality factor Q of an oscillator (ASKED FOR). Not heat or charge",
                      unit="dimensionless",
                      aliases=["quality_factor", "Q_value", "q_factor"]),
    "n_harmonic": dict(desc="harmonic number. Open pipe: any integer. Closed pipe: ODD only",
                       unit="dimensionless",
                       aliases=["harmonic", "harmonic_number", "mode_number"]),
    # No bare "n" alias: in this KB "n" also means moles (PV = nRT), and in E&M
    # problems it means turns per metre. Mapping it to the harmonic number turned
    # solenoid problems into sound-pipe problems.
    # Pipe length (WAVE-PIPE-OPEN-LENGTH / WAVE-PIPE-CLOSED-LENGTH). Not `L`: that is the
    # INPUT of the existing pipe cards, and one name per pipe type keeps the two apart.
    "L_pipe_open":   dict(desc="length of a pipe OPEN AT BOTH ENDS (ASKED FOR)", unit="m",
                          aliases=["open_pipe_length", "length_of_open_pipe"]),
    "L_pipe_closed": dict(desc="length of a pipe CLOSED AT ONE END (ASKED FOR)", unit="m",
                          aliases=["closed_pipe_length", "length_of_closed_pipe"]),
    # Doppler pass-by and source speed (WAVE-DOPPLER-PASSBY / WAVE-DOPPLER-SOURCE-SPEED).
    "f_approach":  dict(desc="pitch heard while a moving source comes straight TOWARD a "
                             "stationary listener", unit="Hz",
                        aliases=["approaching_frequency", "frequency_approaching"]),
    "f_recede":    dict(desc="pitch heard while a moving source goes straight AWAY from a "
                             "stationary listener", unit="Hz",
                        aliases=["receding_frequency", "frequency_receding"]),
    "v_passby":    dict(desc="speed of a source passing a stationary listener, from the "
                             "approaching and receding pitches (ASKED FOR)", unit="m/s",
                        aliases=["passby_speed", "speed_of_passing_source"]),
    "v_source_abs": dict(desc="SIZE of a source's velocity along the line of sight, from a "
                              "heard pitch (ASKED FOR); v_source carries the sign", unit="m/s",
                         aliases=["source_speed_magnitude", "line_of_sight_speed"]),
    # Isotropic point source (WAVE-POINT-SOURCE-DISTANCE).
    "P_source":    dict(desc="average POWER radiated by a point source in all directions. "
                             "Not pressure", unit="W",
                        aliases=["source_power", "emitted_power", "radiated_power"]),
    "r_source":    dict(desc="distance from an isotropic point source (ASKED FOR)", unit="m",
                        aliases=["distance_from_source", "source_distance"]),
    # Rod clamped at its middle (WAVE-ROD-CLAMPED-MIDDLE). Not `L_string` or `L`: a rod's
    # free ends make it a different object, and its outputs are not the string's v, lambda_.
    "L_rod":       dict(desc="length of a ROD clamped at its MIDDLE with both ends free, "
                             "vibrating lengthwise", unit="m",
                        aliases=["rod_length", "length_of_rod"]),
    "v_rod":       dict(desc="speed of (longitudinal) sound IN a rod (ASKED FOR)", unit="m/s",
                        aliases=["speed_of_sound_in_rod", "sound_speed_in_rod", "rod_wave_speed"]),
    "lambda_rod":  dict(desc="wavelength of a rod's longitudinal standing wave (ASKED FOR)",
                        unit="m", aliases=["rod_wavelength", "wavelength_in_rod"]),
    # Beats counted over a time (WAVE-BEATS-COUNT). Not `f_beat`: that is the echo card's
    # output, and the two cards must never compete for one unknown.
    "N_beats":     dict(desc="NUMBER of beats (loud-soft cycles) counted", unit="dimensionless",
                        aliases=["number_of_beats", "beat_count", "beats_counted"]),
    "t_count":     dict(desc="time over which the beats were counted, in seconds",
                        unit="s", aliases=["counting_time", "time_counted", "beat_counting_time"]),
    "delta_f_beat": dict(desc="frequency DIFFERENCE |f1 - f2| of two tones, from beats counted "
                              "over a time (ASKED FOR)", unit="Hz",
                         aliases=["frequency_difference", "freq_difference"]),
    "v_escape":  dict(desc="escape velocity from a body's surface", unit="m/s",
                      aliases=["escape_velocity", "escape_speed", "v_esc"]),

    # --- thermodynamics
    # `T` already means tension and period in this KB, so temperature takes T_temp
    # rather than overloading a symbol that is already carrying two meanings.
    "T_temp":     dict(desc="absolute temperature in KELVIN, never Celsius", unit="K",
                       aliases=["temperature", "temp", "T_kelvin", "abs_temperature"]),
    "T_hot":      dict(desc="hot reservoir temperature in KELVIN", unit="K",
                       aliases=["hot_temperature", "T_h", "source_temperature"]),
    "T_cold":     dict(desc="cold reservoir temperature in KELVIN", unit="K",
                       aliases=["cold_temperature", "T_c", "sink_temperature"]),
    "delta_T":    dict(desc="temperature CHANGE (a difference, so Celsius and Kelvin "
                            "intervals are numerically equal here)", unit="K",
                       aliases=["temperature_change", "dT", "temp_change"]),
    "P":          dict(desc="pressure", unit="Pa",
                       aliases=["pressure", "p_pressure"]),
    "V":          dict(desc="volume (thermo). NOTE: V also means voltage in the circuit "
                            "cards -- read which from the problem", unit="m^3",
                       aliases=["volume", "vol"]),
    "n_moles":    dict(desc="amount of substance in moles", unit="dimensionless",
                       aliases=["moles", "n_mol", "amount", "num_moles"]),
    "R_gas":      dict(desc="universal gas constant, 8.314 J/(mol*K)", unit="J/K",
                       aliases=["gas_constant", "R_universal", "ideal_gas_constant"]),
    "Q_heat":     dict(desc="heat energy transferred", unit="J",
                       aliases=["heat", "Q", "thermal_energy", "heat_energy"]),
    "W_work":     dict(desc="work done BY the system (check the sign convention)", unit="J",
                       aliases=["work", "W", "work_done"]),
    "delta_U":    dict(desc="change in internal energy", unit="J",
                       aliases=["internal_energy_change", "dU", "delta_internal_energy"]),
    "delta_S":    dict(desc="change in entropy", unit="J/K",
                       aliases=["entropy_change", "dS"]),
    "c_specific": dict(desc="specific heat capacity", unit="J/K",
                       aliases=["specific_heat", "heat_capacity", "c_heat", "specific_heat_capacity"]),
    "L_latent":   dict(desc="latent heat (fusion for melting, vaporization for boiling)",
                       unit="J", aliases=["latent_heat", "L_fusion", "L_vaporization", "latent"]),
    "efficiency": dict(desc="thermal efficiency, between 0 and 1", unit="dimensionless",
                       aliases=["eff", "thermal_efficiency", "carnot_efficiency"]),

    # --- electrostatics
    "q1_abs":   dict(desc="MAGNITUDE of the first charge (always positive)", unit="C",
                     aliases=["q1", "charge1", "charge_1", "q_1"]),
    "q2_abs":   dict(desc="MAGNITUDE of the second charge (always positive)", unit="C",
                     aliases=["q2", "charge2", "charge_2", "q_2"]),
    # Image-charge problems get their own names on purpose. If they reused q1_abs and r,
    # an ordinary two-charge problem whose parse missed the second charge would close on
    # the image card and get a confident wrong answer.
    "q_abs":    dict(desc="MAGNITUDE of a single point charge near a grounded conducting "
                          "plane (image-charge problems only; for two separate charges use "
                          "q1_abs and q2_abs)", unit="C",
                     aliases=["q_point", "point_charge"]),
    "d_plane":  dict(desc="distance from a point charge to an infinite grounded conducting "
                          "plane (image-charge problems only)", unit="m",
                     aliases=["distance_to_plane", "d_plate", "plane_distance"]),
    "Q":        dict(desc="source charge creating a field", unit="C",
                     aliases=["source_charge", "total_charge", "charge"]),
    "F":        dict(desc="force magnitude", unit="N", aliases=["force"]),
    "E":        dict(desc="electric field magnitude", unit="N/C",
                     aliases=["electric_field", "field_strength", "E_field"]),
    "r_in":     dict(desc="radius INSIDE a charged sphere (r < R)", unit="m",
                     aliases=["r_inside", "radius_inside", "r_internal"]),
    "r_out":    dict(desc="radius OUTSIDE a charged sphere (r > R)", unit="m",
                     aliases=["r_outside", "radius_outside", "r_external"]),
    "E_in":     dict(desc="field magnitude inside the sphere", unit="N/C", aliases=["E_inside"]),
    "E_out":    dict(desc="field magnitude outside the sphere", unit="N/C", aliases=["E_outside"]),
    # Isolated charged sphere at a potential (battery P020). New names because R is
    # radius-or-resistance, V is source voltage and Q is an INPUT source charge elsewhere.
    "R_sphere": dict(desc="radius of an ISOLATED conducting sphere or bubble held at a "
                          "potential", unit="m",
                     aliases=["bubble_radius", "conductor_radius", "R_conductor"]),
    "V_surface": dict(desc="potential of an isolated conducting sphere relative to infinity",
                      unit="V",
                      aliases=["surface_potential", "sphere_potential", "V_sphere",
                               "potential_of_sphere"]),
    "Q_sphere": dict(desc="charge on an isolated conducting sphere (ASKED FOR)", unit="C",
                     aliases=["sphere_charge", "charge_on_sphere", "Q_conductor", "bubble_charge"]),
    # Charged shell pressure (EM-ELEC-SHELL-PRESSURE). Q_shell is GIVEN here, unlike
    # Q_sphere, which the sphere-potential card is asked for.
    "Q_shell":  dict(desc="charge spread uniformly over a thin spherical shell (GIVEN)", unit="C",
                     aliases=["shell_charge", "charge_on_shell"]),
    "R_shell":  dict(desc="radius of a uniformly charged thin spherical shell", unit="m",
                     aliases=["shell_radius", "radius_of_shell"]),
    "sigma_shell": dict(desc="surface charge density on a uniformly charged spherical shell",
                        unit="C/m^2", aliases=["shell_surface_charge_density"]),
    "p_shell":  dict(desc="outward electric force PER UNIT AREA on a charged spherical shell "
                          "(electrostatic pressure, ASKED FOR)", unit="Pa",
                     aliases=["electrostatic_pressure", "force_per_unit_area_on_shell"]),
    # Isolated capacitor, gap changed at fixed charge (EM-CAP-ISOLATED-GAP-WORK).
    "A_plate":  dict(desc="area of EACH plate of a parallel-plate capacitor", unit="m^2",
                     aliases=["plate_area", "area_of_plates"]),
    "d_gap_initial": dict(desc="plate separation BEFORE the gap is changed", unit="m",
                          aliases=["initial_gap", "initial_plate_separation"]),
    "d_gap_final":   dict(desc="plate separation AFTER the gap is changed", unit="m",
                          aliases=["final_gap", "final_plate_separation"]),
    "V_charged": dict(desc="voltage a capacitor was charged to BEFORE being disconnected from "
                           "the source", unit="V",
                      aliases=["charging_voltage", "V_before_disconnect"]),
    "W_gap":    dict(desc="work done by an external agent to change the plate gap of an "
                          "ISOLATED (disconnected) capacitor (ASKED FOR; negative if it shrinks)",
                     unit="J", aliases=["work_to_widen_gap", "work_to_separate_plates"]),

    # Leaky dielectric between two conductors (EM-CAP-LEAKY-MEDIUM). New names: C is the
    # RC card's capacitance INPUT, R is radius-or-resistance, sigma_shell is a charge density.
    "epsilon_r": dict(desc="dielectric constant (RELATIVE permittivity) of a medium; for "
                           "'epsilon = 80 epsilon_0' report 80", unit="dimensionless",
                      aliases=["dielectric_constant", "relative_permittivity"]),
    "sigma_cond": dict(desc="electrical CONDUCTIVITY of a medium (not resistivity, not a "
                            "charge density)", unit="1/(ohm*m)",
                       aliases=["conductivity", "electrical_conductivity"]),
    "R_leak":   dict(desc="resistance between two conductors THROUGH the medium they are "
                          "embedded in", unit="ohm",
                     aliases=["leakage_resistance", "resistance_between_conductors"]),
    "C_leak":   dict(desc="capacitance between two conductors embedded in a leaky (conducting) "
                          "dielectric (ASKED FOR)", unit="F",
                     aliases=["capacitance_between_conductors"]),
    # Charge induced on a grounded plane (EM-ELEC-IMAGE-PLANE-INDUCED). A SIGNED input,
    # not q_abs: the answer's sign is the whole point, and q_abs is the force card's input.
    "q_near_plane": dict(desc="SIGNED value (keep the sign) of a point charge near an infinite "
                              "grounded conducting plane, when the INDUCED charge is asked; "
                              "for the force on it use q_abs", unit="C",
                         aliases=["signed_point_charge", "charge_near_plane"]),
    "Q_induced_plane": dict(desc="TOTAL charge induced on an infinite grounded conducting plane "
                                 "by a point charge (ASKED FOR; opposite in sign)", unit="C",
                            aliases=["induced_charge", "total_induced_charge",
                                     "induced_charge_on_plane"]),
    "sigma_foot_plane": dict(desc="induced surface charge density on a grounded plane at the "
                                  "point nearest the charge (ASKED FOR)", unit="C/m^2",
                             aliases=["max_induced_charge_density",
                                      "induced_surface_charge_density"]),
    "tau_relax": dict(desc="charge-relaxation time eps/sigma of a conducting dielectric "
                           "(ASKED FOR)", unit="s",
                      aliases=["relaxation_time", "charge_relaxation_time"]),

    # --- circuits
    "R1":       dict(desc="first resistance", unit="ohm", aliases=["resistance1", "R_1"]),
    "R2":       dict(desc="second resistance", unit="ohm", aliases=["resistance2", "R_2"]),
    "R3":       dict(desc="third resistance", unit="ohm", aliases=["resistance3", "R_3"]),
    "V":        dict(desc="source voltage / EMF of the supply", unit="V",
                     aliases=["voltage", "emf_source", "V_source", "battery_voltage"]),
    "V0":       dict(desc="battery voltage in an RC circuit", unit="V",
                     aliases=["V_battery", "V_supply", "V_0"]),
    "C":        dict(desc="capacitance", unit="F", aliases=["capacitance", "cap"]),
    "R_series": dict(desc="equivalent resistance of the series pair", unit="ohm", aliases=[]),
    "R_eq":     dict(desc="total equivalent resistance", unit="ohm",
                     aliases=["equivalent_resistance", "R_total", "R_equivalent"]),
    "I_total":  dict(desc="total current from the source", unit="A",
                     aliases=["total_current", "I_source"]),
    "I_branch1": dict(desc="current through the series branch", unit="A", aliases=[]),
    "I_branch2": dict(desc="current through the third-resistor branch", unit="A", aliases=[]),
    # `tau` intentionally covers BOTH torque and the RC time constant, because the cards
    # do. It survives only because torque is always an input and the time constant is
    # always an output, so retrieval never has to choose between them. That is a property
    # of these 16 cards, not a guarantee -- see SYMBOL_COLLISIONS below.
    "Vc":       dict(desc="voltage across the capacitor", unit="V",
                     aliases=["V_capacitor", "V_C", "capacitor_voltage"]),
    # Parallel-capacitor and DC-resistance cards (battery P021, P023). Outputs take new
    # names rather than C / U / R: C is the RC card's capacitance INPUT and R already
    # carries radius AND resistance, so reusing them would let these cards claim problems
    # that belong to the RC and series-parallel cards. No bare "n" alias (see n_harmonic).
    "n_caps":   dict(desc="NUMBER of identical capacitors connected together", unit="dimensionless",
                     aliases=["number_of_capacitors", "num_capacitors", "n_capacitors"]),
    "C_each":   dict(desc="capacitance of EACH of several identical capacitors", unit="F",
                     aliases=["capacitance_each", "each_capacitance", "C_single", "C_individual"]),
    "C1":       dict(desc="first capacitance in a parallel network", unit="F",
                     aliases=["capacitance1", "C_1"]),
    "C2":       dict(desc="second capacitance in a parallel network", unit="F",
                     aliases=["capacitance2", "C_2"]),
    "C3":       dict(desc="third capacitance in a parallel network", unit="F",
                     aliases=["capacitance3", "C_3"]),
    "C_eq":     dict(desc="total / equivalent capacitance of a capacitor network (ASKED FOR)",
                     unit="F",
                     aliases=["equivalent_capacitance", "total_capacitance", "C_total",
                              "C_parallel", "C_p"]),
    "U_cap":    dict(desc="electric energy stored in the capacitor(s)", unit="J",
                     aliases=["stored_energy", "energy_stored", "capacitor_energy", "U_C",
                              "U_stored"]),
    "R_dc":     dict(desc="resistance found from a DC voltage and the steady current it drives "
                          "(R = V/I; inductors and capacitors drop out on steady DC)",
                     unit="ohm",
                     aliases=["dc_resistance", "R_ohm", "R_box", "resistance_from_V_and_I"]),

    # Lossless transmission line (EM-TLINE-LOSSLESS). Per-metre outputs take new names:
    # `C` is the RC card's capacitance INPUT and `L` a wire length.
    "Z0":       dict(desc="characteristic impedance of a transmission line", unit="ohm",
                     aliases=["characteristic_impedance", "Z_0", "line_impedance"]),
    "V_pulse":  dict(desc="voltage AMPLITUDE of a pulse travelling on a transmission line",
                     unit="V", aliases=["pulse_amplitude", "pulse_voltage"]),
    "t_pulse":  dict(desc="DURATION of a pulse travelling on a transmission line", unit="s",
                     aliases=["pulse_duration", "pulse_width", "pulse_length_time"]),
    "C_per_m":  dict(desc="capacitance PER METRE of a transmission line (ASKED FOR)", unit="F/m",
                     aliases=["capacitance_per_length", "capacitance_per_meter", "C_prime"]),
    "L_per_m":  dict(desc="inductance PER METRE of a transmission line (ASKED FOR)", unit="H/m",
                     aliases=["inductance_per_length", "inductance_per_meter", "L_prime"]),
    "E_pulse":  dict(desc="energy carried by a pulse on a transmission line (ASKED FOR)",
                     unit="J", aliases=["pulse_energy", "energy_of_pulse"]),
    # Reflection at a line's end (EM-TLINE-REFLECTION / -Y). Two input names, because an
    # open end has no finite impedance but has a conductance of 0.
    "Z_term":   dict(desc="RESISTANCE terminating a transmission line: the load at the far "
                          "end, or the generator's internal resistance at the input end "
                          "(short or ideal source = 0). An OPEN end: use Y_term = 0", unit="ohm",
                     aliases=["load_impedance", "Z_load", "termination_impedance", "Z_L"]),
    "Y_term":   dict(desc="CONDUCTANCE (1/R) terminating a transmission line; an OPEN end is "
                          "0", unit="1/ohm",
                     aliases=["load_admittance", "load_conductance", "Y_load", "Y_L"]),
    "Gamma_refl": dict(desc="VOLTAGE reflection coefficient at a line's termination, -1 to 1 "
                            "(ASKED FOR)", unit="dimensionless",
                       aliases=["reflection_coefficient", "voltage_reflection_coefficient",
                                "K_reflection"]),

    # --- magnetism / induction
    # Long solenoid (EM-IND-SOLENOID). Not `L` (wire length) or `R`/`r`; no bare "N" alias,
    # which reads as newtons or as a particle count.
    "N_turns":  dict(desc="NUMBER of turns of a coil", unit="dimensionless",
                     aliases=["number_of_turns", "turns", "num_turns", "N_coil"]),
    "l_coil":   dict(desc="LENGTH of a solenoid along its axis", unit="m",
                     aliases=["solenoid_length", "coil_length", "length_of_solenoid"]),
    "r_coil":   dict(desc="RADIUS of a solenoid's turns (half the diameter)", unit="m",
                     aliases=["solenoid_radius", "coil_radius", "radius_of_solenoid"]),
    "L_self":   dict(desc="SELF-inductance of a coil (ASKED FOR)", unit="H",
                     aliases=["self_inductance", "inductance", "L_inductance"]),
    # Ring core with an air gap (EM-IND-TOROID-GAP). Own output name, so the long-solenoid
    # card and this one never compete for one unknown.
    "A_core":   dict(desc="CROSS-SECTIONAL area of a ring (toroid) core", unit="m^2",
                     aliases=["core_area", "core_cross_section"]),
    "r_ring":   dict(desc="MEAN radius of a ring (toroid) core, centre of the ring to the "
                          "middle of the core", unit="m",
                     aliases=["ring_radius", "mean_radius", "toroid_radius"]),
    "gap_width": dict(desc="width of an air gap cut across a ring core (0 if none)", unit="m",
                      aliases=["air_gap", "gap_length"]),
    "mu_r":     dict(desc="RELATIVE permeability of a core material (1 for air)",
                     unit="dimensionless", aliases=["relative_permeability"]),
    "L_toroid": dict(desc="SELF-inductance of a coil wound on a ring (toroid) core, with or "
                          "without an air gap (ASKED FOR)", unit="H",
                     aliases=["toroid_inductance", "inductance_of_toroid"]),
    # Search coil + ballistic galvanometer (EM-IND-BALLISTIC-COIL). Not `B` or `A`: those
    # are other cards' input and output. Not R_coil (folds onto r_coil, a radius).
    "q_ballistic": dict(desc="charge read by a BALLISTIC galvanometer (total charge through "
                             "it)", unit="C",
                        aliases=["galvanometer_charge", "ballistic_charge", "charge_through_galvanometer"]),
    "A_coil":   dict(desc="cross-sectional AREA of each turn of a search (detection) coil",
                     unit="m^2", aliases=["search_coil_area", "coil_area"]),
    "R_winding": dict(desc="resistance of a search coil's own WINDING", unit="ohm",
                      aliases=["coil_resistance", "search_coil_resistance"]),
    "R_galv":   dict(desc="internal resistance of the galvanometer in the coil's circuit (0 if "
                          "only a total resistance is given and put into R_winding)", unit="ohm",
                     aliases=["galvanometer_resistance", "R_galvanometer"]),
    "theta_n_initial_deg": dict(desc="angle in DEGREES between a coil's NORMAL (axis) and the "
                                     "field BEFORE it is turned (normal along the field = 0)",
                                unit="deg", aliases=["initial_normal_angle"]),
    "theta_n_final_deg": dict(desc="angle in DEGREES between a coil's NORMAL (axis) and the "
                                   "field AFTER it is turned (coil plane along the field = 90, "
                                   "flipped = 180, removed from the field = 90)",
                              unit="deg", aliases=["final_normal_angle"]),
    "B_search": dict(desc="magnetic field magnitude measured with a search coil and a "
                          "ballistic galvanometer (ASKED FOR)", unit="T",
                     aliases=["measured_field", "field_from_search_coil"]),
    "dPsi_link": dict(desc="change of flux LINKAGE N dPhi through a search coil (ASKED FOR)",
                      unit="Wb", aliases=["flux_linkage_change", "change_in_flux_linkage"]),
    # Small coil at the centre of a solenoid (EM-IND-COAXIAL-MUTUAL). Outer/inner names, so
    # the self-inductance card's N_turns, l_coil, r_coil never reach it.
    "N_outer":  dict(desc="number of turns of the OUTER (larger) solenoid", unit="dimensionless",
                     aliases=["outer_turns", "turns_outer"]),
    "l_outer":  dict(desc="LENGTH of the OUTER solenoid along its axis", unit="m",
                     aliases=["outer_length", "outer_coil_length"]),
    "r_outer":  dict(desc="RADIUS of the OUTER solenoid", unit="m",
                     aliases=["outer_radius", "outer_coil_radius"]),
    "N_inner":  dict(desc="number of turns of the small INNER coil", unit="dimensionless",
                     aliases=["inner_turns", "turns_inner"]),
    "r_inner":  dict(desc="RADIUS of the small INNER coil", unit="m",
                     aliases=["inner_radius", "inner_coil_radius"]),
    "M_coax":   dict(desc="MUTUAL inductance of a small coil at the centre of a coaxial "
                          "solenoid (ASKED FOR)", unit="H",
                     aliases=["mutual_inductance", "M_mutual"]),
    "B":        dict(desc="magnetic field magnitude", unit="T",
                     aliases=["magnetic_field", "B_field", "flux_density"]),
    "q":        dict(desc="charge of the moving particle", unit="C",
                     aliases=["particle_charge", "charge_particle"]),
    "L":        dict(desc="length of a current-carrying wire", unit="m",
                     aliases=["wire_length", "length"]),
    "dBdt":     dict(desc="rate of change of magnetic field", unit="T/s",
                     aliases=["dB_dt", "rate_of_change_B", "B_rate", "dBydt"]),
    "A":        dict(desc="loop area", unit="m^2", aliases=["area", "loop_area"]),
    "EMF":      dict(desc="induced electromotive force", unit="V",
                     aliases=["emf", "induced_emf", "induced_voltage"]),

    # --- two-step chain cards (formula_kb.CHAIN_CARDS). New names, so no existing card
    # can close on them.
    "v_rim":      dict(desc="speed of a point turning on a circle of radius r at angular "
                             "speed omega, v = omega r", unit="m/s",
                        aliases=["rim_speed", "tangential_speed", "v_tangential"]),
    "f_fundamental": dict(desc="FUNDAMENTAL frequency (first harmonic) of a string or pipe",
                          unit="Hz", aliases=["fundamental_frequency", "f_fund"]),
    "n_harmonic_ref": dict(desc="harmonic number of the resonance whose frequency f_ref is "
                                "carried over to another string or pipe (open pipe's second "
                                "overtone = 3). Not that other system's n_harmonic",
                           unit="dimensionless", aliases=["reference_harmonic_number"]),
    "f_ref":      dict(desc="frequency of harmonic n_harmonic_ref of a string or pipe, "
                             "n_harmonic_ref x f_fundamental", unit="Hz",
                        aliases=["reference_harmonic_frequency"]),
    "f_res_next": dict(desc="the NEXT resonance frequency above f of the same string or pipe "
                             "(two neighbouring resonances)", unit="Hz",
                        aliases=["next_resonance", "next_resonant_frequency"]),
    "n_res":      dict(desc="harmonic number of the resonance f, from f and the next "
                             "resonance above it (ASKED FOR)", unit="dimensionless",
                        aliases=["resonance_harmonic_number"]),
    "x_incline":  dict(desc="position along an incline at time t, measured UP the slope from "
                             "where a block was launched up it, after it stopped and slid "
                             "back (ASKED FOR)", unit="m",
                        aliases=["position_on_incline", "x_along_incline"]),
    "I_flux":     dict(desc="power per unit area falling on a surface (W/m^2), e.g. sunlight's "
                             "solar constant", unit="W/m^2",
                        aliases=["solar_constant", "power_flux", "irradiance"]),
    "A_collect":  dict(desc="area that collects a power flux (a solar panel's area)",
                        unit="m^2", aliases=["collector_area", "panel_area", "A_panel"]),
    "eta_convert": dict(desc="fraction of collected energy that is kept or converted, "
                              "between 0 and 1 (1% = 0.01). Not a heat engine's efficiency",
                         unit="dimensionless",
                         aliases=["conversion_efficiency", "conversion_fraction"]),
    "E_collected": dict(desc="energy kept from a power flux over a time, "
                              "eta_convert x I_flux x A_collect x t", unit="J",
                         aliases=["energy_collected", "collected_energy"]),
    "KE_rot":     dict(desc="ROTATIONAL kinetic energy of a spinning body", unit="J",
                        aliases=["rotational_kinetic_energy", "KE_rotational", "rotational_KE"]),
}

# Constants are canonical names too. They are injected, never parsed, but a model
# that writes mu_0 or epsilon_0 itself should not see them reported as unrecognized.
CONSTANT_ALIASES = {
    "k_e": ["coulomb_constant", "ke"],
    "epsilon_0": ["epsilon0", "eps_0", "eps0", "permittivity_of_free_space",
                  "vacuum_permittivity"],
    "mu_0": ["mu0", "permeability_of_free_space", "vacuum_permeability"],
    "G": ["gravitational_constant"],
}

# Reverse lookups.
#
# CASE MATTERS in physics notation: b (a radius) is not B (a magnetic field), n (turns
# per metre) is not N, i is not I. The old lookup lowercased everything, so a
# radius b was silently renamed to the magnetic field B. That is worse than an
# unrecognized name: it can let a card close on the wrong physics and return a
# "verified" answer.
#
# So: short names (1-2 characters) only ever match with exact case. Case-insensitive
# matching is kept for longer, word-like aliases ("Magnetic_Field" -> B), where case
# carries no physical meaning.
_FOLD_MIN_LEN = 3
_ALIAS_EXACT = {}
_ALIAS_FOLDED = {}


def _register(alias, canonical):
    _ALIAS_EXACT.setdefault(alias, canonical)
    if len(alias) >= _FOLD_MIN_LEN:
        _ALIAS_FOLDED.setdefault(alias.lower(), canonical)


for _canonical, _meta in GLOSSARY.items():
    _register(_canonical, _canonical)
for _canonical in CONSTANTS:
    _register(_canonical, _canonical)
for _canonical, _meta in GLOSSARY.items():
    for _alias in _meta["aliases"]:
        _register(_alias, _canonical)
for _canonical, _aliases in CONSTANT_ALIASES.items():
    for _alias in _aliases:
        _register(_alias, _canonical)


def normalize_name(name):
    """Map whatever the LLM emitted onto a canonical card variable name.
    Returns (canonical_name, was_recognized)."""
    name = name.strip()
    if name in GLOSSARY or name in CONSTANTS:
        return name, True
    hit = _ALIAS_EXACT.get(name)
    if hit:
        return hit, True
    if len(name) >= _FOLD_MIN_LEN:
        hit = _ALIAS_FOLDED.get(name.lower())
        if hit:
            return hit, True
    return name, False


def normalize_parse(knowns, unknowns):
    """Normalize a raw LLM parse onto card vocabulary.

    Returns (knowns, unknowns, report) where report records every rename, every known
    dropped because it restates a card's assumption, and every name we could not
    place -- unrecognized names are NOT silently dropped, because a dropped known
    becomes a mysterious closure gap three stages later."""
    norm_knowns, norm_unknowns = {}, []
    renamed, unrecognized = {}, []

    for name, value in knowns.items():
        canonical, ok = normalize_name(name)
        if not ok:
            unrecognized.append(name)
        elif canonical != name:
            renamed[name] = canonical
        norm_knowns[canonical] = value

    for name in unknowns:
        canonical, ok = normalize_name(name)
        if not ok:
            unrecognized.append(name)
        elif canonical != name:
            renamed[name] = canonical
        norm_unknowns.append(canonical)

    # V0 is the RC card's battery voltage; V is a plain resistor circuit's. The model
    # reads "a 12 V source" as V0 even with no capacitor in the problem, and then the
    # series-parallel card (which needs V) never matches (battery P012, 2026-12-09).
    # With no capacitance given, V0 can only mean the source voltage.
    if "V0" in norm_knowns and "V" not in norm_knowns and "C" not in norm_knowns:
        norm_knowns["V"] = norm_knowns.pop("V0")
        renamed["V0"] = "V"

    # Context renames for reasonable parses that keep the problem's own letters (battery
    # alternatives, tests/battery/OFFLINE.md). Each one fires only on an unknown that no
    # card can produce under its old name, so no problem that routes today can route
    # differently. normalize_parse() never sees the problem text, so each condition is
    # on the parse alone and is kept as narrow as the card it leads to.
    given = set(norm_knowns) - set(CONSTANTS)
    dropped = {}  # name -> value, for knowns that restate a card's own assumption

    # P020: "radius R, potential V, find the charge Q". No card outputs Q (it is an INPUT
    # of the point-field and Gauss cards), so an asked Q is a dead end today. Fires only
    # when R and V are the ONLY given quantities: the Gauss card's problems give Q, r_in
    # and r_out; a capacitor's charge needs C; a thermo problem with volume V has P, n,
    # T... V must be the parse's own letter V: one reached from V0, "voltage" or
    # "battery_voltage" is a circuit's source, and R from "resistance" is a resistor.
    # And never when R is the gas constant 8.314 (a thermo parse writing R itself).
    raw_given = {n.strip() for n in knowns if normalize_name(n)[0] not in CONSTANTS}
    if ("Q" in norm_unknowns and given == {"R", "V"}
            and raw_given <= {"R", "radius", "sphere_radius", "V"}
            and not _near(norm_knowns["R"], CONSTANTS_GAS_R)):
        for old, new in (("R", "R_sphere"), ("V", "V_surface")):
            norm_knowns[new] = norm_knowns.pop(old)
            renamed[old] = new
        norm_unknowns = ["Q_sphere" if u == "Q" else u for u in norm_unknowns]
        renamed["Q"] = "Q_sphere"

    # P023: "connected to a battery V, current I, find the resistor R". No card outputs R
    # (it is the radius or resistance INPUT of the torque, Gauss, RC and escape cards).
    # Fires only when V and I are the ONLY given quantities: no capacitance (RC card), no
    # R1..R3 (series-parallel card), no inductance or frequency (an AC impedance is not
    # V/I of a resistor), and R itself not given. Not when the asked name was "radius".
    asked_r = {u.strip() for u in unknowns if normalize_name(u)[0] == "R"}
    if ("R" in norm_unknowns and given == {"V", "I"}
            and not asked_r & {"radius", "disk_radius", "sphere_radius"}):
        norm_unknowns = ["R_dc" if u == "R" else u for u in norm_unknowns]
        renamed["R"] = "R_dc"

    # P018: wave speed on a string asked as v_wave. v_wave is only ever an INPUT (tube,
    # transmission line, point source); the string card answers v. L_string appears on
    # string cards only, so it pins the problem to a string fixed at both ends.
    if "v_wave" in norm_unknowns and "L_string" in given and "v" not in norm_unknowns:
        norm_unknowns = ["v" if u == "v_wave" else u for u in norm_unknowns]
        renamed["v_wave"] = "v"

    # DEV parse names (eval/dev_gap_analysis.md, saved model replies replayed offline).
    # Each fires only on an asked name that one card alone produces, with a given set
    # that no card closes on today, so it can turn a decline into an answer but cannot
    # move a problem that routes now.
    #
    # Escape speed with the body's radius written as Re (the glossary's own central-body
    # radius; the orbit card's input). The escape card takes R. Only when M and Re are the
    # ONLY given quantities: an altitude h means escape from above the surface (R + h,
    # not R), and a given R is already the radius.
    if ("v_escape" in norm_unknowns and given == {"M", "Re"}
            and "R" not in norm_unknowns):
        norm_knowns["R"] = norm_knowns.pop("Re")
        renamed["Re"] = "R"
        given = set(norm_knowns) - set(CONSTANTS)

    # Charged-shell pressure with the problem's own letters: charge Q (and radius R) for
    # Q_shell and R_shell. p_shell and sigma_shell belong to the shell card only. Fires
    # only when one charge and one radius are the ONLY given quantities, and R is never a
    # resistance by its raw name.
    raw_by_canonical = {normalize_name(n)[0]: n.strip() for n in knowns}
    if ({"p_shell", "sigma_shell"} & set(norm_unknowns)
            and len(given) == 2 and given & {"Q", "Q_shell"} and given & {"R", "R_shell"}
            and given != {"Q_shell", "R_shell"}
            and raw_by_canonical.get("R", "R") in {"R", "radius", "sphere_radius"}):
        for old, new in (("Q", "Q_shell"), ("R", "R_shell")):
            if old in norm_knowns:
                norm_knowns[new] = norm_knowns.pop(old)
                renamed[old] = new
        given = set(norm_knowns) - set(CONSTANTS)

    # DC resistance from a voltage and the "total current" (I_total, the series-parallel
    # card's OUTPUT, never an input). The Ohm card takes I. Only when R_dc is asked and V
    # and I_total are the ONLY given quantities: resistors R1..R3, a capacitance or an
    # inductance keep it out.
    if "R_dc" in norm_unknowns and given == {"V", "I_total"}:
        norm_knowns["I"] = norm_knowns.pop("I_total")
        renamed["I_total"] = "I"
        given = set(norm_knowns) - set(CONSTANTS)

    # P006: "collides with a stationary cart" parsed as v2 = 0. The inelastic card already
    # assumes the second object starts at rest, so v2 = 0 says nothing new and is dropped.
    # Any other v2 stays unrecognized: the card would ignore a moving second cart, so that
    # answer must keep its Needs review badge.
    v2 = norm_knowns.get("v2")
    if ("v2" in unrecognized and {"m1", "m2", "v1"} <= given
            and isinstance(v2, (int, float)) and not isinstance(v2, bool) and v2 == 0):
        del norm_knowns["v2"]
        unrecognized.remove("v2")
        dropped["v2"] = 0

    return norm_knowns, norm_unknowns, {"renamed": renamed, "unrecognized": unrecognized,
                                        "dropped": dropped}


CONSTANTS_GAS_R = 8.314462618  # J/(mol K); only used to refuse R = gas constant above


def _near(value, target, rel=1e-3):
    """True when value is a number within rel of target (symbols and text never are)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return abs(value - target) <= rel * abs(target)


def inject_constants(knowns, unknowns=None, cards=None):
    """Add physical constants the student never states but a card needs.

    SCOPED, not blanket. Injecting every constant into every problem is tempting and
    wrong: it puts k_e into a pure-mechanics parse, which makes E&M cards look
    satisfiable to retrieval's ranking and can manufacture ambiguity that the physics
    does not actually contain. So only constants required by a card that can solve for
    something actually being asked get injected.

    Falls back to the blanket AUTO_INJECT set when no card list is supplied, so calling
    this without the KB still works -- just less precisely.

    Never overwrites a value already present: a problem stating 'on the Moon, g = 1.62'
    must beat the default."""
    injected = {}
    if cards is not None:
        # Scoped. With no unknowns, no card is asked for anything, so nothing is
        # needed. (This used to fall through to the blanket set and inject all five
        # constants into a problem that asked for nothing.)
        wanted_unknowns = set(unknowns or [])
        needed = set()
        for card in cards:
            if set(card.solves_for) & wanted_unknowns:
                needed |= set(card.required_knowns) & set(CONSTANTS)
    else:
        needed = set(AUTO_INJECT)

    for const in needed:
        if const in CONSTANTS and const not in knowns:
            knowns[const] = CONSTANTS[const]
            injected[const] = CONSTANTS[const]
    return knowns, injected

# ---------------------------------------------------------------------------
# Named objects and phrases -- values hidden inside words in the problem ("A proton at...",
# "perpendicular to the field", "starts from rest",
# "Using Earth's mass and radius"). The parser is told not to supply these, and
# inject_constants() can't, because the card asks for q/m/M/Re, not e_charge/m_proton.
#
# Fill every value from a cited source and record it in "source". A value of None
# means "not filled in yet": it is skipped, so the problem stays a gap instead of
# getting a guessed number.
# Contradicting phrases for the word fills below.
_SOUNDER = r"(?:sources?|whistles?|sirens?|horns?|(?:loud)?speakers?|forks?|emitters?|trains?)"
_SOUND_SOURCE_AT_REST = (
    r"\b(?:stationary|resting|motionless)\s{1,3}" + _SOUNDER + r"\b"
    r"|\b" + _SOUNDER + r"\s{1,3}(?:(?:is|are|remains?|stays?)\s{1,3})?"
    r"(?:stationary|at\s{1,3}rest|standing\s{1,3}still|motionless)\b")
_LISTENER_MOVING = (
    r"\bmoving\s{1,3}(?:observers?|listeners?)\b"
    r"|\b(?:observers?|listeners?)\s{1,3}(?:(?:is|are)\s{1,3})?(?:moving|moves?|runs?"
    r"|running|walks?|walking|drives?|driving|rides?|riding|approach\w{0,3}|reced\w{0,3}"
    r"|travel\w{0,4})\b"
    r"|\b(?:at\s{1,3}rest|stationary|standing\s{1,3}still)\s{1,3}(?:relative|with\s{1,3}"
    r"respect)\s{1,3}to\b|\baboard\b|\bon\s{1,3}board\b")
_OPEN_PIPE = (r"\bopen\s{1,3}(?:at\s{1,3})?both\s{1,3}ends\b|\bboth\s{1,3}ends\s{1,3}"
              r"(?:are\s{1,3})?open\b|\bopen[\s-]{1,3}open\b"
              r"|\bopen\s{1,3}(?:organ\s{1,3})?pipes?\b")

NAMED_OBJECTS = {
    "proton": {
        "words": ["proton"],
        "values": {"q": C.elementary_charge, "m": C.proton_mass},
        "source": "scipy.constants (CODATA)",
    },
    "electron": {
        # Charge as a magnitude, same rule as the parser: sign sets direction only.
        "words": ["electron"],
        "values": {"q": C.elementary_charge, "m": C.electron_mass},
        "source": "scipy.constants (CODATA)",
    },
    "earth": {
        "words": ["earth"],
        "values": {"M": 5.97219e24, "Re": 6.378e6},  # kg, m -- fill from the book
        "source": "TODO: book title, edition, page",
    },
    "perpendicular": {
        # Angle between the wire and the field (EM-007). Only used by cards that need theta_deg.
        "words": ["perpendicular", "at right angles"],
        "values": {"theta_deg": 90},  # fill from the book: 90
        "source": "TODO: book title, edition, page",
    },
    "from_rest": {
        # Starting speed (MECH-001). Exact phrases only -- NOT "comes to rest",
        # which means the FINAL speed is zero, the opposite case. Also left out on
        # purpose, because they don't always mean v0 = 0: bare "released" ("released at
        # 5 m/s"), "stationary" (often the OTHER cart in a collision) and bare "at rest"
        # ("ends at rest"). Those get Needs review from the grounding check instead.
        "words": ["from rest", "initially at rest", "dropped", "starts at rest",
                  "begins at rest", "initially stationary", "from a standstill"],
        "values": {"v0": 0},  # fill from the book: 0
        "source": "TODO: book title, edition, page",
    },
    "fundamental": {
        # Harmonic number of a string or pipe (battery P018): the fundamental is n = 1.
        # Fills ONLY a missing n_harmonic, never replaces one the parse gave
        # ("only_if_missing"), and is not found at all when the text names any other
        # harmonic, an overtone or a mode ("unless"): "third harmonic" or "first
        # overtone" must never become 1. Nor "fundamental charge/constant/...", which
        # is not about a harmonic (same exclusions as grounding's harmonic words).
        "words": ["fundamental"],
        "unless": r"\b(?:harmonics?|overtones?|modes?|fundamentals)\b"
                  r"|\bfundamental\s{1,3}(?:charge|constant|unit|force|law|theorem|particle)",
        "only_if_missing": True,
        "values": {"n_harmonic": 1},
        "source": "definition: the fundamental is the first harmonic, n = 1",
    },
    "stationary_listener": {
        # A listener at rest (DEV CM-1990, CM-2632: "the observer is stationary" was in
        # the model's notes, with no number to quote). Fills ONLY a missing v_observer,
        # and only for a Doppler card ("cards"). Phrases say it of the LISTENER; not found
        # at all when the text makes the SOURCE the stationary one, the listener moving,
        # or the rest relative to something that may move ("at rest relative to the
        # train").
        "words": ["stationary listener", "stationary observer",
                  "listener at rest", "observer at rest",
                  "listener is at rest", "observer is at rest",
                  "listener is stationary", "observer is stationary",
                  "listener standing still", "observer standing still",
                  "listener stands still", "observer stands still",
                  "listener is standing still", "observer is standing still"],
        "unless": _SOUND_SOURCE_AT_REST + r"|" + _LISTENER_MOVING,
        "cards": ("WAVE-DOPPLER", "WAVE-DOPPLER-SOURCE-SPEED"),
        "only_if_missing": True,
        "values": {"v_observer": 0},
        "source": "definition: a listener at rest has v_observer = 0",
    },
    "single_loop": {
        # One loop (one antinode) on a string or in a pipe is the first harmonic (DEV
        # CM-2223 shape). Fills ONLY a missing n_harmonic, for a string or pipe card, and
        # only when the text names a string or pipe ("requires"). Not found when the text
        # names any harmonic, overtone, mode or the fundamental (that object fills it),
        # more than one loop or antinode, a wire loop or circuit, or an OPEN pipe, whose
        # first harmonic has two antinodes. Bare "an antinode" is not read: "an antinode
        # at the free end" says nothing about n.
        "words": ["single loop", "one loop", "single antinode"],
        "requires": r"\b(?:strings?|pipes?|tubes?|air\s{1,3}columns?|cords?|ropes?)\b",
        "unless": r"\b(?:harmonics?|overtones?|modes?|fundamentals?|loops|antinodes)\b"
                  r"|\b(?:wires?|coils?|circuits?|currents?)\b" + r"|" + _OPEN_PIPE,
        "cards": ("WAVE-PIPE-OPEN", "WAVE-PIPE-CLOSED", "WAVE-STRING-FIXED",
                  "WAVE-STRING-TENSION", "WAVE-PIPE-OPEN-LENGTH", "WAVE-PIPE-CLOSED-LENGTH"),
        "only_if_missing": True,
        "values": {"n_harmonic": 1},
        "source": "definition: one loop of a standing wave is the first harmonic, n = 1",
    },
}


def _found_objects(problem_text):
    """Named objects mentioned in the text, as {key: matched text}. Whole words only,
    plural allowed, so 'electronic' does not match 'electron'."""
    found = {}
    for key, obj in NAMED_OBJECTS.items():
        if obj.get("unless") and re.search(obj["unless"], problem_text, re.IGNORECASE):
            continue
        if obj.get("requires") and not re.search(obj["requires"], problem_text,
                                                  re.IGNORECASE):
            continue
        for word in obj["words"]:
            m = re.search(rf"\b{re.escape(word)}s?\b", problem_text, re.IGNORECASE)
            if m:
                found[key] = m.group(0)
                break
    return found


def inject_named_objects(problem_text, knowns, unknowns, cards, sources=None):
    """Fill in values that come from a named object in the problem text.

    Same scoping as inject_constants(): only names required by a card that solves for
    something actually asked (and, for an object with "cards", by one of those). Rules:
      * A number the problem states always wins. A known whose source phrase has a
        digit in it was read from the text and is kept.
      * A known with no number in its source was supplied by the model, which the
        prompt forbids. It is replaced by the table value, so no number comes from AI.
      * If two objects both offer the same name (a proton AND an electron), nothing is
        filled for it. Guessing which one is meant would be a wrong answer.

    Returns (knowns, injected, new_sources, report)."""
    sources = sources or {}
    wanted = set(unknowns or [])
    needed, needed_by = set(), {}
    for card in cards:
        if set(card.solves_for) & wanted:
            needed |= set(card.required_knowns)
            for name in card.required_knowns:
                needed_by.setdefault(name, set()).add(card.id)

    found = _found_objects(problem_text)
    injected, new_sources = {}, {}
    report = {"found": found, "replaced_model_value": {}, "conflict": {}, "not_filled_in": {}}

    for name in sorted(needed):
        # An object with "cards" fills only for one of those cards (v_observer = 0 for a
        # Doppler card), even if another card in play reads the same name.
        offers = [k for k in found if name in NAMED_OBJECTS[k]["values"]
                  and (not NAMED_OBJECTS[k].get("cards")
                       or needed_by[name] & set(NAMED_OBJECTS[k]["cards"]))]
        if not offers:
            continue
        if name in knowns and any(NAMED_OBJECTS[k].get("only_if_missing") for k in offers):
            continue  # this object only fills a gap; a parsed value always stays
        if name in knowns and re.search(r"\d", sources.get(name) or ""):
            continue  # stated in the problem; keep it
        if len(offers) > 1:
            report["conflict"][name] = offers
            continue
        key = offers[0]
        value = NAMED_OBJECTS[key]["values"][name]
        if value is None:
            report["not_filled_in"][name] = key
            continue
        if name in knowns:
            report["replaced_model_value"][name] = knowns[name]
        knowns[name] = value
        injected[name] = value
        new_sources[name] = found[key]
    return knowns, injected, new_sources, report

def audit_symbol_collisions(cards):
    """Derive the live symbol collisions FROM the cards, rather than maintaining a list
    by hand that drifts the moment someone adds a card.

    Returns dict with:
      output_collisions -- one symbol, several cards claiming to solve for it. These are
                           the dangerous ones: retrieval must choose, and choosing wrong
                           is a wrong answer. The V2 ambiguity route is the safety net.
      input_collisions  -- one symbol meaning different things as an input. Safe today
                           only because the solves_for filter separates them.
      undocumented      -- card variables missing from the GLOSSARY entirely, which the
                           parser therefore cannot be told to produce.

    Run this in CI. When output_collisions grows past what the ambiguity route can
    arbitrate, that is the signal to namespace symbols per physical quantity.
    """
    from collections import defaultdict
    as_input, as_output = defaultdict(list), defaultdict(list)
    for c in cards:
        for k in c.required_knowns:
            as_input[k].append(c.id)
        for u in c.solves_for:
            as_output[u].append(c.id)

    documented = set(GLOSSARY) | set(CONSTANTS)
    used = set(as_input) | set(as_output)
    return {
        "output_collisions": {s: ids for s, ids in as_output.items() if len(ids) > 1},
        "input_collisions": {s: ids for s, ids in as_input.items()
                             if len(ids) > 1 and s not in CONSTANTS},
        "undocumented": sorted(used - documented),
    }


def glossary_for_prompt(topic=None):
    """Render the glossary as prompt text so the parser is TOLD the vocabulary
    rather than left to invent it. Formula-card constants are excluded -- the LLM
    should not be asked to recall g or k_e; those get injected from scipy."""
    lines = []
    for canonical, meta in GLOSSARY.items():
        if canonical in CONSTANTS:
            continue
        lines.append(f"  {canonical} ({meta['unit']}) - {meta['desc']}")
    return "\n".join(lines)