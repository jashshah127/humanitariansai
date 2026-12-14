"""
Starter formula-card knowledge base (Retrieve stage's data source).

Each card owns: which knowns it needs, which unknowns it can produce, the underlying
equations (built fresh per call so sympy symbols never leak state between problems),
expected output units, common pitfalls, and — where a genuinely independent check
exists — a verify_fn implementing the brief's "independent solution path" check.

Scope matches the locked Topic Scope sheet: Mechanics + E&M, calc-based, text-format only.
"""
import math

import sympy as sp
from models import FormulaCard

S = sp.Symbol  # shorthand


def _sin_cos_deg(theta_deg):
    """sin and cos of an angle in degrees, safe for the solver.

    A numeric angle gets float sin/cos. Exact values like sin(37*pi/180) send sympy's solver
    into algebraic-number factoring that does not finish (measured: MECH-KIN-PROJ and
    MECH-DYN-INCLINE returned no answer at 13 and 37 degrees, while 30 and 45 worked).
    A symbolic angle stays exact, so the general formula is unchanged."""
    th = theta_deg
    if isinstance(th, (int, float)) or (isinstance(th, sp.Basic) and th.is_number):
        rad = math.radians(float(th))
        return sp.Float(math.sin(rad)), sp.Float(math.cos(rad))
    return sp.sin(sp.rad(th)), sp.cos(sp.rad(th))


def _subs_inputs(k, names, build):
    """Build equations in symbols, then substitute the inputs (numbers, or symbols when the
    pipeline asks for the general form). Keeps the numeric equation's expression tree equal
    to the cached symbolic solution's, so residuals are exact zeros, not rounding noise."""
    sy = {n: S(n) for n in names}
    eqs = build(*(sy[n] for n in names))
    subs = {sy[n]: k[n] for n in names}
    return [e.subs(subs) for e in eqs]


def _residual_ok(eqs, subs, rtol=1e-9):
    # Relative to the sides' size, like pipeline.verify(): an absolute tolerance flags
    # correct answers near 1e16 and passes wrong ones below the tolerance.
    for eq in eqs:
        val = complex((eq.lhs - eq.rhs).subs(subs).evalf())
        scale = max(abs(complex(eq.lhs.subs(subs).evalf())),
                    abs(complex(eq.rhs.subs(subs).evalf())))
        if not abs(val) <= rtol * scale:
            return False
    return True


# ---------------------------------------------------------------- Mechanics

def _mech001_eqs(k):
    v0, a, t = k['v0'], k['a'], k['t']
    v, s = S('v'), S('s')
    return [sp.Eq(v, v0 + a * t), sp.Eq(s, v0 * t + a * t**2 / 2)]


def _mech001_verify(knowns, solved):
    v0, a, t = knowns['v0'], knowns['a'], knowns['t']
    v, s = solved['v'], solved['s']
    s_check = (v**2 - v0**2) / (2 * a) if a != 0 else None
    ok = s_check is not None and abs(s_check - s) < 1e-6
    return ok, f"s re-derived via v^2=v0^2+2as gives {s_check:.4f} m vs solved {s:.4f} m"


MECH001 = FormulaCard(
    id="MECH-KIN-1D", name="Constant-acceleration kinematics (1D)",
    topic="Mechanics", subtopic="Kinematics",
    applicability="Motion in a straight line with constant acceleration; starts at t=0.",
    required_knowns=['v0', 'a', 't'], solves_for=['v', 's'],
    build_equations=_mech001_eqs,
    output_units={'v': 'm/s', 's': 'm'},
    pitfalls="Forgetting v0=0 when 'starts from rest'; mismatching which kinematic equation pairs with which unknown.",
    verify_fn=_mech001_verify,
)


def _mech002_eqs(k):
    v0, g = k['v0'], k['g']
    sin_t, cos_t = _sin_cos_deg(k['theta_deg'])
    vx0, vy0 = v0 * cos_t, v0 * sin_t
    t_flight, h_max, rng = S('t_flight'), S('h_max'), S('range_')
    return [sp.Eq(t_flight, 2 * vy0 / g), sp.Eq(h_max, vy0**2 / (2 * g)), sp.Eq(rng, vx0 * t_flight)]


def _mech002_verify(knowns, solved):
    v0, g, theta_deg = knowns['v0'], knowns['g'], knowns['theta_deg']
    theta = sp.rad(theta_deg)
    rng_check = float(v0**2 * sp.sin(2 * theta) / g)
    ok = abs(rng_check - solved['range_']) < 1e-6
    return ok, f"range re-derived via closed form v0^2*sin(2theta)/g gives {rng_check:.4f} m vs solved {solved['range_']:.4f} m"


MECH002 = FormulaCard(
    id="MECH-KIN-PROJ", name="Projectile motion (equal launch/landing height)",
    topic="Mechanics", subtopic="Kinematics",
    applicability="Launched and landing at the same height; no air resistance.",
    required_knowns=['v0', 'theta_deg', 'g'], solves_for=['t_flight', 'h_max', 'range_'],
    build_equations=_mech002_eqs,
    output_units={'t_flight': 's', 'h_max': 'm', 'range_': 'm'},
    pitfalls="Using degrees where radians are expected; formula assumes equal launch/landing height.",
    verify_fn=_mech002_verify,
)


def _mech003_eqs(k):
    m1, m2, g = k['m1'], k['m2'], k['g']
    a, T = S('a'), S('T')
    return [sp.Eq(T - m1 * g, m1 * a), sp.Eq(m2 * g - T, m2 * a)]


MECH003 = FormulaCard(
    id="MECH-DYN-ATWOOD", name="Atwood machine",
    topic="Mechanics", subtopic="Dynamics",
    applicability="Two masses, frictionless massless pulley, massless inextensible string.",
    required_knowns=['m1', 'm2', 'g'], solves_for=['a', 'T'],
    build_equations=_mech003_eqs,
    output_units={'a': 'm/s^2', 'T': 'N'},
    pitfalls="Inconsistent sign convention across the two masses' equations.",
    must_be_positive=['T'],
)


def _mech004_eqs(k):
    sin_t, cos_t = _sin_cos_deg(k['theta_deg'])
    mu, g, d = k['mu'], k['g'], k['d']
    a, v = S('a'), S('v')
    return [sp.Eq(a, g * (sin_t - mu * cos_t)), sp.Eq(v, sp.sqrt(2 * a * d))]


MECH004 = FormulaCard(
    id="MECH-DYN-INCLINE", name="Block sliding down incline with kinetic friction",
    topic="Mechanics", subtopic="Dynamics",
    applicability="Requires tan(theta) > mu_k, else the block does not slide at all — check before trusting a>0.",
    required_knowns=['theta_deg', 'mu', 'g', 'd'], solves_for=['a', 'v'],
    build_equations=_mech004_eqs,
    output_units={'a': 'm/s^2', 'v': 'm/s'},
    pitfalls="Not checking tan(theta) > mu_k before computing a 'sliding' answer.",
    must_be_positive=['a', 'v'],
)


def _mech005_eqs(k):
    m, kk, x = k['m'], k['k'], k['x']
    v = S('v')
    return [sp.Eq(sp.Rational(1, 2) * kk * x**2, sp.Rational(1, 2) * m * v**2)]


MECH005 = FormulaCard(
    id="MECH-ENE-SPRING", name="Spring energy to kinetic energy",
    topic="Mechanics", subtopic="Work & Energy",
    applicability="Ideal spring, frictionless surface, all spring PE converts to block KE.",
    required_knowns=['m', 'k', 'x'], solves_for=['v'],
    build_equations=_mech005_eqs,
    output_units={'v': 'm/s'},
    pitfalls="Forgetting the setup requires a frictionless surface and an ideal spring.",
    must_be_positive=['v'],
)


def _mech006_eqs(k):
    m1, v1, m2 = k['m1'], k['v1'], k['m2']
    vf, KEi, KEf, dKE = S('vf'), S('KEi'), S('KEf'), S('dKE')
    return [sp.Eq(m1 * v1, (m1 + m2) * vf),
            sp.Eq(KEi, sp.Rational(1, 2) * m1 * v1**2),
            sp.Eq(KEf, sp.Rational(1, 2) * (m1 + m2) * vf**2),
            sp.Eq(dKE, KEi - KEf)]


MECH006 = FormulaCard(
    id="MECH-MOM-INELASTIC", name="Perfectly inelastic collision",
    topic="Mechanics", subtopic="Momentum",
    applicability="Second mass initially at rest; masses stick together after collision.",
    required_knowns=['m1', 'v1', 'm2'], solves_for=['vf', 'KEi', 'KEf', 'dKE'],
    build_equations=_mech006_eqs,
    output_units={'vf': 'm/s', 'KEi': 'J', 'KEf': 'J', 'dKE': 'J'},
    pitfalls="Conserving KE as if the collision were elastic.",
    must_be_positive=['dKE'],
)


def _mech007_eqs(k):
    M, R, tau, t = k['M'], k['R'], k['tau'], k['t']
    I, alpha, omega = S('I'), S('alpha'), S('omega')
    return [sp.Eq(I, sp.Rational(1, 2) * M * R**2), sp.Eq(tau, I * alpha), sp.Eq(omega, alpha * t)]


MECH007 = FormulaCard(
    id="MECH-ROT-TORQUE", name="Solid disk under constant torque",
    topic="Mechanics", subtopic="Rotation",
    applicability="Starts from rest; disk (I=1/2 M R^2), not a hoop or sphere.",
    required_knowns=['M', 'R', 'tau', 't'], solves_for=['I', 'alpha', 'omega'],
    build_equations=_mech007_eqs,
    output_units={'I': 'kg*m^2', 'alpha': 'rad/s^2', 'omega': 'rad/s'},
    pitfalls="Using the wrong moment-of-inertia formula for the shape.",
    must_be_positive=['I', 'alpha', 'omega'],
)


def _mech008_eqs(k):
    G, M, h, Re = k['G'], k['M'], k['h'], k['Re']
    r, v, T = S('r'), S('v'), S('T')
    return [sp.Eq(r, Re + h), sp.Eq(v, sp.sqrt(G * M / r)), sp.Eq(T, 2 * sp.pi * r / v)]


def _mech008_verify(knowns, solved):
    r = solved['r']
    G, M = knowns['G'], knowns['M']
    T_check = float(2 * sp.pi * sp.sqrt(r**3 / (G * M)))
    ok = abs(T_check - solved['T']) < 1e-3
    return ok, f"T re-derived via 2*pi*sqrt(r^3/GM) gives {T_check:.4f} s vs solved {solved['T']:.4f} s"


MECH008 = FormulaCard(
    id="MECH-GRAV-ORBIT", name="Circular satellite orbit",
    topic="Mechanics", subtopic="Gravitation",
    applicability="Circular orbit; r measured from the central body's center, not surface altitude alone.",
    required_knowns=['G', 'M', 'h', 'Re'], solves_for=['r', 'v', 'T'],
    build_equations=_mech008_eqs,
    output_units={'r': 'm', 'v': 'm/s', 'T': 's'},
    pitfalls="Using altitude instead of the full orbital radius (Re+h).",
    must_be_positive=['r', 'v', 'T'],
    verify_fn=_mech008_verify,
)

def _mech009_eqs(k):
    # Halliday & Resnick: centripetal force F = m v^2/R (eq. 6-18) supplied by static
    # friction at its maximum f_s,max = mu_s F_N (eq. 6-1), with F_N = m g on a flat
    # surface and v = omega R. Mass cancels: mu_s g = omega^2 R.
    mu, g, omega = k['mu'], k['g'], k['omega']
    r = S('r')
    return [sp.Eq(mu * g, omega**2 * r)]


def _mech009_verify(knowns, solved):
    # Independent path, in the book's speed form (Sample Problem 6.05 with no lift):
    # at the largest radius the speed v = omega*r must satisfy v^2/r = mu*g.
    v = knowns['omega'] * solved['r']
    lhs = v**2 / solved['r']
    rhs = knowns['mu'] * knowns['g']
    ok = abs(lhs - rhs) <= 1e-9 * max(1.0, abs(rhs))
    return ok, f"v^2/r with v = omega*r gives {lhs:.6g}; mu*g = {rhs:.6g}"


MECH009 = FormulaCard(
    id="MECH-CIRC-FRICTION", name="Static friction holding an object on a rotating flat surface",
    topic="Mechanics", subtopic="Dynamics",
    applicability="Flat, horizontal surface turning at a constant angular speed; static friction "
                  "is the only horizontal force. Gives the LARGEST radius before the object "
                  "slides. mu here is the static coefficient at the verge of sliding.",
    required_knowns=['mu', 'g', 'omega'], solves_for=['r'],
    build_equations=_mech009_eqs,
    output_units={'r': 'm'},
    pitfalls="Keeping the mass in the answer (it cancels), or using a tilted surface, where the "
             "normal force is no longer m*g.",
    must_be_positive=['r'],
    verify_fn=_mech009_verify,
)


def _mech010_eqs(k):
    # Block moving UP a fixed incline: gravity's slope component (g sin) and kinetic
    # friction (mu g cos, which points DOWN the slope while the block rises) both slow it.
    # A numeric angle gets float sin/cos. Exact sin(13*pi/180) sends sympy's solver into
    # algebraic-number factoring that runs for minutes (measured: MECH-DYN-INCLINE hangs
    # on theta = 13, OpenStax Example 6.14's angle). A symbolic angle stays exact.
    sin_t, cos_t = _sin_cos_deg(k['theta_deg'])
    v0, mu, g = k['v0'], k['mu'], k['g']
    a_up, t_stop, d_up = S('a_up'), S('t_stop'), S('d_up')
    return [sp.Eq(a_up, g * (sin_t + mu * cos_t)),
            sp.Eq(t_stop, v0 / a_up),
            sp.Eq(d_up, v0**2 / (2 * a_up))]


def _mech010_verify(knowns, solved):
    # Independent route, work-energy instead of kinematics: the block's starting kinetic
    # energy is used up by climbing and by friction over the distance d,
    #   1/2 m v0^2 = m g d sin(theta) + mu m g cos(theta) d   (m cancels).
    # Then, with constant deceleration, the average speed on the way up is v0/2, so the
    # time is d / (v0/2). Neither line uses the card's a_up.
    th = math.radians(knowns['theta_deg'])
    v0, mu, g = knowns['v0'], knowns['mu'], knowns['g']
    d_energy = v0**2 / (2 * g * (math.sin(th) + mu * math.cos(th)))
    t_avg = d_energy / (v0 / 2)
    tol = 1e-9
    ok = (abs(d_energy - solved['d_up']) <= tol * max(1.0, abs(d_energy))
          and abs(t_avg - solved['t_stop']) <= tol * max(1.0, abs(t_avg)))
    return ok, (f"work-energy gives d = {d_energy:.6g} m (card {solved['d_up']:.6g} m); "
                f"d/(v0/2) gives t = {t_avg:.6g} s (card {solved['t_stop']:.6g} s)")


MECH010 = FormulaCard(
    id="MECH-DYN-INCLINE-UP", name="Block sliding UP an incline with kinetic friction",
    topic="Mechanics", subtopic="Dynamics",
    applicability="Block already moving UP a fixed incline at v0 (launched or pushed, then "
                  "released); kinetic friction acts DOWN the slope while it rises. Gives the "
                  "deceleration, the time and the distance until it stops at its highest "
                  "point. Whether it then slides back is a separate question (sliding DOWN "
                  "is MECH-DYN-INCLINE).",
    required_knowns=['v0', 'theta_deg', 'mu', 'g'], solves_for=['a_up', 't_stop', 'd_up'],
    build_equations=_mech010_eqs,
    output_units={'a_up': 'm/s^2', 't_stop': 's', 'd_up': 'm'},
    pitfalls="Using the sliding-down form g(sin - mu cos): on the way UP friction also points "
             "down the slope, so the two ADD to g(sin + mu cos).",
    must_be_positive=['a_up', 't_stop', 'd_up'],
    verify_fn=_mech010_verify,
)

# DEV-split cards, second pass (2026-12-10); see eval/dev_gap_analysis.md. Same rules as
# the first pass: new output names, equations built in symbols with inputs substituted
# last (_subs_inputs).

def _mech011_eqs(k):
    # Fall from rest through h, then stopped over a distance d by the ground. Work-energy
    # over the WHOLE motion (gravity acts over h + d, the ground only over d):
    #   F d = m g (h + d)  ->  F = m g (1 + h/d).
    # F is the (average) force the ground exerts, which INCLUDES supporting the weight.
    F = S('F_stop')
    return _subs_inputs(k, ('m', 'g', 'h_fall', 'd_stop'), lambda m, g, h, d: [
        sp.Eq(F, m * g * (1 + h / d))])


def _mech011_verify(knowns, solved):
    # Independent route through kinematics: impact speed v^2 = 2 g h, constant deceleration
    # a = v^2 / (2 d) over the stopping distance, and Newton's second law with the weight
    # still acting during the stop: F - m g = m a.
    m, g, h, d = knowns['m'], knowns['g'], knowns['h_fall'], knowns['d_stop']
    v2 = 2 * g * h
    a = v2 / (2 * d)
    F_kin = m * (g + a)
    ok = abs(F_kin - solved['F_stop']) <= 1e-9 * abs(F_kin)
    return ok, (f"impact speed {math.sqrt(v2):.6g} m/s, deceleration {a:.6g} m/s^2, "
                f"m(g + a) = {F_kin:.6g} N vs card {solved['F_stop']:.6g} N")


MECH011 = FormulaCard(
    id="MECH-STOPPING-FORCE", name="Average force stopping a falling body over a short distance",
    topic="Mechanics", subtopic="Work & Energy",
    applicability="Body of mass m drops FROM REST through height h_fall (to first contact), "
                  "then is brought to rest over a stopping distance d_stop (knees bending, "
                  "sand, a crumple zone) by a constant (average) force. F_stop is the force "
                  "the ground or support exerts on the body during the stop, weight "
                  "included. Not for a body that arrives with a given speed, or bounces.",
    required_knowns=['m', 'g', 'h_fall', 'd_stop'],
    solves_for=['F_stop'],
    build_equations=_mech011_eqs,
    output_units={'F_stop': 'N'},
    pitfalls="Dropping the weight term (m g h/d is the NET decelerating force; the ground "
             "pushes m g more than that); stopping distance in cm not converted to m.",
    must_be_positive=['F_stop'],
    verify_fn=_mech011_verify,
)

MECHANICS_CARDS = [MECH001, MECH002, MECH003, MECH004, MECH005, MECH006, MECH007, MECH008,
                   MECH009, MECH010, MECH011]

# ---------------------------------------------------------------- E&M


def _em001_eqs(k):
    ke, q1, q2, r = k['k_e'], k['q1_abs'], k['q2_abs'], k['r']
    F = S('F')
    return [sp.Eq(F, ke * q1 * q2 / r**2)]


EM001 = FormulaCard(
    id="EM-ELEC-COULOMB", name="Coulomb's law", topic="E&M", subtopic="Electrostatics",
    applicability="Point charges (or spherically symmetric charge distributions treated as points); vacuum/air.",
    required_knowns=['k_e', 'q1_abs', 'q2_abs', 'r'], solves_for=['F'],
    build_equations=_em001_eqs,
    output_units={'F': 'N'},
    pitfalls="Using signed charges instead of magnitudes in the force formula; sign only sets direction.",
    must_be_positive=['F'],
)


def _em002_eqs(k):
    ke, Q, r = k['k_e'], k['Q'], k['r']
    E = S('E')
    return [sp.Eq(E, ke * Q / r**2)]


EM002 = FormulaCard(
    id="EM-ELEC-FIELD-POINT", name="Electric field of a point charge", topic="E&M", subtopic="Electrostatics",
    applicability="Point charge (or outside a spherically symmetric charge distribution).",
    required_knowns=['k_e', 'Q', 'r'], solves_for=['E'],
    build_equations=_em002_eqs,
    output_units={'E': 'N/C'},
    pitfalls="Field direction depends only on the source charge's sign, not on any test charge.",
    must_be_positive=['E'],
)


def _em003_eqs(k):
    ke, Q, R, r_in, r_out = k['k_e'], k['Q'], k['R'], k['r_in'], k['r_out']
    E_in, E_out = S('E_in'), S('E_out')
    return [sp.Eq(E_in, ke * Q * r_in / R**3), sp.Eq(E_out, ke * Q / r_out**2)]


def _em003_verify(knowns, solved):
    ke, Q, R = knowns['k_e'], knowns['Q'], knowns['R']
    E_in_at_R = float(ke * Q * R / R**3)
    E_out_at_R = float(ke * Q / R**2)
    ok = abs(E_in_at_R - E_out_at_R) < 1e-3
    return ok, f"boundary continuity at r=R: E_in-formula={E_in_at_R:.4e}, E_out-formula={E_out_at_R:.4e}"


EM003 = FormulaCard(
    id="EM-ELEC-GAUSS-SPHERE", name="Gauss's law: uniformly charged insulating sphere",
    topic="E&M", subtopic="Electrostatics",
    applicability="Solid insulating sphere, charge uniform through the volume (not a shell).",
    required_knowns=['k_e', 'Q', 'R', 'r_in', 'r_out'], solves_for=['E_in', 'E_out'],
    build_equations=_em003_eqs,
    output_units={'E_in': 'N/C', 'E_out': 'N/C'},
    pitfalls="Using the point-charge formula inside the sphere instead of the r-scaled interior form.",
    must_be_positive=['E_in', 'E_out'],
    verify_fn=_em003_verify,
)


def _em004_eqs(k):
    R1, R2, R3, V = k['R1'], k['R2'], k['R3'], k['V']
    Rs, Req, It, I1, I2 = S('R_series'), S('R_eq'), S('I_total'), S('I_branch1'), S('I_branch2')
    return [sp.Eq(Rs, R1 + R2), sp.Eq(Req, (Rs * R3) / (Rs + R3)),
            sp.Eq(It, V / Req), sp.Eq(I1, V / Rs), sp.Eq(I2, V / R3)]


def _em004_verify(knowns, solved):
    total_check = solved['I_branch1'] + solved['I_branch2']
    ok = abs(total_check - solved['I_total']) < 1e-6
    return ok, f"KCL check: I_branch1+I_branch2={total_check:.4f} A vs I_total={solved['I_total']:.4f} A"


EM004 = FormulaCard(
    id="EM-CIRC-SERIES-PARALLEL", name="Series pair in parallel with a third resistor",
    topic="E&M", subtopic="Circuits",
    applicability="R1,R2 in series; that combination in parallel with R3; ideal source, ideal wires.",
    required_knowns=['R1', 'R2', 'R3', 'V'], solves_for=['R_series', 'R_eq', 'I_total', 'I_branch1', 'I_branch2'],
    build_equations=_em004_eqs,
    output_units={'R_series': 'ohm', 'R_eq': 'ohm', 'I_total': 'A', 'I_branch1': 'A', 'I_branch2': 'A'},
    pitfalls="Forgetting each parallel branch sees the full source voltage, not a divided voltage.",
    must_be_positive=['R_series', 'R_eq', 'I_total', 'I_branch1', 'I_branch2'],
    verify_fn=_em004_verify,
)


def _em005_eqs(k):
    R, C, V0 = k['R'], k['C'], k['V0']
    tau, Vc = S('tau'), S('Vc')
    return [sp.Eq(tau, R * C), sp.Eq(Vc, V0 * (1 - sp.exp(-1)))]


def _em005_verify(knowns, solved):
    ratio = solved['Vc'] / knowns['V0']
    expected = 1 - float(sp.exp(-1))
    ok = abs(ratio - expected) < 1e-6
    return ok, f"Vc/V0={ratio:.4f} vs the universal one-time-constant charging fraction 1-1/e={expected:.4f}"


EM005 = FormulaCard(
    id="EM-CIRC-RC-CHARGE-1TAU", name="RC charging, evaluated at t = one time constant",
    topic="E&M", subtopic="Circuits",
    applicability="Series RC, charging from zero charge; SCOPED to t=tau specifically, not arbitrary t.",
    required_knowns=['R', 'C', 'V0'], solves_for=['tau', 'Vc'],
    build_equations=_em005_eqs,
    output_units={'tau': 's', 'Vc': 'V'},
    pitfalls="Swapping the charging form (1-e^-t/tau) for the discharging form (e^-t/tau).",
    must_be_positive=['tau', 'Vc'],
    verify_fn=_em005_verify,
)


def _em006_eqs(k):
    q, m, v, B = k['q'], k['m'], k['v'], k['B']
    r, T = S('r'), S('T')
    return [sp.Eq(r, m * v / (q * B)), sp.Eq(T, 2 * sp.pi * m / (q * B))]


def _em006_verify(knowns, solved):
    v = knowns['v']
    r = solved['r']
    T_check = float(2 * sp.pi * r / v)
    ok = abs(T_check - solved['T']) < 1e-12
    return ok, f"T re-derived via 2*pi*r/v gives {T_check:.6e} s vs solved {solved['T']:.6e} s"


EM006 = FormulaCard(
    id="EM-MAG-LORENTZ-CIRCULAR", name="Charged particle circular motion in a B field",
    topic="E&M", subtopic="Magnetism",
    applicability="Velocity perpendicular to B; non-relativistic speed.",
    required_knowns=['q', 'm', 'v', 'B'], solves_for=['r', 'T'],
    build_equations=_em006_eqs,
    output_units={'r': 'm', 'T': 's'},
    pitfalls="Assuming period depends on speed — it doesn't, in the non-relativistic limit.",
    must_be_positive=['r', 'T'],
    verify_fn=_em006_verify,
)


def _em007_eqs(k):
    B, I, L, theta_deg = k['B'], k['I'], k['L'], k['theta_deg']
    F = S('F')
    return [sp.Eq(F, B * I * L * sp.sin(sp.rad(theta_deg)))]


EM007 = FormulaCard(
    id="EM-MAG-FORCE-WIRE", name="Force on a current-carrying wire", topic="E&M", subtopic="Magnetism",
    applicability="Straight wire segment, uniform B field.",
    required_knowns=['B', 'I', 'L', 'theta_deg'], solves_for=['F'],
    build_equations=_em007_eqs,
    output_units={'F': 'N'},
    pitfalls="Dropping the sin(theta) factor when the field isn't perpendicular to the current.",
    must_be_positive=['F'],
)


def _em008_eqs(k):
    r, dBdt = k['r'], k['dBdt']
    A, EMF = S('A'), S('EMF')
    return [sp.Eq(A, sp.pi * r**2), sp.Eq(EMF, A * dBdt)]


EM008 = FormulaCard(
    id="EM-IND-FARADAY", name="Faraday's law, fixed-area loop", topic="E&M", subtopic="Induction",
    applicability="Loop area fixed; B uniform and perpendicular to the loop.",
    required_knowns=['r', 'dBdt'], solves_for=['A', 'EMF'],
    build_equations=_em008_eqs,
    output_units={'A': 'm^2', 'EMF': 'V'},
    pitfalls="Assuming induction requires motion — a changing field alone induces an EMF.",
    must_be_positive=['A', 'EMF'],
)

def _em009_eqs(k):
    # Griffiths, Introduction to Electrodynamics, sec. 3.2.3, eq. 3.12: a point charge q at
    # distance d from an infinite grounded conducting plane is attracted with
    # F = (1/4 pi eps0) q^2 / (2d)^2 -- the force from an image charge -q at distance 2d.
    ke, q, d = k['k_e'], k['q_abs'], k['d_plane']
    F = S('F')
    return [sp.Eq(F, ke * q**2 / (2 * d)**2)]


def _em009_verify(knowns, solved):
    # Independent path: Coulomb's law (Halliday & Resnick eq. 21-4) between q and its
    # image -q, separated by 2d, must give the same magnitude.
    q, d = knowns['q_abs'], knowns['d_plane']
    coulomb = knowns['k_e'] * q * q / (2 * d) ** 2
    ok = abs(coulomb - solved['F']) <= 1e-9 * max(1.0, abs(coulomb))
    return ok, f"Coulomb force from image charge at 2d = {coulomb:.6g} N vs solved {solved['F']:.6g} N"


EM009 = FormulaCard(
    id="EM-ELEC-IMAGE-PLANE", name="Point charge near a grounded conducting plane (image charge)",
    topic="E&M", subtopic="Electrostatics",
    applicability="One point charge in front of an INFINITE, GROUNDED conducting plane; d is "
                  "the charge's distance to the plane. The force pulls the charge toward the "
                  "plane. Not for two separate charges (use Coulomb's law).",
    required_knowns=['k_e', 'q_abs', 'd_plane'], solves_for=['F'],
    build_equations=_em009_eqs,
    output_units={'F': 'N'},
    pitfalls="Using d instead of 2d: the image charge sits as far behind the plane as the real "
             "charge is in front, so the separation is 2d.",
    must_be_positive=['F'],
    verify_fn=_em009_verify,
)

# Capacitors in parallel + stored energy (battery P021, 2026-12-09).
# NAMING: `C` is already the RC card's capacitance INPUT and `V` the source voltage, so
# the outputs take new names (C_eq, U_cap) and never overload an existing solves_for.
# That is what keeps these cards out of every existing problem's candidate list:
# retrieve() only pulls cards whose solves_for overlaps the asked unknowns.

def _em010_eqs(k):
    # OpenStax University Physics Vol. 2, sec. 8.2 (capacitors in parallel): parallel
    # capacitances add, Cp = C1 + C2 + ... , so n identical ones give Cp = n*C.
    # Sec. 8.3 (energy stored in a capacitor): U = C V^2 / 2.
    #   https://openstax.org/books/university-physics-volume-2/pages/8-2-capacitors-in-series-and-in-parallel
    #   https://openstax.org/books/university-physics-volume-2/pages/8-3-energy-stored-in-a-capacitor
    # Book check (eval/ci_check.py): Example 8.9 defibrillator, 8.00 uF at 1.00e4 V
    # stores 4.00e2 J.
    n, C_each, V = k['n_caps'], k['C_each'], k['V']
    C_eq, U = S('C_eq'), S('U_cap')
    return [sp.Eq(C_eq, n * C_each), sp.Eq(U, C_eq * V**2 / 2)]


def _em010_verify(knowns, solved):
    # Independent path: in parallel EACH capacitor sees the full V, so the total energy is
    # n times one capacitor's C_each V^2 / 2 -- built without ever forming C_eq.
    n, C_each, V = knowns['n_caps'], knowns['C_each'], knowns['V']
    U_sum = n * (C_each * V**2 / 2)
    ok = abs(U_sum - solved['U_cap']) <= 1e-9 * max(abs(U_sum), 1e-30)
    return ok, f"n x per-capacitor energy C_each*V^2/2 = {U_sum:.6g} J vs solved {solved['U_cap']:.6g} J"


EM010 = FormulaCard(
    id="EM-CAP-PARALLEL-IDENTICAL", name="Identical capacitors in parallel: capacitance and stored energy",
    topic="E&M", subtopic="Circuits",
    applicability="n IDENTICAL capacitors connected in PARALLEL across one voltage V, fully "
                  "charged. Every capacitor sees the full V. Not for series connections.",
    required_knowns=['n_caps', 'C_each', 'V'], solves_for=['C_eq', 'U_cap'],
    build_equations=_em010_eqs,
    output_units={'C_eq': 'F', 'U_cap': 'J'},
    pitfalls="Adding reciprocals (that is the SERIES rule); dividing V among parallel "
             "capacitors -- each one sees the full V.",
    must_be_positive=['C_eq', 'U_cap'],
    verify_fn=_em010_verify,
)


def _em011_eqs(k):
    # OpenStax University Physics Vol. 2, sec. 8.2: Cp = C1 + C2 + C3; sec. 8.3:
    # U = Cp V^2 / 2. A problem asking only for Cp needs no V: the partial-closure path in
    # pipeline.py answers C_eq alone and still declines U_cap without V.
    # Book check: Example 8.5, 1.0 + 5.0 + 8.0 uF in parallel -> Cp = 14.0 uF.
    C1, C2, C3, V = k['C1'], k['C2'], k['C3'], k['V']
    C_eq, U = S('C_eq'), S('U_cap')
    return [sp.Eq(C_eq, C1 + C2 + C3), sp.Eq(U, C_eq * V**2 / 2)]


def _em011_verify(knowns, solved):
    # Independent path: charge. Each capacitor holds Q_i = C_i V (C = Q/V, sec. 8.1), the
    # parallel network holds the sum, and Cp = Q_total / V. Energy is checked as the sum of
    # the three separate C_i V^2 / 2 terms.
    V = knowns['V']
    caps = [knowns['C1'], knowns['C2'], knowns['C3']]
    Cp_from_Q = sum(c * V for c in caps) / V
    U_sum = sum(c * V**2 / 2 for c in caps)
    ok = (abs(Cp_from_Q - solved['C_eq']) <= 1e-9 * abs(Cp_from_Q)
          and abs(U_sum - solved['U_cap']) <= 1e-9 * max(abs(U_sum), 1e-30))
    return ok, (f"sum of charges C_i*V over V gives {Cp_from_Q:.6g} F vs solved "
                f"{solved['C_eq']:.6g} F; sum of C_i*V^2/2 = {U_sum:.6g} J vs {solved['U_cap']:.6g} J")


EM011 = FormulaCard(
    id="EM-CAP-PARALLEL-THREE", name="Three capacitors in parallel: capacitance and stored energy",
    topic="E&M", subtopic="Circuits",
    applicability="Exactly THREE capacitors C1, C2, C3 connected in PARALLEL (values may "
                  "differ) across one voltage V. Not for series or mixed networks.",
    required_knowns=['C1', 'C2', 'C3', 'V'], solves_for=['C_eq', 'U_cap'],
    build_equations=_em011_eqs,
    output_units={'C_eq': 'F', 'U_cap': 'J'},
    pitfalls="Using the series reciprocal rule; parallel capacitances simply add.",
    must_be_positive=['C_eq', 'U_cap'],
    verify_fn=_em011_verify,
)


def _em012_eqs(k):
    # OpenStax University Physics Vol. 2, sec. 7.3 (calculations of electric potential):
    # outside a spherical charge distribution the potential is that of a point charge, so
    # an isolated conducting sphere of radius R holding q sits at V = k q / R relative to
    # infinity, giving q = R V / k.
    #   https://openstax.org/books/university-physics-volume-2/pages/7-3-calculations-of-electric-potential
    # Book check: Example 7.11 Van de Graaff, R = 0.125 m at 100 kV -> q = 1.39e-6 C.
    # Names are new on purpose: `R` already means radius OR resistance, `V` source
    # voltage, `Q` an input source charge.
    ke, R, V = k['k_e'], k['R_sphere'], k['V_surface']
    Q = S('Q_sphere')
    return [sp.Eq(V, ke * Q / R)]


def _em012_verify(knowns, solved):
    # Independent path: capacitance. An isolated sphere has C = 4 pi eps0 R (OpenStax
    # sec. 8.1: spherical capacitor with the outer shell taken to infinity), and Q = C V.
    # eps0 is taken from the same k_e the card used (eps0 = 1/(4 pi k)), so a student's
    # rounded k = 9e9 is honoured consistently rather than flagged against CODATA.
    eps0 = 1 / (4 * float(sp.pi) * knowns['k_e'])
    C_sphere = 4 * float(sp.pi) * eps0 * knowns['R_sphere']
    Q_check = C_sphere * knowns['V_surface']
    ok = abs(Q_check - solved['Q_sphere']) <= 1e-9 * max(abs(Q_check), 1e-30)
    return ok, (f"C = 4*pi*eps0*R = {C_sphere:.6g} F, Q = C*V = {Q_check:.6g} C vs solved "
                f"{solved['Q_sphere']:.6g} C")


EM012 = FormulaCard(
    id="EM-ELEC-SPHERE-POTENTIAL", name="Charge on an isolated conducting sphere at potential V",
    topic="E&M", subtopic="Electrostatics",
    applicability="ISOLATED conducting sphere (or thin spherical shell, e.g. a soap bubble) "
                  "in vacuum/air; V is its potential relative to infinity (zero far away). "
                  "Not for a sphere near other conductors or a grounded shell around it.",
    required_knowns=['k_e', 'R_sphere', 'V_surface'], solves_for=['Q_sphere'],
    build_equations=_em012_eqs,
    output_units={'Q_sphere': 'C'},
    pitfalls="Using the point-charge field formula (k q / r^2) instead of the potential "
             "(k q / r); forgetting to convert cm to m.",
    verify_fn=_em012_verify,
)


def _em013_eqs(k):
    # OpenStax University Physics Vol. 2, sec. 9.4 (Ohm's law): V = I R.
    #   https://openstax.org/books/university-physics-volume-2/pages/9-4-ohms-law
    # Book check: Example 9.8(a), 9.00 V driving 3.00 mA -> R = 3.00 kOhm.
    # Output is R_dc, not R or R_eq: `R` is already radius/resistance INPUT and R_eq is the
    # series-parallel card's output, so this generic card can never join their problems.
    V, I = k['V'], k['I']
    R = S('R_dc')
    return [sp.Eq(V, I * R)]


def _em013_verify(knowns, solved):
    # Independent path: power. The source delivers P = V I (OpenStax sec. 9.5) and the
    # resistor dissipates P = I^2 R; with steady DC they must be equal.
    V, I, R = knowns['V'], knowns['I'], solved['R_dc']
    p_source, p_resistor = V * I, I**2 * R
    ok = abs(p_source - p_resistor) <= 1e-9 * max(abs(p_source), 1e-30)
    return ok, f"source power V*I = {p_source:.6g} W vs dissipated I^2*R = {p_resistor:.6g} W"


EM013 = FormulaCard(
    id="EM-CIRC-OHM-DC", name="Resistance from Ohm's law on steady DC",
    topic="E&M", subtopic="Circuits",
    applicability="Steady DC (the battery has been connected long enough for transients to "
                  "die out). An ideal inductor then acts as a plain wire (no changing current, "
                  "no voltage across it) and a capacitor is fully charged and carries no "
                  "current (since a current does flow, the capacitor is not in the "
                  "resistor's path). The only element limiting the steady current is the "
                  "resistor: R = V/I. Not for AC or for the moment just after switching.",
    required_knowns=['V', 'I'], solves_for=['R_dc'],
    build_equations=_em013_eqs,
    output_units={'R_dc': 'ohm'},
    pitfalls="Asking for L or C values: on steady DC they drop out. Forgetting mA -> A.",
    must_be_positive=['R_dc'],
    verify_fn=_em013_verify,
)

# DEV-split cards (2026-12-10), built from the hand-parse gap analysis in
# eval/dev_gap_analysis.md. New output names throughout (C_per_m, L_per_m, E_pulse, L_self):
# `C`, `L`, `R` and `E` already mean other things in this KB, and retrieve() only pulls a
# card whose solves_for overlaps the asked unknowns, so new names keep these cards out of
# every existing problem's candidate list.
# These cards build their equations in SYMBOLS and substitute the inputs last
# (_subs_inputs), so a numeric equation has the same expression tree as the cached symbolic
# solution. Built straight from Python floats, 1/(Z0*v) and the solved (1/Z0)*(1/v) came out
# one rounding step apart (residual ~6e-27), and the partial-closure path, which demands an
# exact symbolic zero, flagged a correct answer.

def _em014_eqs(k):
    # Lossless transmission line (telegrapher's equations): Z0 = sqrt(L'/C') and
    # v = 1/sqrt(L'C'), so C' = 1/(Z0 v) and L' = Z0/v. A pulse of amplitude V lasting t
    # sees the line as a resistance Z0 while it travels, so it carries E = V^2 t / Z0.
    # The per-length values need no pulse data: partial closure answers C_per_m and L_per_m
    # alone and still declines E_pulse without V_pulse and t_pulse.
    Cp, Lp, Ep = S('C_per_m'), S('L_per_m'), S('E_pulse')
    return _subs_inputs(k, ('Z0', 'v_wave', 'V_pulse', 't_pulse'), lambda Z0, v, V, tp: [
        sp.Eq(Cp, 1 / (Z0 * v)), sp.Eq(Lp, Z0 / v), sp.Eq(Ep, V**2 * tp / Z0)])


def _em014_verify(knowns, solved):
    # Independent routes. (1) Run the line back: sqrt(L'/C') must give Z0 and
    # 1/sqrt(L'C') must give v. (2) Energy as stored FIELDS, not power x time: the pulse
    # occupies a length v t, holding (1/2 C' V^2 + 1/2 L' I^2) per metre with I = V/Z0.
    Cp, Lp = solved['C_per_m'], solved['L_per_m']
    Z0, v = knowns['Z0'], knowns['v_wave']
    z_back, v_back = math.sqrt(Lp / Cp), 1 / math.sqrt(Lp * Cp)
    tol = 1e-9
    ok = abs(z_back - Z0) <= tol * Z0 and abs(v_back - v) <= tol * v
    msg = f"sqrt(L'/C') = {z_back:.6g} ohm, 1/sqrt(L'C') = {v_back:.6g} m/s"
    if 'E_pulse' in solved:
        V, tp = knowns['V_pulse'], knowns['t_pulse']
        I = V / Z0
        e_fields = (0.5 * Cp * V**2 + 0.5 * Lp * I**2) * v * tp
        ok = ok and abs(e_fields - solved['E_pulse']) <= tol * max(abs(e_fields), 1e-300)
        msg += f"; field energy over the pulse length v*t = {e_fields:.6g} J vs {solved['E_pulse']:.6g} J"
    return ok, msg


EM014 = FormulaCard(
    id="EM-TLINE-LOSSLESS", name="Lossless transmission line: C and L per metre, pulse energy",
    topic="E&M", subtopic="Circuits",
    applicability="LOSSLESS line (coax or twin-lead) with characteristic impedance Z0 and "
                  "wave speed v_wave along it. Gives capacitance and inductance PER METRE and "
                  "the energy a travelling pulse of amplitude V_pulse and duration t_pulse "
                  "carries (the line looks like a resistance Z0 to the pulse). Not for lossy "
                  "lines or for a pulse after it has reflected and overlaps itself.",
    required_knowns=['Z0', 'v_wave', 'V_pulse', 't_pulse'],
    solves_for=['C_per_m', 'L_per_m', 'E_pulse'],
    build_equations=_em014_eqs,
    output_units={'C_per_m': 'F/m', 'L_per_m': 'H/m', 'E_pulse': 'J'},
    pitfalls="Swapping the two: C' = 1/(Z0 v) but L' = Z0/v. Taking v as the speed of light "
             "when the line states a slower speed (a dielectric-filled coax).",
    must_be_positive=['C_per_m', 'L_per_m', 'E_pulse'],
    verify_fn=_em014_verify,
)


def _em015_eqs(k):
    # Long solenoid: B = mu0 N I / l inside, flux through each turn B pi r^2, and
    # L = N Phi / I = mu0 N^2 pi r^2 / l. End effects ignored, so l >> r is required.
    L = S('L_self')
    return _subs_inputs(k, ('mu_0', 'N_turns', 'l_coil', 'r_coil'), lambda mu0, N, l, r: [
        sp.Eq(L, mu0 * N**2 * sp.pi * r**2 / l)])


def _em015_verify(knowns, solved):
    # Independent route: magnetic energy. Drive a test current I = 1 A; the field
    # B = mu0 N I / l fills the volume pi r^2 l with energy density B^2/(2 mu0), and the
    # stored energy must equal (1/2) L I^2.
    mu0, N, l, r = knowns['mu_0'], knowns['N_turns'], knowns['l_coil'], knowns['r_coil']
    I = 1.0
    B = mu0 * N * I / l
    U = B**2 / (2 * mu0) * math.pi * r**2 * l
    L_energy = 2 * U / I**2
    ok = abs(L_energy - solved['L_self']) <= 1e-9 * abs(L_energy)
    return ok, f"field energy B^2/(2 mu0) x volume gives L = 2U/I^2 = {L_energy:.6g} H vs {solved['L_self']:.6g} H"


EM015 = FormulaCard(
    id="EM-IND-SOLENOID", name="Self-inductance of a long solenoid",
    topic="E&M", subtopic="Induction",
    applicability="LONG air-core solenoid (length much greater than radius; edge effects "
                  "ignored), N_turns turns wound uniformly over length l_coil, radius r_coil. "
                  "Not for a short coil, a toroid, an iron core, or mutual inductance.",
    required_knowns=['mu_0', 'N_turns', 'l_coil', 'r_coil'],
    solves_for=['L_self'],
    build_equations=_em015_eqs,
    output_units={'L_self': 'H'},
    pitfalls="Using N instead of N^2 (the turns both make the field and link the flux); "
             "using the diameter as r.",
    must_be_positive=['L_self'],
    verify_fn=_em015_verify,
)

# DEV-split cards, second pass (2026-12-10); see eval/dev_gap_analysis.md.

def _em016_eqs(k):
    # Thin ring (toroid) core of relative permeability mu_r, mean radius r, cross-section
    # A, with an air gap of width g cut across it. Ampere around the mean path, with B the
    # same in iron and gap (no fringing): N I = B l_iron / (mu0 mu_r) + B g / mu0, where
    # l_iron = 2 pi r - g. So L = N B A / I = mu0 N^2 A / (l_iron / mu_r + g).
    # g = 0 gives the plain toroid mu0 mu_r N^2 A / (2 pi r).
    L = S('L_toroid')
    return _subs_inputs(k, ('mu_0', 'N_turns', 'A_core', 'r_ring', 'gap_width', 'mu_r'),
                        lambda mu0, N, A, r, g, mur: [
                            sp.Eq(L, mu0 * N**2 * A / ((2 * sp.pi * r - g) / mur + g))])


def _em016_verify(knowns, solved):
    # Independent route: magnetic ENERGY in the two regions. Drive I = 1 A; the flux follows
    # from the series reluctances of iron and gap, B = flux / A is the same in both, and the
    # energy density is B^2 / (2 mu0 mu_r) in the iron and B^2 / (2 mu0) in the gap. The
    # total must equal (1/2) L I^2. Also checks the gap is shorter than the ring itself.
    mu0, N, A, r, g, mur = (knowns['mu_0'], knowns['N_turns'], knowns['A_core'],
                            knowns['r_ring'], knowns['gap_width'], knowns['mu_r'])
    I = 1.0
    l_iron = 2 * math.pi * r - g
    if not (0 <= g < 2 * math.pi * r) or mur <= 0:
        return False, f"gap {g:.4g} m must be >= 0 and shorter than the ring {2 * math.pi * r:.4g} m"
    reluctance = l_iron / (mu0 * mur * A) + g / (mu0 * A)
    B = N * I / reluctance / A
    U = B**2 / (2 * mu0 * mur) * A * l_iron + B**2 / (2 * mu0) * A * g
    L_energy = 2 * U / I**2
    ok = abs(L_energy - solved['L_toroid']) <= 1e-9 * abs(L_energy)
    return ok, (f"B = {B:.6g} T at 1 A; energy in iron + gap gives L = 2U/I^2 = "
                f"{L_energy:.6g} H vs card {solved['L_toroid']:.6g} H")


EM016 = FormulaCard(
    id="EM-IND-TOROID-GAP", name="Self-inductance of a coil on a ring core with an air gap",
    topic="E&M", subtopic="Induction",
    applicability="Coil of N_turns wound uniformly on a THIN ring (toroid) core: mean radius "
                  "r_ring much larger than the core's thickness, cross-section A_core, linear "
                  "core material of relative permeability mu_r (1 for air), with an air gap "
                  "of width gap_width (0 for no gap) small compared with the core's "
                  "thickness, so fringing is ignored. Not for a straight solenoid, a "
                  "saturating or hysteretic core, or a thick ring.",
    required_knowns=['mu_0', 'N_turns', 'A_core', 'r_ring', 'gap_width', 'mu_r'],
    solves_for=['L_toroid'],
    build_equations=_em016_eqs,
    output_units={'L_toroid': 'H'},
    pitfalls="Ignoring the gap: 1 mm of air can carry more reluctance than the whole iron "
             "path (0.63 m of iron at mu_r = 700 counts like 0.9 mm of air). Using the "
             "ring's radius as the core's cross-section radius.",
    must_be_positive=['L_toroid'],
    verify_fn=_em016_verify,
)


def _em017_eqs(k):
    # Parallel-plate capacitor charged to V across gap d_i, then DISCONNECTED (charge fixed)
    # and its plates pulled to d_f. Q = eps0 A V / d_i; the stored energy Q^2 d / (2 eps0 A)
    # grows linearly with the gap, and the external agent supplies the difference:
    #   W = Q^2 (d_f - d_i) / (2 eps0 A) = eps0 A V^2 (d_f - d_i) / (2 d_i^2).
    # Negative when the gap shrinks (the plates' attraction does the work).
    W = S('W_gap')
    return _subs_inputs(k, ('epsilon_0', 'A_plate', 'd_gap_initial', 'd_gap_final', 'V_charged'),
                        lambda e0, A, di, df, V: [
                            sp.Eq(W, (e0 * A * V / di)**2 * (df - di) / (2 * e0 * A))])


def _em017_verify(knowns, solved):
    # Independent route: FORCE x distance instead of energy. At fixed charge each plate sits
    # in the other's field sigma / (2 eps0), so the attraction F = Q^2 / (2 eps0 A) does not
    # depend on the gap; pulling slowly against it over (d_f - d_i) costs F (d_f - d_i).
    e0, A, di, df, V = (knowns['epsilon_0'], knowns['A_plate'], knowns['d_gap_initial'],
                        knowns['d_gap_final'], knowns['V_charged'])
    C0 = e0 * A / di
    Q = C0 * V
    sigma = Q / A
    F = Q * sigma / (2 * e0)
    W_force = F * (df - di)
    ok = abs(W_force - solved['W_gap']) <= 1e-9 * max(abs(W_force), 1e-300)
    return ok, (f"Q = {Q:.6g} C, plate attraction Q*sigma/(2 eps0) = {F:.6g} N, "
                f"F x (d_f - d_i) = {W_force:.6g} J vs card {solved['W_gap']:.6g} J")


EM017 = FormulaCard(
    id="EM-CAP-ISOLATED-GAP-WORK", name="Work to change the gap of an isolated parallel-plate capacitor",
    topic="E&M", subtopic="Electrostatics",
    applicability="Air (vacuum) parallel-plate capacitor of plate area A_plate, charged to "
                  "V_charged at gap d_gap_initial and then DISCONNECTED from the source, so "
                  "its charge stays fixed; the gap is changed slowly to d_gap_final. W_gap is "
                  "the work done by the external agent (negative if the gap shrinks). Edge "
                  "effects ignored. Not for a capacitor still connected to a battery (fixed V).",
    required_knowns=['epsilon_0', 'A_plate', 'd_gap_initial', 'd_gap_final', 'V_charged'],
    solves_for=['W_gap'],
    build_equations=_em017_eqs,
    output_units={'W_gap': 'J'},
    pitfalls="Treating the voltage as fixed (that is the connected case, where the battery "
             "also does work and the answer changes sign); forgetting the charge is set by "
             "the INITIAL gap.",
    must_be_positive=[],   # signed: negative when the gap shrinks
    verify_fn=_em017_verify,
)


def _em018_eqs(k):
    # Uniformly charged spherical shell (or conducting sphere), vacuum inside and outside.
    # The field jumps from 0 to sigma/eps0 across the surface; the charge feels the average,
    # sigma/(2 eps0), so the outward force per unit area is sigma^2/(2 eps0) (Griffiths
    # eq. 2.51), whatever the sign of Q.
    # Pressures here reach 1e16 Pa, where one float step is ~4 Pa; the pipeline's residual
    # check is relative to the equation's terms, so the plain form verifies.
    sig, p = S('sigma_shell'), S('p_shell')
    return _subs_inputs(k, ('epsilon_0', 'Q_shell', 'R_shell'), lambda e0, Q, R: [
        sp.Eq(sig, Q / (4 * sp.pi * R**2)),
        sp.Eq(p, (Q / (4 * sp.pi * R**2))**2 / (2 * e0))])


def _em018_verify(knowns, solved):
    # Independent route: virtual work. The shell's energy is U(R) = Q^2 / (8 pi eps0 R); the
    # outward force on the whole surface is -dU/dR (taken numerically here, a central
    # difference), spread over 4 pi R^2.
    e0, Q, R = knowns['epsilon_0'], knowns['Q_shell'], knowns['R_shell']

    def U(r):
        return Q**2 / (8 * math.pi * e0 * r)

    h = R * 1e-5
    force = -(U(R + h) - U(R - h)) / (2 * h)
    p_work = force / (4 * math.pi * R**2)
    ok = abs(p_work - solved['p_shell']) <= 1e-6 * abs(p_work)
    return ok, (f"-dU/dR / (4 pi R^2) from U = Q^2/(8 pi eps0 R) gives {p_work:.6g} Pa vs "
                f"card {solved['p_shell']:.6g} Pa")


EM018 = FormulaCard(
    id="EM-ELEC-SHELL-PRESSURE", name="Electrostatic pressure on a charged spherical shell",
    topic="E&M", subtopic="Electrostatics",
    applicability="Charge Q_shell spread UNIFORMLY over a thin spherical shell (or the surface "
                  "of a conducting sphere) of radius R_shell, vacuum inside and outside. Gives "
                  "the surface charge density and the outward electric force per unit area on "
                  "the surface, sigma^2/(2 eps0). Not for a solid (volume-charged) sphere or a "
                  "shell in a dielectric.",
    required_knowns=['epsilon_0', 'Q_shell', 'R_shell'],
    solves_for=['sigma_shell', 'p_shell'],
    build_equations=_em018_eqs,
    output_units={'sigma_shell': 'C/m^2', 'p_shell': 'Pa'},
    pitfalls="Using the full outside field sigma/eps0 instead of the average sigma/(2 eps0) "
             "(a factor of 2 too big); the force pushes OUTWARD for either sign of charge.",
    must_be_positive=['p_shell'],
    verify_fn=_em018_verify,
)

# DEV-split card, third pass (CE-58 in eval/dev_gap_analysis.md).

def _em019_eqs(k):
    # Two conductors embedded in a uniform medium of permittivity eps_r eps0 and
    # conductivity sigma. Gauss's law gives the flux of E out of the conductor holding Q as
    # Q/eps, so the leakage current is I = sigma Q/eps; V = I R, and C = Q/V = eps/(sigma R)
    # for ANY shape, because R and C share the same field pattern. R C = eps/sigma is the
    # medium's charge-relaxation time and needs no resistance: partial closure answers
    # tau_relax alone and still declines C_leak without R_leak.
    C, tau = S('C_leak'), S('tau_relax')
    return _subs_inputs(k, ('epsilon_0', 'epsilon_r', 'sigma_cond', 'R_leak'),
                        lambda e0, er, sig, R: [
                            sp.Eq(C, e0 * er / (sig * R)), sp.Eq(tau, e0 * er / sig)])


def _em019_verify(knowns, solved):
    # Independent route: a concrete geometry. Concentric spheres a < b in the medium have
    # R = (1/a - 1/b)/(4 pi sigma) and C = 4 pi eps/(1/a - 1/b). Choose a, b so their R is
    # the given R_leak (b = 2a, a = 1/(8 pi sigma R)), then compute C from the CAPACITOR
    # formula, and the relaxation time as R x C of a parallel-plate cell (1 m^2, 1 m).
    # A dielectric constant below 1 is outside the physics (no passive medium has it).
    e0, er, sig = knowns['epsilon_0'], knowns['epsilon_r'], knowns['sigma_cond']
    eps = e0 * er
    ok = er >= 1 and sig > 0
    msg = f"epsilon_r = {er:.6g}{'' if er >= 1 else ' < 1: not a physical dielectric'}"
    if sig > 0:
        A, d = 1.0, 1.0
        tau_plates = (d / (sig * A)) * (eps * A / d)
        msg += f"; parallel-plate cell R x C = {tau_plates:.6g} s"
        if 'tau_relax' in solved:
            ok = ok and abs(tau_plates - solved['tau_relax']) <= 1e-9 * abs(tau_plates)
            msg += f" vs card {solved['tau_relax']:.6g} s"
        if 'C_leak' in solved and knowns.get('R_leak', 0) > 0:
            a = 1 / (8 * math.pi * sig * knowns['R_leak'])
            b = 2 * a
            c_spheres = 4 * math.pi * eps / (1 / a - 1 / b)
            ok = ok and abs(c_spheres - solved['C_leak']) <= 1e-9 * abs(c_spheres)
            msg += (f"; concentric spheres a = {a:.4g} m, b = 2a with that R give "
                    f"C = {c_spheres:.6g} F vs card {solved['C_leak']:.6g} F")
    return ok, msg


EM019 = FormulaCard(
    id="EM-CAP-LEAKY-MEDIUM", name="Capacitance from resistance through a leaky dielectric",
    topic="E&M", subtopic="Electrostatics",
    applicability="Two conductors embedded in ONE uniform, linear, ohmic medium of dielectric "
                  "constant epsilon_r and conductivity sigma_cond that fills all the space "
                  "the field reaches; R_leak is the resistance between them through that "
                  "medium. Then C_leak = epsilon_r eps0 / (sigma_cond R_leak) for any shape, "
                  "and R C = eps/sigma is the medium's charge-relaxation time tau_relax. Not "
                  "for layered or partly filled media, or a capacitor with a separate "
                  "resistor in a circuit (that is the RC card).",
    required_knowns=['epsilon_0', 'epsilon_r', 'sigma_cond', 'R_leak'],
    solves_for=['C_leak', 'tau_relax'],
    build_equations=_em019_eqs,
    output_units={'C_leak': 'F', 'tau_relax': 's'},
    pitfalls="Using resistivity for conductivity (rho = 1/sigma); dropping eps0 when the "
             "medium is given as 'epsilon = 80 eps0' (epsilon_r is the 80).",
    must_be_positive=['C_leak', 'tau_relax'],
    verify_fn=_em019_verify,
)

# DEV-split cards, fourth pass (the rows left "not built" in eval/dev_gap_analysis.md).
# Same rules: new output names, equations in symbols with inputs substituted last, an
# independent verify route. Where a division by zero is possible (no flux change, a load of
# -Z0) the equation is written in product form, so those inputs have no solution and the
# card declines instead of returning an infinity.

def _em020_eqs(k):
    # Ballistic galvanometer + search coil. While the coil turns, emf = -N dPhi/dt drives
    # i = emf / (R_winding + R_galv); the charge through the circuit is
    #   q = N |Phi_i - Phi_f| / R_total,  Phi = B A cos(theta),
    # theta the angle between the coil's NORMAL and the field. A quarter turn from normal
    # along the field (0 deg) to across it (90 deg) changes the flux by B A; a flip (0 ->
    # 180 deg) by 2 B A. Pulling the coil out of the field is the 0 -> 90 case.
    B, dpsi = S('B_search'), S('dPsi_link')
    names = ('q_ballistic', 'N_turns', 'A_coil', 'R_winding', 'R_galv',
             'theta_n_initial_deg', 'theta_n_final_deg')
    k = {n: k[n] for n in names}     # k may be the pipeline's symbol dict; copy by key
    for th in ('theta_n_initial_deg', 'theta_n_final_deg'):
        # A numeric angle becomes a float, so cos() is a float too: exact cos(37 pi/180)
        # sends the solver into algebraic-number factoring (see _sin_cos_deg).
        if isinstance(k[th], (int, float)) or (isinstance(k[th], sp.Basic) and k[th].is_number):
            k[th] = sp.Float(float(k[th]))
    return _subs_inputs(k, names, lambda q, N, A, Rw, Rg, ti, tf: [
        sp.Eq(q * (Rw + Rg), N * B * A * sp.Abs(sp.cos(sp.pi * ti / 180) - sp.cos(sp.pi * tf / 180))),
        sp.Eq(dpsi, q * (Rw + Rg))])


def _em020_verify(knowns, solved):
    # Independent route: integrate Faraday's law in time. Turn the coil at a steady rate
    # from theta_i to theta_f over 1 s; the emf is N B A sin(theta) dtheta/dt (radians),
    # the current emf / R_total; a midpoint sum of the current over the turn must give back
    # the charge the galvanometer read. Non-positive resistance, turns or area are flagged.
    q, N, A = knowns['q_ballistic'], knowns['N_turns'], knowns['A_coil']
    Rt = knowns['R_winding'] + knowns['R_galv']
    ti, tf = math.radians(knowns['theta_n_initial_deg']), math.radians(knowns['theta_n_final_deg'])
    B = solved['B_search']
    if not (Rt > 0 and N > 0 and A > 0 and q > 0):
        return False, (f"R_total = {Rt:.6g} ohm, N = {N}, A = {A:.6g} m^2, q = {q:.6g} C: "
                       f"all must be positive")
    steps, T = 4000, 1.0
    dt, omega = T / steps, (tf - ti) / T
    charge = 0.0
    for i in range(steps):
        th = ti + omega * (i + 0.5) * dt
        emf = N * B * A * math.sin(th) * omega
        charge += emf / Rt * dt
    psi = N * B * A * abs(math.cos(ti) - math.cos(tf))
    ok = (abs(abs(charge) - q) <= 1e-6 * q
          and abs(psi - solved['dPsi_link']) <= 1e-9 * max(abs(psi), 1e-300))
    return ok, (f"Faraday emf integrated over the turn with B = {B:.6g} T: |q| = {abs(charge):.6g} C "
                f"vs read {q:.6g} C; N B A |dcos| = {psi:.6g} Wb vs card {solved['dPsi_link']:.6g} Wb")


EM020 = FormulaCard(
    id="EM-IND-BALLISTIC-COIL", name="Field from a search coil and a ballistic galvanometer",
    topic="E&M", subtopic="Induction",
    applicability="A small search coil of N_turns turns and area A_coil, winding resistance "
                  "R_winding, in series with a ballistic galvanometer of resistance R_galv, is "
                  "turned QUICKLY in a uniform field B from one orientation to another; the "
                  "galvanometer reads the charge q_ballistic. theta_n_initial_deg and "
                  "theta_n_final_deg are the angles between the coil's NORMAL (axis) and the "
                  "field before and after (normal along the field = 0, coil plane along the "
                  "field = 90, flipped over = 180; pulled out of the field: 0 -> 90). Gives B "
                  "and the flux-linkage change N dPhi = q R_total.",
    required_knowns=['q_ballistic', 'N_turns', 'A_coil', 'R_winding', 'R_galv',
                     'theta_n_initial_deg', 'theta_n_final_deg'],
    solves_for=['B_search', 'dPsi_link'],
    build_equations=_em020_eqs,
    output_units={'B_search': 'T', 'dPsi_link': 'Wb'},
    pitfalls="Leaving out the galvanometer's own resistance (the charge depends on the TOTAL "
             "resistance); a flip changes the flux by 2 B A, not B A; reading 'parallel' for "
             "the coil's plane when the problem means its normal.",
    must_be_positive=['B_search', 'dPsi_link'],
    verify_fn=_em020_verify,
)


def _tline_terminal(Z0, gamma):
    # Incident wave of amplitude 1 V meets the termination: total voltage and current there.
    return 1 + gamma, (1 - gamma) / Z0


def _em021_eqs(k):
    # Lossless line of characteristic impedance Z0 ending in a resistive termination Z_term
    # (a load, or a generator's internal resistance at the input end). At the end V = V+ + V-
    # and I = (V+ - V-)/Z0 with V = Z_term I, so Gamma = V-/V+ = (Z_term - Z0)/(Z_term + Z0).
    # Product form: Z_term = -Z0 has no solution (declines) instead of dividing by zero.
    G = S('Gamma_refl')
    return _subs_inputs(k, ('Z0', 'Z_term'), lambda Z0, Z: [sp.Eq(G * (Z + Z0), Z - Z0)])


def _em021_verify(knowns, solved):
    # Independent routes. (1) The terminal itself: with incident 1 V, V = 1 + Gamma and
    # I = (1 - Gamma)/Z0 must satisfy Ohm's law V = Z_term I. (2) Energy: the power the
    # termination absorbs, I^2 Z_term, must be the incident minus the reflected power,
    # (1 - Gamma^2)/Z0. A non-positive Z0 or a negative (active) termination is flagged.
    Z0, Z, g = knowns['Z0'], knowns['Z_term'], solved['Gamma_refl']
    if not (Z0 > 0 and Z >= 0):
        return False, f"Z0 = {Z0:.6g} ohm must be > 0 and Z_term = {Z:.6g} ohm >= 0 (passive)"
    V, I = _tline_terminal(Z0, g)
    p_load, p_net = I**2 * Z, (1 - g**2) / Z0
    ok = (abs(V - Z * I) <= 1e-9 * max(1.0, abs(Z * I))
          and abs(p_load - p_net) <= 1e-9 * max(1.0 / Z0, abs(p_load)))
    return ok, (f"terminal: V = 1 + Gamma = {V:.6g} V, Z_term I = {Z * I:.6g} V; power into it "
                f"{p_load:.6g} W vs incident - reflected {p_net:.6g} W (per 1 V incident)")


EM021 = FormulaCard(
    id="EM-TLINE-REFLECTION", name="Voltage reflection coefficient at a line's termination (impedance)",
    topic="E&M", subtopic="Circuits",
    applicability="LOSSLESS line of characteristic impedance Z0 ending in a RESISTIVE "
                  "termination Z_term: a load at the far end, or, for the reflection at the "
                  "INPUT end, the generator's internal resistance (an ideal source or a short "
                  "is Z_term = 0). Gives the voltage reflection coefficient Gamma_refl = "
                  "(Z_term - Z0)/(Z_term + Z0), between -1 and 1. An OPEN end has no finite "
                  "Z_term: use the admittance card (Y_term = 0).",
    required_knowns=['Z0', 'Z_term'],
    solves_for=['Gamma_refl'],
    build_equations=_em021_eqs,
    output_units={'Gamma_refl': 'dimensionless'},
    pitfalls="Swapping the order (Z0 - Z_term gives the CURRENT reflection coefficient, the "
             "opposite sign); using the load at the far end when the question asks for the "
             "reflection at the input (that end sees the generator).",
    must_be_positive=[],   # signed: -1 for a short, 0 matched, +1 open
    verify_fn=_em021_verify,
)


def _em022_eqs(k):
    # Same physics in admittances, so an OPEN end (Y_term = 0) can be stated as a number:
    # I = Y_term V at the end gives Gamma = (1 - Y_term Z0)/(1 + Y_term Z0).
    G = S('Gamma_refl')
    return _subs_inputs(k, ('Z0', 'Y_term'), lambda Z0, Y: [sp.Eq(G * (1 + Y * Z0), 1 - Y * Z0)])


def _em022_verify(knowns, solved):
    # Same independent routes as the impedance card, written for an admittance: I = Y V at
    # the terminal, and the absorbed power V^2 Y equals incident minus reflected power.
    Z0, Y, g = knowns['Z0'], knowns['Y_term'], solved['Gamma_refl']
    if not (Z0 > 0 and Y >= 0):
        return False, f"Z0 = {Z0:.6g} ohm must be > 0 and Y_term = {Y:.6g} S >= 0 (passive)"
    V, I = _tline_terminal(Z0, g)
    p_load, p_net = V**2 * Y, (1 - g**2) / Z0
    ok = (abs(I - Y * V) <= 1e-9 * max(1.0 / Z0, abs(Y * V))
          and abs(p_load - p_net) <= 1e-9 * max(1.0 / Z0, abs(p_load)))
    return ok, (f"terminal: I = (1 - Gamma)/Z0 = {I:.6g} A, Y_term V = {Y * V:.6g} A; power into "
                f"it {p_load:.6g} W vs incident - reflected {p_net:.6g} W (per 1 V incident)")


EM022 = FormulaCard(
    id="EM-TLINE-REFLECTION-Y", name="Voltage reflection coefficient at a line's termination (admittance)",
    topic="E&M", subtopic="Circuits",
    applicability="LOSSLESS line of characteristic impedance Z0 ending in a resistive "
                  "termination given as a CONDUCTANCE Y_term = 1/R (an OPEN end is Y_term = 0). "
                  "Gives the voltage reflection coefficient Gamma_refl = (1 - Y_term Z0)/"
                  "(1 + Y_term Z0), +1 for an open end. For a short (infinite Y) use the "
                  "impedance card with Z_term = 0.",
    required_knowns=['Z0', 'Y_term'],
    solves_for=['Gamma_refl'],
    build_equations=_em022_eqs,
    output_units={'Gamma_refl': 'dimensionless'},
    pitfalls="Giving a resistance as Y_term (it is 1/R, in siemens); taking the open end's "
             "reflection as -1 (that is the short).",
    must_be_positive=[],
    verify_fn=_em022_verify,
)


def _em023_eqs(k):
    # Point charge q at height d above an infinite GROUNDED conducting plane. The image
    # charge -q at depth d reproduces the field above the plane; the plane carries
    # sigma(rho) = -q d / (2 pi (rho^2 + d^2)^(3/2)), so at the foot of the perpendicular
    # sigma = -q / (2 pi d^2), and in total it holds exactly -q (every field line from q
    # ends on the plane). The total needs no distance: partial closure answers it alone.
    # Product form for sigma, so d_plane = 0 has no solution (declines) instead of infinity.
    Qi, sig = S('Q_induced_plane'), S('sigma_foot_plane')
    return _subs_inputs(k, ('q_near_plane', 'd_plane'), lambda q, d: [
        sp.Eq(Qi, -q), sp.Eq(2 * sp.pi * d**2 * sig, -q)])


def _em023_verify(knowns, solved):
    # Independent route: Coulomb's law and Gauss at the surface. The fields of q and of its
    # image give E_z just above the plane; sigma = eps0 E_z there, and integrating sigma over
    # the whole plane (2 pi rho d rho, numerical quadrature) must give the card's total and,
    # at rho = 0, its foot value. A non-positive distance is flagged.
    from scipy import constants as _c
    from scipy.integrate import quad
    q, d = knowns['q_near_plane'], knowns['d_plane']
    if not d > 0:
        return False, f"distance to the plane d_plane = {d:.6g} m must be > 0"
    eps0, ke = _c.epsilon_0, 1 / (4 * math.pi * _c.epsilon_0)

    def sigma(rho):
        r3 = (rho**2 + d**2) ** 1.5
        ez = -ke * q * d / r3 + ke * (-q) * d / r3      # real charge above, image below
        return eps0 * ez

    # rho = d u/(1 - u) maps the infinite plane onto u in [0, 1): quad's own infinite-range
    # rule was measured 2e-5 off here, the mapped integral is good to ~1e-12.
    def integrand(u):
        rho = d * u / (1 - u)
        return sigma(rho) * 2 * math.pi * rho * d / (1 - u)**2

    total, _ = quad(integrand, 0, 1, epsabs=0, epsrel=1e-12, limit=200)
    ok = abs(total - solved['Q_induced_plane']) <= 1e-7 * max(abs(q), 1e-300)
    msg = f"Coulomb field of q and image, eps0 E_z integrated over the plane = {total:.6g} C"
    if 'sigma_foot_plane' in solved:
        s0 = sigma(0.0)
        ok = ok and abs(s0 - solved['sigma_foot_plane']) <= 1e-9 * max(abs(s0), 1e-300)
        msg += f"; at the foot eps0 E_z = {s0:.6g} C/m^2 vs card {solved['sigma_foot_plane']:.6g}"
    return ok, msg + f" vs card {solved['Q_induced_plane']:.6g} C"


EM023 = FormulaCard(
    id="EM-ELEC-IMAGE-PLANE-INDUCED", name="Charge induced on a grounded plane by a point charge",
    topic="E&M", subtopic="Electrostatics",
    applicability="Point charge q_near_plane (SIGNED) at distance d_plane from an INFINITE "
                  "GROUNDED conducting plane. Gives the TOTAL charge induced on the plane "
                  "(always -q, whatever the distance) and the induced surface charge density "
                  "at the point of the plane nearest the charge, -q/(2 pi d^2). Not for an "
                  "isolated (ungrounded) or finite plate, or a sphere.",
    required_knowns=['q_near_plane', 'd_plane'],
    solves_for=['Q_induced_plane', 'sigma_foot_plane'],
    build_equations=_em023_eqs,
    output_units={'Q_induced_plane': 'C', 'sigma_foot_plane': 'C/m^2'},
    pitfalls="Dropping the sign (the induced charge is OPPOSITE to q); thinking the total "
             "depends on the distance (only its spread does).",
    must_be_positive=[],   # signed outputs
    verify_fn=_em023_verify,
)


def _em024_eqs(k):
    # Small coil (N_inner turns, radius r_inner) at the CENTRE of a coaxial solenoid
    # (N_outer turns over length l_outer, radius r_outer). The on-axis field at the centre
    # of a finite solenoid is B = mu0 (N_outer/l_outer) I (l/2)/sqrt((l/2)^2 + r^2)
    #   = mu0 N_outer I / sqrt(l_outer^2 + 4 r_outer^2),
    # taken as uniform over the small coil, so M = N_inner B pi r_inner^2 / I. It becomes
    # the long-solenoid mu0 N1 N2 pi r2^2 / l1 only when l_outer >> r_outer.
    M = S('M_coax')
    return _subs_inputs(k, ('mu_0', 'N_outer', 'l_outer', 'r_outer', 'N_inner', 'r_inner'),
                        lambda mu0, N1, l1, r1, N2, r2: [
                            sp.Eq(M, mu0 * N1 * N2 * sp.pi * r2**2 / sp.sqrt(l1**2 + 4 * r1**2))])


def _neumann_loops(mu0, a, b, z):
    # Mutual inductance of two coaxial circular loops (radii a, b, axial offset z),
    # Neumann's formula in complete elliptic integrals (scipy's parameter m = k^2).
    from scipy.special import ellipe, ellipk
    m = 4 * a * b / ((a + b)**2 + z**2)
    kk = math.sqrt(m)
    return mu0 * math.sqrt(a * b) * ((2 / kk - kk) * ellipk(m) - 2 / kk * ellipe(m))


def _em024_verify(knowns, solved):
    # Independent route: no centre-field formula at all. Treat the solenoid as a current
    # sheet of N_outer/l_outer turns per metre and add up Neumann's loop-to-loop mutual
    # inductance between each slice of it and the small coil (numerical quadrature). That
    # also tests the card's own approximation (field uniform over the small coil): if the
    # two differ by more than 1%, the small coil is too big for this card and it is flagged.
    from scipy.integrate import quad
    mu0, N1, l1, r1, N2, r2 = (knowns['mu_0'], knowns['N_outer'], knowns['l_outer'],
                               knowns['r_outer'], knowns['N_inner'], knowns['r_inner'])
    if not (0 < r2 < r1 and l1 > 0 and N1 > 0 and N2 > 0):
        return False, (f"the small coil must fit inside: 0 < r_inner ({r2:.6g} m) < r_outer "
                       f"({r1:.6g} m), with positive length and turns")
    per_m, _ = quad(lambda z: _neumann_loops(mu0, r1, r2, z), -l1 / 2, l1 / 2,
                    epsabs=0, epsrel=1e-10, limit=200)
    m_exact = N2 * (N1 / l1) * per_m
    rel = abs(m_exact - solved['M_coax']) / m_exact
    ok = rel <= 1e-2
    return ok, (f"Neumann loop-by-loop sum over the solenoid gives M = {m_exact:.6g} H vs card "
                f"{solved['M_coax']:.6g} H ({rel:.2%} apart; over 1% means the inner coil is "
                f"too large for a uniform-field card)")


EM024 = FormulaCard(
    id="EM-IND-COAXIAL-MUTUAL", name="Mutual inductance of a small coil at the centre of a solenoid",
    topic="E&M", subtopic="Induction",
    applicability="Small coil (N_inner turns, radius r_inner) placed coaxially at the CENTRE of "
                  "a uniformly wound solenoid (N_outer turns, length l_outer, radius r_outer) "
                  "of ANY length: uses the finite solenoid's centre field mu0 N_outer I / "
                  "sqrt(l_outer^2 + 4 r_outer^2), taken as uniform over the small coil (its "
                  "size much less than the solenoid's). Not for a coil off-centre, beside, or "
                  "outside the solenoid.",
    required_knowns=['mu_0', 'N_outer', 'l_outer', 'r_outer', 'N_inner', 'r_inner'],
    solves_for=['M_coax'],
    build_equations=_em024_eqs,
    output_units={'M_coax': 'H'},
    pitfalls="Using the long-solenoid field mu0 n I when the solenoid is NOT long (length "
             "comparable to its radius): at l = r the centre field is only 0.45 of it. "
             "Using the outer coil's area instead of the inner coil's.",
    must_be_positive=['M_coax'],
    verify_fn=_em024_verify,
)

EM_CARDS = [EM001, EM002, EM003, EM004, EM005, EM006, EM007, EM008, EM009,
            EM010, EM011, EM012, EM013, EM014, EM015, EM016, EM017, EM018,
            EM019, EM020, EM021, EM022, EM023, EM024]

WAVE_CARDS = []


# ---------------------------------------------------------------- Vibrations & Waves
# Added after measuring the benchmark: Vibrations and Waves is 179 UGPhysics problems,
# 76 of them numerically scorable, and the KB had ZERO cards for it -- the single
# largest measured gap. SHM was locked into scope on Aug 3 and never built.
#
# NAMING: `k` is already spring constant and `A` is already loop area elsewhere in this
# KB, so wave number and amplitude take distinct names (k_wave, A_amp) rather than
# overloading symbols that the collision audit would then flag. Deliberate, not stylistic.

def _wave001_eqs(k):
    f, lam = k['f'], k['lambda_']
    v = S('v')
    return [sp.Eq(v, f * lam)]


WAVE001 = FormulaCard(
    id="WAVE-BASIC-RELATION", name="Wave relation v = f*lambda",
    topic="Mechanics", subtopic="Vibrations and Waves",
    applicability="Any periodic travelling wave in a non-dispersive medium.",
    required_knowns=['f', 'lambda_'], solves_for=['v'],
    build_equations=_wave001_eqs,
    output_units={'v': 'm/s'},
    pitfalls="Mixing units -- wavelength in cm with speed in m/s is the usual slip.",
    must_be_positive=['v'],
)


def _wave002_eqs(k):
    kw, om = k['k_wave'], k['omega']
    lam, f, v, T = S('lambda_'), S('f'), S('v'), S('T_period')
    return [sp.Eq(lam, 2 * sp.pi / kw), sp.Eq(f, om / (2 * sp.pi)),
            sp.Eq(v, om / kw), sp.Eq(T, 2 * sp.pi / om)]


def _wave002_verify(knowns, solved):
    check = solved['f'] * solved['lambda_']
    ok = abs(check - solved['v']) < 1e-6 * max(1.0, abs(solved['v']))
    return ok, f"cross-check f*lambda = {check:.6g} vs v = {solved['v']:.6g}"


WAVE002 = FormulaCard(
    id="WAVE-FROM-EQUATION", name="Wave properties from y = A sin(k_wave*x - omega*t)",
    topic="Mechanics", subtopic="Vibrations and Waves",
    applicability="Wave written in the form y = A sin(k_wave*x - omega*t); k_wave and omega "
                  "read straight off the equation. Watch stated units (cm vs m).",
    required_knowns=['k_wave', 'omega'], solves_for=['lambda_', 'f', 'v', 'T_period'],
    build_equations=_wave002_eqs,
    output_units={'lambda_': 'm', 'f': 'Hz', 'v': 'm/s', 'T_period': 's'},
    pitfalls="Reading the coefficient of x as the wavelength -- it is the wave NUMBER; "
             "wavelength is 2*pi divided by it.",
    must_be_positive=['lambda_', 'f', 'v', 'T_period'],
    verify_fn=_wave002_verify,
)


def _wave003_eqs(k):
    m, ksp = k['m'], k['k']
    T, om, f = S('T_period'), S('omega'), S('f')
    return [sp.Eq(om, sp.sqrt(ksp / m)), sp.Eq(T, 2 * sp.pi / om), sp.Eq(f, 1 / T)]


def _wave003_verify(knowns, solved):
    T_check = float(2 * sp.pi * sp.sqrt(sp.Rational(1, 1) * knowns['m'] / knowns['k']))
    ok = abs(T_check - solved['T_period']) < 1e-6 * max(1.0, abs(T_check))
    return ok, f"period re-derived as 2*pi*sqrt(m/k) = {T_check:.6g} s vs {solved['T_period']:.6g} s"


WAVE003 = FormulaCard(
    id="SHM-SPRING-PERIOD", name="Simple harmonic motion: mass on a spring",
    topic="Mechanics", subtopic="Vibrations and Waves",
    applicability="Ideal spring, no damping, mass oscillating freely.",
    required_knowns=['m', 'k'], solves_for=['omega', 'T_period', 'f'],
    build_equations=_wave003_eqs,
    output_units={'omega': 'rad/s', 'T_period': 's', 'f': 'Hz'},
    pitfalls="Period does NOT depend on amplitude -- a frequent wrong instinct.",
    must_be_positive=['omega', 'T_period', 'f'],
    verify_fn=_wave003_verify,
)


def _wave004_eqs(k):
    a, b = k['coef_sin'], k['coef_cos']
    A = S('A_amp')
    return [sp.Eq(A, sp.sqrt(a**2 + b**2))]


WAVE004 = FormulaCard(
    id="SHM-AMPLITUDE-COMBINE", name="Amplitude of a*sin(wt) + b*cos(wt)",
    topic="Mechanics", subtopic="Vibrations and Waves",
    applicability="Two SHM terms of the SAME angular frequency, one sine one cosine.",
    required_knowns=['coef_sin', 'coef_cos'], solves_for=['A_amp'],
    build_equations=_wave004_eqs,
    output_units={'A_amp': 'm'},
    pitfalls="Adding the coefficients directly. They are 90 degrees out of phase, so "
             "they combine in quadrature, not linearly.",
    must_be_positive=['A_amp'],
)


def _wave005_eqs(k):
    m, ksp = k['m'], k['k']
    c = S('c_damp')
    return [sp.Eq(c, 2 * sp.sqrt(m * ksp))]


WAVE005 = FormulaCard(
    id="SHM-CRITICAL-DAMPING", name="Critical damping coefficient",
    topic="Mechanics", subtopic="Vibrations and Waves",
    applicability="Critically damped condition specifically -- the boundary case between "
                  "underdamped oscillation and overdamped creep.",
    required_knowns=['m', 'k'], solves_for=['c_damp'],
    build_equations=_wave005_eqs,
    output_units={'c_damp': 'kg/s'},
    pitfalls="Confusing critical damping with the damped frequency; at critical damping "
             "the system does not oscillate at all.",
    must_be_positive=['c_damp'],
)


def _wave006_eqs(k):
    f_src, v_snd = k['f_source'], k['v_sound']
    v_o, v_s = k['v_observer'], k['v_source']
    f_obs = S('f_observed')
    return [sp.Eq(f_obs, f_src * (v_snd + v_o) / (v_snd - v_s))]


WAVE006 = FormulaCard(
    id="WAVE-DOPPLER", name="Doppler effect (source and observer along the line of sight)",
    topic="Mechanics", subtopic="Vibrations and Waves",
    applicability="Motion along the line joining source and observer. Sign convention: "
                  "v_observer positive TOWARD the source, v_source positive TOWARD the "
                  "observer. Set either to 0 when stationary.",
    required_knowns=['f_source', 'v_sound', 'v_observer', 'v_source'],
    solves_for=['f_observed'],
    build_equations=_wave006_eqs,
    output_units={'f_observed': 'Hz'},
    pitfalls="Sign convention is the whole problem here. Approaching raises the pitch, "
             "receding lowers it -- check the answer against that before trusting it.",
    must_be_positive=['f_observed'],
)


def _wave007_eqs(k):
    v, L, n = k['v'], k['L'], k['n_harmonic']
    f = S('f')
    return [sp.Eq(f, n * v / (2 * L))]


WAVE007 = FormulaCard(
    id="WAVE-PIPE-OPEN", name="Standing wave in an open pipe (both ends open)",
    topic="Mechanics", subtopic="Vibrations and Waves",
    applicability="Pipe open at BOTH ends. n = 1 is the fundamental; all harmonics present.",
    required_knowns=['v', 'L', 'n_harmonic'], solves_for=['f'],
    build_equations=_wave007_eqs,
    output_units={'f': 'Hz'},
    pitfalls="Using this for a closed pipe. A closed pipe supports only ODD harmonics "
             "and its fundamental is v/(4L), not v/(2L).",
    must_be_positive=['f'],
)


def _wave008_eqs(k):
    v, L, n = k['v'], k['L'], k['n_harmonic']
    f = S('f')
    return [sp.Eq(f, n * v / (4 * L))]


WAVE008 = FormulaCard(
    id="WAVE-PIPE-CLOSED", name="Standing wave in a closed pipe (one end closed)",
    topic="Mechanics", subtopic="Vibrations and Waves",
    applicability="Pipe closed at ONE end. Only odd harmonics exist, so n must be odd "
                  "(1, 3, 5...); n=3 is the first overtone, not the second harmonic.",
    required_knowns=['v', 'L', 'n_harmonic'], solves_for=['f'],
    build_equations=_wave008_eqs,
    output_units={'f': 'Hz'},
    pitfalls="Treating n=2 as valid. A closed pipe has no even harmonics, so 'second "
             "overtone' means n=5 here, not n=3.",
    must_be_positive=['f'],
)


def _wave009_eqs(k):
    G_mass, R_body, G_const = k['M'], k['R'], k['G']
    v_esc = S('v_escape')
    return [sp.Eq(v_esc, sp.sqrt(2 * G_const * G_mass / R_body))]


def _wave009_verify(knowns, solved):
    import math
    v_orbit = math.sqrt(knowns['G'] * knowns['M'] / knowns['R'])
    ratio = solved['v_escape'] / v_orbit
    ok = abs(ratio - math.sqrt(2)) < 1e-6
    return ok, f"escape/orbital ratio = {ratio:.6f}, must equal sqrt(2) = 1.414214"


WAVE009 = FormulaCard(
    id="MECH-GRAV-ESCAPE", name="Escape velocity from a body's surface",
    topic="Mechanics", subtopic="Gravitation",
    applicability="Escape from the SURFACE, so R is the body's radius. Ignores atmosphere "
                  "and the body's rotation.",
    required_knowns=['G', 'M', 'R'], solves_for=['v_escape'],
    build_equations=_wave009_eqs,
    output_units={'v_escape': 'm/s'},
    pitfalls="Confusing escape velocity with orbital velocity -- escape is larger by "
             "exactly a factor of sqrt(2).",
    must_be_positive=['v_escape'],
    verify_fn=_wave009_verify,
)

def _wave010_eqs(k):
    # OpenStax University Physics Vol. 1, eqs. 16.15 and 16.16: lambda_n = 2L/n, f_n = n v/(2L).
    L, n, f = k['L_string'], k['n_harmonic'], k['f']
    lam, v = S('lambda_'), S('v')
    return [sp.Eq(lam, 2 * L / n), sp.Eq(v, f * lam)]


def _wave010_verify(knowns, solved):
    # Independent route: run the harmonic the other way. With the solved speed, eq. 16.16
    # f_n = n v / (2L) must give back the frequency the problem stated.
    f_check = knowns['n_harmonic'] * solved['v'] / (2 * knowns['L_string'])
    ok = abs(f_check - knowns['f']) <= 1e-9 * max(1.0, abs(knowns['f']))
    return ok, f"f_n = n v/(2L) with the solved v gives {f_check:.6g} Hz vs stated {knowns['f']:.6g} Hz"


# Same math as the open pipe (WAVE-PIPE-OPEN), different object and direction: the pipe
# card takes v and returns f, this one takes f and returns v and lambda_. The length is
# `L_string`, not `L`, so a pipe problem's `L` can never reach this card (a closed pipe's
# wavelength is 4L/n, not 2L/n, and partial closure would otherwise answer it).
WAVE010 = FormulaCard(
    id="WAVE-STRING-FIXED", name="Standing wave on a string fixed at both ends",
    topic="Mechanics", subtopic="Vibrations and Waves",
    applicability="String held fixed at BOTH ends (violin, guitar, piano wire), vibrating in "
                  "its n-th harmonic; n = 1 is the fundamental. f is the frequency of THAT "
                  "harmonic. Gives the wave speed on the string and the wavelength.",
    required_knowns=['L_string', 'n_harmonic', 'f'], solves_for=['v', 'lambda_'],
    build_equations=_wave010_eqs,
    output_units={'v': 'm/s', 'lambda_': 'm'},
    pitfalls="Taking the wavelength as L. The fundamental is HALF a wavelength, so "
             "lambda_1 = 2L; v is the speed on the string, not the speed of sound in air.",
    must_be_positive=['v', 'lambda_'],
    verify_fn=_wave010_verify,
)


def _wave011_eqs(k):
    # Two Doppler steps in the WAVE-DOPPLER form f_obs = f (c + v_o)/(c - v_s), then the beat.
    # Geometry: ONE person holds the source and also listens. They move along the line
    # perpendicular to a stationary flat wall, at u = v_away_wall (positive AWAY from it).
    #   step 1  source (person) -> wall (stationary observer): v_s = -u, v_o = 0
    #   step 2  wall (stationary source, re-emits f_wall) -> person (observer): v_o = -u
    #   beat    the person hears the fork directly (no relative motion, f_source) and the echo
    # Each right-hand side is written in the knowns only: sympy cannot solve a system whose
    # Abs() wraps another unknown, so the chain is substituted by hand rather than solved.
    f, c, u = k['f_source'], k['v_sound'], k['v_away_wall']
    f_wall_expr = f * c / (c + u)
    f_echo_expr = f_wall_expr * (c - u) / c
    f_wall, f_echo, f_beat = S('f_wall'), S('f_echo'), S('f_beat')
    return [sp.Eq(f_wall, f_wall_expr),
            sp.Eq(f_echo, f_echo_expr),
            sp.Eq(f_beat, sp.Abs(f - f_echo_expr))]


def _wave011_verify(knowns, solved):
    # Independent route 1: each step through the existing WAVE-DOPPLER equation and its
    # own sign convention (v_observer positive toward the source, v_source positive toward
    # the observer), solved by sympy, not by this card's algebra.
    f, c, u = knowns['f_source'], knowns['v_sound'], knowns['v_away_wall']

    def doppler(**kw):
        return float(sp.solve(_wave006_eqs(kw), [S('f_observed')], dict=True)[0][S('f_observed')])

    f_wall = doppler(f_source=f, v_sound=c, v_observer=0, v_source=-u)
    f_echo = doppler(f_source=f_wall, v_sound=c, v_observer=-u, v_source=0)
    beat = abs(f - f_echo)
    # Independent route 2: the closed form f_beat = 2|u| f/(c + u).
    closed = 2 * abs(u) * f / (c + u)
    tol = 1e-9 * max(1.0, f)
    ok = (abs(f_wall - solved['f_wall']) <= tol and abs(f_echo - solved['f_echo']) <= tol
          and abs(beat - solved['f_beat']) <= tol and abs(closed - solved['f_beat']) <= tol)
    return ok, (f"WAVE-DOPPLER step by step: f_wall = {f_wall:.6g}, f_echo = {f_echo:.6g}, "
                f"beat = {beat:.6g} Hz; closed form 2|u|f/(c+u) = {closed:.6g} Hz; "
                f"card beat = {solved['f_beat']:.6g} Hz")


WAVE011 = FormulaCard(
    id="WAVE-ECHO-BEAT", name="Beats between a moving source and its echo from a wall",
    topic="Mechanics", subtopic="Vibrations and Waves",
    applicability="ONE person carries the source (e.g. a tuning fork) AND is the listener, "
                  "moving straight toward or away from a STATIONARY flat wall; still air. "
                  "v_away_wall is POSITIVE when moving AWAY from the wall, NEGATIVE toward "
                  "it. The listener hears the source directly (unshifted) and the echo; "
                  "f_beat is the difference. Not for a stationary listener, a moving wall, "
                  "or two separate sources.",
    required_knowns=['f_source', 'v_sound', 'v_away_wall'],
    solves_for=['f_wall', 'f_echo', 'f_beat'],
    build_equations=_wave011_eqs,
    output_units={'f_wall': 'Hz', 'f_echo': 'Hz', 'f_beat': 'Hz'},
    pitfalls="Shifting only once: the wall hears a shifted frequency AND the moving "
             "listener shifts the echo again. Moving away lowers both; moving toward "
             "raises both.",
    must_be_positive=['f_wall', 'f_echo'],
    verify_fn=_wave011_verify,
)

# DEV-split cards (2026-12-10); see eval/dev_gap_analysis.md.

def _wave012_eqs(k):
    # String fixed at both ends in its n-th harmonic: lambda_n = 2L/n, v = f lambda_n, and
    # the speed on a string under tension is v = sqrt(T/mu). So T = mu (2 L f / n)^2.
    # If the tension comes from a hanging weight over a pulley (Melde's set-up), T = m g.
    T, m = S('T_string'), S('m_hang')
    return _subs_inputs(k, ('L_string', 'n_harmonic', 'f', 'mu_linear', 'g'),
                        lambda L, n, f, mu, g: [sp.Eq(T, mu * (2 * L * f / n)**2),
                                                sp.Eq(m, T / g)])


def _wave012_verify(knowns, solved):
    # Independent route: run the string forwards. With the solved tension the wave speed is
    # sqrt(T/mu), and the n-th harmonic n v/(2L) must give back the stated frequency; the
    # hanging weight m g must give back that tension.
    L, n, f, mu, g = (knowns['L_string'], knowns['n_harmonic'], knowns['f'],
                      knowns['mu_linear'], knowns['g'])
    v = math.sqrt(solved['T_string'] / mu)
    f_back = n * v / (2 * L)
    T_back = solved['m_hang'] * g
    ok = (abs(f_back - f) <= 1e-9 * abs(f)
          and abs(T_back - solved['T_string']) <= 1e-9 * abs(solved['T_string']))
    return ok, (f"v = sqrt(T/mu) = {v:.6g} m/s gives f_n = n v/(2L) = {f_back:.6g} Hz vs "
                f"stated {f:.6g} Hz; m g = {T_back:.6g} N")


WAVE012 = FormulaCard(
    id="WAVE-STRING-TENSION", name="Tension (or hanging mass) for a string's standing wave",
    topic="Mechanics", subtopic="Vibrations and Waves",
    applicability="String held at BOTH ends (a node at each end, e.g. a tuning-fork end "
                  "treated as a node and a pulley), linear density mu_linear, vibrating in its "
                  "n-th harmonic at frequency f; n = number of loops (antinodes). Gives the "
                  "tension, and the hanging mass m_hang = T/g if a weight over a pulley "
                  "supplies it. Not for a string with a free end.",
    required_knowns=['L_string', 'n_harmonic', 'f', 'mu_linear', 'g'],
    solves_for=['T_string', 'm_hang'],
    build_equations=_wave012_eqs,
    output_units={'T_string': 'N', 'm_hang': 'kg'},
    pitfalls="Forgetting to square (T goes as v^2); taking lambda = L instead of 2L/n; "
             "linear density in g/cm or g/m not converted to kg/m.",
    must_be_positive=['T_string', 'm_hang'],
    verify_fn=_wave012_verify,
)


def _wave013_eqs(k):
    # Plane sinusoidal wave in a tube: intensity is average energy density times speed,
    # I = u_avg v; the energy density at a point swings between 0 and 2 u_avg (it goes as
    # sin^2). Energy in one wavelength of the tube: u_avg x cross-section x lambda.
    ua, um, El = S('u_avg'), S('u_max'), S('E_lambda')
    return _subs_inputs(k, ('I_wave', 'v_wave', 'f', 'd_tube'), lambda I, v, f, d: [
        sp.Eq(ua, I / v), sp.Eq(um, 2 * I / v),
        sp.Eq(El, (I / v) * sp.pi * d**2 / 4 * (v / f))])


def _wave013_verify(knowns, solved):
    # Independent routes. (1) Energy per wavelength as POWER x PERIOD: the power through
    # the tube is I x area, and one wavelength passes a point in one period 1/f.
    # (2) Average the profile u_max sin^2(kx) over one full period of sin^2 numerically
    # (midpoint sum); it must give u_avg.
    I, v, f, d = knowns['I_wave'], knowns['v_wave'], knowns['f'], knowns['d_tube']
    e_power = I * math.pi * d**2 / 4 / f
    n = 1000
    u_mean = sum(solved['u_max'] * math.sin(math.pi * (i + 0.5) / n) ** 2 for i in range(n)) / n
    tol = 1e-9
    ok = (abs(e_power - solved['E_lambda']) <= tol * abs(e_power)
          and abs(u_mean - solved['u_avg']) <= tol * abs(solved['u_avg']))
    return ok, (f"power x period = {e_power:.6g} J vs {solved['E_lambda']:.6g} J; mean of "
                f"u_max sin^2 over a wavelength = {u_mean:.6g} vs u_avg {solved['u_avg']:.6g} J/m^3")


WAVE013 = FormulaCard(
    id="WAVE-TUBE-ENERGY", name="Energy density of a sinusoidal wave in a tube",
    topic="Mechanics", subtopic="Vibrations and Waves",
    applicability="PLANE sinusoidal (e.g. sound) wave travelling along a tube of diameter "
                  "d_tube, with intensity I_wave (power per unit area), speed v_wave and "
                  "frequency f; no absorption. Gives the average and maximum energy density "
                  "and the energy in one wavelength of the tube (between two neighbouring "
                  "surfaces vibrating in phase). Not for a spreading spherical wave.",
    required_knowns=['I_wave', 'v_wave', 'f', 'd_tube'],
    solves_for=['u_avg', 'u_max', 'E_lambda'],
    build_equations=_wave013_eqs,
    output_units={'u_avg': 'J/m^3', 'u_max': 'J/m^3', 'E_lambda': 'J'},
    pitfalls="Reporting the maximum energy density as the average (they differ by 2); using "
             "the diameter as the radius in the cross-section.",
    must_be_positive=['u_avg', 'u_max', 'E_lambda'],
    verify_fn=_wave013_verify,
)


def _wave014_eqs(k):
    # Weakly damped oscillator: stored energy decays as E = E0 exp(-omega t / Q), with
    # omega = 2 pi f. So Q = 2 pi f t / ln(E0/E) = -2 pi f t / ln(energy_fraction).
    Qf = S('Q_factor')
    return _subs_inputs(k, ('f', 't_decay', 'energy_fraction'), lambda f, t, frac: [
        sp.Eq(Qf, -2 * sp.pi * f * t / sp.log(frac))])


def _wave014_verify(knowns, solved):
    # Independent route through the AMPLITUDE, the quantity a damped-oscillator solution
    # gives directly: the envelope falls as exp(-omega t / (2Q)), and energy goes as
    # amplitude squared, so (A/A0)^2 must equal the stated energy fraction. This catches the
    # classic factor-of-2 slip between amplitude and energy decay.
    f, t, frac = knowns['f'], knowns['t_decay'], knowns['energy_fraction']
    amp = math.exp(-2 * math.pi * f * t / (2 * solved['Q_factor']))
    ok = abs(amp**2 - frac) <= 1e-9 * max(frac, 1e-300)
    return ok, f"envelope (A/A0)^2 after t = {amp**2:.9g} vs stated energy fraction {frac:.9g}"


WAVE014 = FormulaCard(
    id="SHM-Q-ENERGY-DECAY", name="Quality factor from the decay of stored energy",
    topic="Mechanics", subtopic="Vibrations and Waves",
    applicability="Weakly damped free oscillator (string, tuning fork, LC circuit) ringing at "
                  "frequency f; after time t_decay its stored energy is energy_fraction of "
                  "the start (0 < fraction < 1; 'halves' = 0.5). Uses E = E0 exp(-2 pi f t / Q). "
                  "If the AMPLITUDE fraction is given instead, square it first.",
    required_knowns=['f', 't_decay', 'energy_fraction'],
    solves_for=['Q_factor'],
    build_equations=_wave014_eqs,
    output_units={'Q_factor': 'dimensionless'},
    pitfalls="Treating an amplitude ratio as an energy ratio (energy goes as amplitude "
             "squared); using f instead of omega = 2 pi f.",
    must_be_positive=['Q_factor'],
    verify_fn=_wave014_verify,
)

# DEV-split cards, second pass (2026-12-10); see eval/dev_gap_analysis.md.
# The pipe-LENGTH cards are the existing pipe cards solved the other way. They return
# L_pipe_open / L_pipe_closed, not `L`, so the existing v, L, n -> f problem (and its
# open/closed arbitration) never retrieves them, and they never share an output.

def _pipe_forward_f(eqs_fn, v, L, n):
    # Run an existing pipe card forwards (sympy-solved, not this card's algebra).
    return float(sp.solve(eqs_fn({'v': v, 'L': L, 'n_harmonic': n}), [S('f')], dict=True)[0][S('f')])


def _wave015_eqs(k):
    # Open pipe (both ends open): f_n = n v / (2L), any n >= 1  ->  L = n v / (2 f).
    L = S('L_pipe_open')
    return _subs_inputs(k, ('v_sound', 'f', 'n_harmonic'), lambda v, f, n: [
        sp.Eq(L, n * v / (2 * f))])


def _wave015_verify(knowns, solved):
    # Independent route: the existing WAVE-PIPE-OPEN equation, run forwards with the solved
    # length, must give back the stated frequency.
    v, f, n = knowns['v_sound'], knowns['f'], knowns['n_harmonic']
    f_back = _pipe_forward_f(_wave007_eqs, v, solved['L_pipe_open'], n)
    ok = abs(f_back - f) <= 1e-9 * abs(f) and float(n) >= 1 and float(n) == int(n)
    return ok, (f"WAVE-PIPE-OPEN forwards with L = {solved['L_pipe_open']:.6g} m, n = {n}: "
                f"f = {f_back:.6g} Hz vs stated {f:.6g} Hz")


WAVE015 = FormulaCard(
    id="WAVE-PIPE-OPEN-LENGTH", name="Length of an open pipe from one of its resonances",
    topic="Mechanics", subtopic="Vibrations and Waves",
    applicability="Pipe open at BOTH ends; f is the frequency of its n-th harmonic (n = 1 the "
                  "fundamental, n = 2 the first overtone, ...); v_sound the speed of sound in "
                  "the air inside. Gives the pipe's length. End corrections ignored.",
    required_knowns=['v_sound', 'f', 'n_harmonic'],
    solves_for=['L_pipe_open'],
    build_equations=_wave015_eqs,
    output_units={'L_pipe_open': 'm'},
    pitfalls="Using the closed-pipe form v/(4f); numbering overtones as harmonics (the "
             "second overtone of an open pipe is n = 3).",
    must_be_positive=['L_pipe_open'],
    verify_fn=_wave015_verify,
)


def _wave016_eqs(k):
    # Closed pipe (one end closed): f_n = n v / (4L), n odd  ->  L = n v / (4 f).
    L = S('L_pipe_closed')
    return _subs_inputs(k, ('v_sound', 'f', 'n_harmonic'), lambda v, f, n: [
        sp.Eq(L, n * v / (4 * f))])


def _wave016_verify(knowns, solved):
    # Independent route: the existing WAVE-PIPE-CLOSED equation run forwards. An EVEN n is
    # flagged: a closed pipe has no even harmonics, so the parse misnumbered an overtone.
    v, f, n = knowns['v_sound'], knowns['f'], knowns['n_harmonic']
    f_back = _pipe_forward_f(_wave008_eqs, v, solved['L_pipe_closed'], n)
    odd = float(n) == int(n) and int(n) % 2 == 1
    ok = abs(f_back - f) <= 1e-9 * abs(f) and odd
    return ok, (f"WAVE-PIPE-CLOSED forwards with L = {solved['L_pipe_closed']:.6g} m, n = {n}: "
                f"f = {f_back:.6g} Hz vs stated {f:.6g} Hz"
                + ("" if odd else "; n is not odd, and a closed pipe has only odd harmonics"))


WAVE016 = FormulaCard(
    id="WAVE-PIPE-CLOSED-LENGTH", name="Length of a closed pipe from one of its resonances",
    topic="Mechanics", subtopic="Vibrations and Waves",
    applicability="Pipe closed at ONE end; f is the frequency of its n-th harmonic, n ODD "
                  "(1 the fundamental, 3 the first overtone, 5 the second overtone); v_sound "
                  "the speed of sound in the air inside. Gives the pipe's length. End "
                  "corrections ignored.",
    required_knowns=['v_sound', 'f', 'n_harmonic'],
    solves_for=['L_pipe_closed'],
    build_equations=_wave016_eqs,
    output_units={'L_pipe_closed': 'm'},
    pitfalls="Taking the second overtone as n = 3 (it is n = 5: closed pipes skip the even "
             "harmonics); using the open-pipe form v/(2f).",
    must_be_positive=['L_pipe_closed'],
    verify_fn=_wave016_verify,
)


def _doppler_f_observed(f, c, v_o, v_s):
    # The existing WAVE-DOPPLER equation, sympy-solved, with its own sign convention.
    kw = {'f_source': f, 'v_sound': c, 'v_observer': v_o, 'v_source': v_s}
    return float(sp.solve(_wave006_eqs(kw), [S('f_observed')], dict=True)[0][S('f_observed')])


def _wave017_eqs(k):
    # A source passes a STATIONARY listener at constant speed u, still air. Approaching:
    # f_a = f c/(c - u); receding: f_r = f c/(c + u). Eliminating f:
    #   u = c (f_a - f_r)/(f_a + f_r),  and  f = 2 f_a f_r/(f_a + f_r)  (no c needed).
    u, f = S('v_passby'), S('f_source')
    return _subs_inputs(k, ('f_approach', 'f_recede', 'v_sound'), lambda fa, fr, c: [
        sp.Eq(u, c * (fa - fr) / (fa + fr)),
        sp.Eq(f, 2 * fa * fr / (fa + fr))])


def _wave017_verify(knowns, solved):
    # Independent route: put the solved speed and source frequency back through WAVE-DOPPLER
    # (source moving toward, then away from, a stationary observer); both heard pitches must
    # come back. A speed at or above the speed of sound is flagged (no Doppler formula).
    fa, fr, c = knowns['f_approach'], knowns['f_recede'], knowns['v_sound']
    u, f = solved['v_passby'], solved['f_source']
    if not abs(u) < c:
        return False, f"source speed {u:.6g} m/s is not below the speed of sound {c:.6g} m/s"
    fa_back = _doppler_f_observed(f, c, 0, u)
    fr_back = _doppler_f_observed(f, c, 0, -u)
    ok = abs(fa_back - fa) <= 1e-9 * abs(fa) and abs(fr_back - fr) <= 1e-9 * abs(fr)
    return ok, (f"WAVE-DOPPLER with f = {f:.6g} Hz, u = {u:.6g} m/s: approaching {fa_back:.6g} "
                f"Hz (stated {fa:.6g}), receding {fr_back:.6g} Hz (stated {fr:.6g})")


WAVE017 = FormulaCard(
    id="WAVE-DOPPLER-PASSBY", name="Source speed from the pitch heard approaching and receding",
    topic="Mechanics", subtopic="Vibrations and Waves",
    applicability="A sound source (train whistle, car horn) moves at constant speed along a "
                  "straight line past a STATIONARY listener, in still air; f_approach is the "
                  "pitch heard while it comes straight toward the listener, f_recede while it "
                  "goes straight away (well before and well after passing). Gives the "
                  "source's speed and the frequency it emits. Not for a moving listener, "
                  "wind, or a pitch heard at an angle to the motion.",
    required_knowns=['f_approach', 'f_recede', 'v_sound'],
    solves_for=['v_passby', 'f_source'],
    build_equations=_wave017_eqs,
    output_units={'v_passby': 'm/s', 'f_source': 'Hz'},
    pitfalls="Swapping the two pitches (the approaching pitch is the HIGHER one); taking the "
             "emitted frequency as the plain average of the two (it is their harmonic mean).",
    must_be_positive=['v_passby', 'f_source'],
    verify_fn=_wave017_verify,
)


def _wave018_eqs(k):
    # WAVE-DOPPLER, f_obs = f (c + v_o)/(c - v_s), solved for the source's line-of-sight
    # velocity: v_s = c - f (c + v_o)/f_obs, POSITIVE toward the observer (same convention).
    # Written in the knowns only (as WAVE-ECHO-BEAT does), so Abs() wraps no unknown.
    vs, vs_abs = S('v_source'), S('v_source_abs')
    return _subs_inputs(k, ('f_source', 'f_observed', 'v_sound', 'v_observer'),
                        lambda f, fo, c, vo: [
                            sp.Eq(vs, c - f * (c + vo) / fo),
                            sp.Eq(vs_abs, sp.Abs(c - f * (c + vo) / fo))])


def _wave018_verify(knowns, solved):
    # Independent route: WAVE-DOPPLER forwards with the solved source velocity must give back
    # the heard frequency. A source at or above the speed of sound is flagged.
    f, fo, c, vo = knowns['f_source'], knowns['f_observed'], knowns['v_sound'], knowns['v_observer']
    vs = solved['v_source']
    if not abs(vs) < c:
        return False, f"source speed {vs:.6g} m/s is not below the speed of sound {c:.6g} m/s"
    fo_back = _doppler_f_observed(f, c, vo, vs)
    ok = (abs(fo_back - fo) <= 1e-9 * abs(fo)
          and abs(abs(vs) - solved['v_source_abs']) <= 1e-9 * max(1.0, abs(vs)))
    return ok, (f"WAVE-DOPPLER with v_source = {vs:.6g} m/s gives {fo_back:.6g} Hz vs heard "
                f"{fo:.6g} Hz")


WAVE018 = FormulaCard(
    id="WAVE-DOPPLER-SOURCE-SPEED", name="Source velocity along the line of sight from a heard pitch",
    topic="Mechanics", subtopic="Vibrations and Waves",
    applicability="Same set-up and sign convention as WAVE-DOPPLER, solved for the SOURCE: "
                  "the listener hears f_observed from a source emitting f_source; v_observer "
                  "is the listener's speed along the line of sight, POSITIVE toward the source "
                  "(0 if standing still). v_source is the source's velocity component ALONG "
                  "the line of sight, POSITIVE toward the listener (negative = receding); "
                  "v_source_abs is its size. Still air, speeds below the speed of sound.",
    required_knowns=['f_source', 'f_observed', 'v_sound', 'v_observer'],
    solves_for=['v_source', 'v_source_abs'],
    build_equations=_wave018_eqs,
    output_units={'v_source': 'm/s', 'v_source_abs': 'm/s'},
    pitfalls="A LOWER heard pitch means the source is receding (v_source < 0). For a source "
             "moving at an angle, this is only the component along the line of sight, not "
             "its full speed.",
    must_be_positive=[],   # v_source is signed; v_source_abs may be exactly 0 (no shift)
    verify_fn=_wave018_verify,
)


def _wave019_eqs(k):
    # Isotropic point source of average power P, no absorption: the power crosses every
    # sphere around it, so the intensity at r is I = P / (4 pi r^2), and I = u_avg v for a
    # travelling wave. Hence r = sqrt(P / (4 pi u_avg v)).
    r = S('r_source')
    return _subs_inputs(k, ('P_source', 'u_avg', 'v_wave'), lambda P, u, v: [
        sp.Eq(r, sp.sqrt(P / (4 * sp.pi * u * v)))])


def _wave019_verify(knowns, solved):
    # Independent route: energy bookkeeping in a thin shell. In a time dt the source emits
    # P dt; that energy fills a shell of radius r and thickness v dt, holding
    # u_avg x 4 pi r^2 x v dt. The two must agree at the solved radius.
    P, u, v = knowns['P_source'], knowns['u_avg'], knowns['v_wave']
    r, dt = solved['r_source'], 1e-3
    in_shell = u * 4 * math.pi * r**2 * v * dt
    ok = abs(in_shell - P * dt) <= 1e-9 * abs(P * dt)
    return ok, (f"energy in a shell of thickness v*dt at r = {r:.6g} m: {in_shell:.6g} J vs "
                f"emitted P*dt = {P * dt:.6g} J")


WAVE019 = FormulaCard(
    id="WAVE-POINT-SOURCE-DISTANCE", name="Distance from an isotropic source from the energy density",
    topic="Mechanics", subtopic="Vibrations and Waves",
    applicability="Point source radiating average power P_source EQUALLY in all directions "
                  "(spherical waves: sound or electromagnetic), no absorption or reflection; "
                  "u_avg is the measured AVERAGE energy density at some point and v_wave the "
                  "wave speed. Gives the distance r_source from the source to that point. "
                  "Not for a beam, a plane wave, or a source over a reflecting ground.",
    required_knowns=['P_source', 'u_avg', 'v_wave'],
    solves_for=['r_source'],
    build_equations=_wave019_eqs,
    output_units={'r_source': 'm'},
    pitfalls="Using the maximum (peak) energy density instead of the average; forgetting the "
             "4 pi (a sphere, not a unit area).",
    must_be_positive=['r_source'],
    verify_fn=_wave019_verify,
)

# DEV-split cards, fourth pass; see eval/dev_gap_analysis.md.

def _wave020_eqs(k):
    # Rod clamped at its MIDDLE, both ends free, vibrating LENGTHWISE: the clamp is a node,
    # each free end an antinode, so the rod holds an odd number of quarter-wavelengths
    # either side of the middle: L/2 = n lambda/4 with n odd, i.e. lambda_n = 2L/n and
    # f_n = n v/(2L), n = 1, 3, 5. (The algebra of a string fixed at both ends, but only the
    # odd modes; an even n puts an antinode at the clamp and is flagged by the verify.)
    lam, v = S('lambda_rod'), S('v_rod')
    return _subs_inputs(k, ('L_rod', 'n_harmonic', 'f'), lambda L, n, f: [
        sp.Eq(lam, 2 * L / n), sp.Eq(v, f * 2 * L / n)])


def _wave020_verify(knowns, solved):
    # Independent route: the mode shape. Longitudinal displacement u(x) = cos(k x) along the
    # rod (x from one end, k = 2 pi / lambda) already has no strain at x = 0 (free end). With
    # the solved wavelength the far end x = L must also be strain-free (sin(k L) = 0) and the
    # clamp at x = L/2 must not move (cos(k L/2) = 0); and v / lambda must give back f.
    L, n, f = knowns['L_rod'], knowns['n_harmonic'], knowns['f']
    lam, v = solved['lambda_rod'], solved['v_rod']
    if not (lam > 0 and L > 0):
        return False, f"lambda = {lam:.6g} m and L = {L:.6g} m must be positive"
    kw = 2 * math.pi / lam
    at_clamp, strain_far = math.cos(kw * L / 2), math.sin(kw * L)
    f_back = v / lam
    ok = abs(at_clamp) <= 1e-9 and abs(strain_far) <= 1e-9 and abs(f_back - f) <= 1e-9 * abs(f)
    return ok, (f"u(x) = cos(2 pi x/lambda): displacement at the clamp {at_clamp:.2e} (must be 0), "
                f"strain at the far free end {strain_far:.2e} (must be 0); v/lambda = "
                f"{f_back:.6g} Hz vs {f:.6g} Hz"
                + ("" if abs(at_clamp) <= 1e-9 else "; n must be ODD for a node at the middle"))


WAVE020 = FormulaCard(
    id="WAVE-ROD-CLAMPED-MIDDLE", name="Longitudinal standing wave in a rod clamped at its middle",
    topic="Mechanics", subtopic="Vibrations and Waves",
    applicability="Thin rod of length L_rod CLAMPED (held) at its MIDDLE, both ends free, "
                  "struck or rubbed ALONG its length; f is the frequency of its n-th mode, n "
                  "ODD (1 the fundamental, 3 the first overtone). Gives the speed of sound in "
                  "the rod and the wavelength (lambda_1 = 2 L). Not for a rod clamped at an "
                  "end or elsewhere, or for bending (transverse) vibration.",
    required_knowns=['L_rod', 'n_harmonic', 'f'],
    solves_for=['v_rod', 'lambda_rod'],
    build_equations=_wave020_eqs,
    output_units={'v_rod': 'm/s', 'lambda_rod': 'm'},
    pitfalls="Taking lambda = 4L (that is a rod clamped at one END); allowing n = 2 (a clamp "
             "at the middle forces a node there, so only odd modes ring).",
    must_be_positive=['v_rod', 'lambda_rod'],
    verify_fn=_wave020_verify,
)


def _wave021_eqs(k):
    # Two tones of nearly equal frequency: their sum's loudness rises and falls |f1 - f2|
    # times a second, so N beats counted in a time t give |f1 - f2| = N / t.
    df = S('delta_f_beat')
    return _subs_inputs(k, ('N_beats', 't_count'), lambda N, t: [sp.Eq(df * t, N)])


def _wave021_verify(knowns, solved):
    # Independent route: synthesise the sound. Add two cosines at f1 = 20 df and f1 + df,
    # take the loudness (peak per carrier period) and count the quiet dips whose middle lies
    # inside the counting time. It must equal the stated count, rounded (a beat whose
    # middle falls just past t is not heard). Skipped above 5000 beats (array size).
    import numpy as np
    N, t, df = knowns['N_beats'], knowns['t_count'], solved['delta_f_beat']
    if not (t > 0 and df > 0):
        return False, f"counting time {t:.6g} s and beat frequency {df:.6g} Hz must be positive"
    expected = math.floor(N + 0.5)
    if expected > 5000:
        ok = abs(df * t - N) <= 1e-9 * N
        return ok, f"{N:.6g} beats: synthesis skipped (too long); df x t = {df * t:.6g}"
    f1, spp = 20 * df, 16
    windows = int(t * f1)
    tau = (np.arange(windows * spp) + 0.5) / (f1 * spp)
    s = np.cos(2 * np.pi * f1 * tau) + np.cos(2 * np.pi * (f1 + df) * tau)
    env = np.abs(s).reshape(windows, spp).max(axis=1)
    quiet = env < 1.0
    count, i = 0, 0
    while i < windows:
        if not quiet[i]:
            i += 1
            continue
        j = i
        while j < windows and quiet[j]:
            j += 1
        low = i + int(np.argmin(env[i:j]))
        if not (j == windows and low == windows - 1):   # dip still falling at the end: past t
            count += 1
        i = j
    # A dip whose middle sits within ~0.1 beat of the end can land either side of t at this
    # resolution; there either rounding is accepted.
    borderline = abs((N % 1) - 0.5) < 0.1
    ok = count == expected or (borderline and count == expected - 1)
    return ok, (f"two tones {df:.6g} Hz apart, synthesised over {t:.6g} s: {count} quiet dips "
                f"heard vs {expected} counted")


WAVE021 = FormulaCard(
    id="WAVE-BEATS-COUNT", name="Frequency difference from beats counted over a time",
    topic="Mechanics", subtopic="Vibrations and Waves",
    applicability="Two sources of nearly the same frequency sound together (tuning forks, "
                  "strings) and N_beats beats (loud-soft cycles) are counted in a time "
                  "t_count. Gives the frequency DIFFERENCE |f1 - f2| = N/t. Which fork is "
                  "higher is not decided by the count alone.",
    required_knowns=['N_beats', 't_count'],
    solves_for=['delta_f_beat'],
    build_equations=_wave021_eqs,
    output_units={'delta_f_beat': 'Hz'},
    pitfalls="Halving or doubling: one beat is one loud-soft cycle, and the beat frequency is "
             "the plain difference, not half of it; converting minutes to seconds.",
    must_be_positive=['delta_f_beat'],
    verify_fn=_wave021_verify,
)

WAVE_CARDS = [WAVE001, WAVE002, WAVE003, WAVE004, WAVE005,
              WAVE006, WAVE007, WAVE008, WAVE009, WAVE010, WAVE011,
              WAVE012, WAVE013, WAVE014, WAVE015, WAVE016, WAVE017, WAVE018, WAVE019,
              WAVE020, WAVE021]

THERMO_CARDS = []


# ---------------------------------------------------------------- Thermodynamics
# Phase 2 scope expansion. The brief lists "expand to thermo/quantum" -- thermo is done
# here; quantum is deliberately not, for the reason the brief itself gives: SymPy's
# quantum tooling is thin, so QM would lean on curated worked derivations rather than
# symbolic solving. Building weak quantum cards to claim the scope would be worse than
# not building them.

def _th001_eqs(k):
    P, V, n, R_gas, T = k['P'], k['V'], k['n_moles'], k['R_gas'], S('T_temp')
    return [sp.Eq(P * V, n * R_gas * T)]


TH001 = FormulaCard(
    id="THERMO-IDEAL-GAS", name="Ideal gas law PV = nRT",
    topic="Thermodynamics", subtopic="Gas Laws",
    applicability="Ideal gas. Temperature in KELVIN, never Celsius. Pressure in pascals.",
    required_knowns=['P', 'V', 'n_moles', 'R_gas'], solves_for=['T_temp'],
    build_equations=_th001_eqs,
    output_units={'T_temp': 'K'},
    pitfalls="Using Celsius instead of Kelvin. The law is only linear in absolute "
             "temperature, so a Celsius value gives a silently wrong answer.",
    must_be_positive=['T_temp'],
)


def _th002_eqs(k):
    m, c, dT = k['m'], k['c_specific'], k['delta_T']
    Q = S('Q_heat')
    return [sp.Eq(Q, m * c * dT)]


TH002 = FormulaCard(
    id="THERMO-SENSIBLE-HEAT", name="Sensible heat Q = mc(dT)",
    topic="Thermodynamics", subtopic="Calorimetry",
    applicability="Temperature change WITHOUT a phase change. If the substance melts or "
                  "boils during the process, this alone is wrong -- latent heat applies too.",
    required_knowns=['m', 'c_specific', 'delta_T'], solves_for=['Q_heat'],
    build_equations=_th002_eqs,
    output_units={'Q_heat': 'J'},
    pitfalls="Applying it across a phase change. Temperature stays constant while ice "
             "melts, so mc(dT) accounts for none of that energy.",
)


def _th003_eqs(k):
    m, L = k['m'], k['L_latent']
    Q = S('Q_heat')
    return [sp.Eq(Q, m * L)]


TH003 = FormulaCard(
    id="THERMO-LATENT-HEAT", name="Latent heat Q = mL",
    topic="Thermodynamics", subtopic="Calorimetry",
    applicability="Phase change at constant temperature. Use the fusion value for "
                  "melting/freezing and the vaporization value for boiling/condensing.",
    required_knowns=['m', 'L_latent'], solves_for=['Q_heat'],
    build_equations=_th003_eqs,
    output_units={'Q_heat': 'J'},
    pitfalls="Mixing up latent heat of fusion with vaporization -- for water they differ "
             "by roughly a factor of seven.",
)


def _th004_eqs(k):
    Th, Tc = k['T_hot'], k['T_cold']
    eff = S('efficiency')
    return [sp.Eq(eff, 1 - Tc / Th)]


def _th004_verify(knowns, solved):
    ok = 0 < solved['efficiency'] < 1
    return ok, (f"Carnot efficiency {solved['efficiency']:.4f} must lie strictly between "
                f"0 and 1; outside that range violates the second law")


TH004 = FormulaCard(
    id="THERMO-CARNOT-EFFICIENCY", name="Carnot efficiency",
    topic="Thermodynamics", subtopic="Heat Engines",
    applicability="Theoretical MAXIMUM efficiency between two reservoirs. Temperatures "
                  "in KELVIN. No real engine reaches this.",
    required_knowns=['T_hot', 'T_cold'], solves_for=['efficiency'],
    build_equations=_th004_eqs,
    output_units={'efficiency': 'dimensionless'},
    pitfalls="Celsius temperatures produce an efficiency that can exceed 1 or go "
             "negative -- physically impossible, and a sign the units are wrong.",
    must_be_positive=['efficiency'],
    verify_fn=_th004_verify,
)


def _th005_eqs(k):
    Q, T = k['Q_heat'], k['T_temp']
    dS = S('delta_S')
    return [sp.Eq(dS, Q / T)]


TH005 = FormulaCard(
    id="THERMO-ENTROPY-ISOTHERMAL", name="Entropy change at constant temperature",
    topic="Thermodynamics", subtopic="Entropy",
    applicability="Reversible heat transfer at CONSTANT temperature. For a varying "
                  "temperature the integral form is required instead.",
    required_knowns=['Q_heat', 'T_temp'], solves_for=['delta_S'],
    build_equations=_th005_eqs,
    output_units={'delta_S': 'J/K'},
    pitfalls="Using it when temperature changes during the process -- then entropy needs "
             "integration, not division.",
)


def _th006_eqs(k):
    Q, W = k['Q_heat'], k['W_work']
    dU = S('delta_U')
    return [sp.Eq(dU, Q - W)]


TH006 = FormulaCard(
    id="THERMO-FIRST-LAW", name="First law of thermodynamics",
    topic="Thermodynamics", subtopic="Laws",
    applicability="Sign convention: Q is heat added TO the system, W is work done BY the "
                  "system. Other textbooks flip W, so check which convention is in use.",
    required_knowns=['Q_heat', 'W_work'], solves_for=['delta_U'],
    build_equations=_th006_eqs,
    output_units={'delta_U': 'J'},
    pitfalls="The sign convention on W. Work done BY the system versus ON the system "
             "flips the sign, and half of textbooks use each.",
)

THERMO_CARDS = [TH001, TH002, TH003, TH004, TH005, TH006]

# ---------------------------------------------------------------- Two-step chain cards
# Small cards that one link of a two-step chain needs (pipeline.find_chains; see
# eval/dev_decline_analysis.md, next step 2). Each also answers its own question in one
# step. They come LAST in ALL_CARDS so every existing problem retrieves its cards in the
# same order as before. New output names throughout, except MECH-ROT-KE-DISK's omega,
# which is the quantity the student is asked for.

def _chain_rim_eqs(k):
    # A point turning on a circle of radius r at angular speed omega moves at v = omega r.
    v = S('v_rim')
    return _subs_inputs(k, ('omega', 'r'), lambda w, r: [sp.Eq(v, w * r)])


def _chain_rim_verify(knowns, solved):
    # Independent route through the period: one turn takes 2 pi / omega and covers 2 pi r.
    w, r = knowns['omega'], knowns['r']
    if w == 0:
        return False, "omega = 0: the point does not move"
    period = 2 * math.pi / w
    v = 2 * math.pi * r / period
    ok = abs(v - solved['v_rim']) <= 1e-9 * abs(v)
    return ok, (f"one turn of 2 pi r = {2 * math.pi * r:.6g} m in T = 2 pi/omega = "
                f"{period:.6g} s gives {v:.6g} m/s vs card {solved['v_rim']:.6g} m/s")


CHAIN001 = FormulaCard(
    id="MECH-ROT-RIM-SPEED", name="Speed of a point turning on a circle, v = omega r",
    topic="Mechanics", subtopic="Rotation",
    applicability="A point (a whistle on a rotating arm, a mark on a wheel's rim) moving on a "
                  "circle of radius r at constant angular speed omega. Gives its speed along "
                  "the circle.",
    required_knowns=['omega', 'r'], solves_for=['v_rim'],
    build_equations=_chain_rim_eqs,
    output_units={'v_rim': 'm/s'},
    pitfalls="Using rpm or rev/s as rad/s (multiply rev/s by 2 pi); using the diameter as r.",
    must_be_positive=['v_rim'],
    verify_fn=_chain_rim_verify,
)


def _is_whole(x, rel=1e-9):
    return x > 0 and abs(x - round(x)) <= rel * max(1.0, abs(x))


def _chain_harmonic_eqs(k):
    # The n-th harmonic of a string or pipe is n times its fundamental.
    f_ref = S('f_ref')
    return _subs_inputs(k, ('f_fundamental', 'n_harmonic_ref'), lambda f1, n: [
        sp.Eq(f_ref, n * f1)])


def _chain_harmonic_verify(knowns, solved):
    # Independent route through periods: the n-th harmonic's period is 1/n of the
    # fundamental's. n must be a whole number >= 1.
    f1, n = knowns['f_fundamental'], knowns['n_harmonic_ref']
    if not _is_whole(n):
        return False, f"n_harmonic_ref = {n} is not a whole number >= 1"
    period = (1 / f1) / n
    ok = abs(1 / period - solved['f_ref']) <= 1e-9 * abs(solved['f_ref'])
    return ok, (f"period 1/(n f1) = {period:.6g} s gives {1 / period:.6g} Hz vs card "
                f"{solved['f_ref']:.6g} Hz")


CHAIN002 = FormulaCard(
    id="WAVE-HARMONIC-OF-FUNDAMENTAL", name="Frequency of a harmonic from the fundamental",
    topic="Mechanics", subtopic="Vibrations and Waves",
    applicability="A string or pipe whose fundamental f_fundamental is known; f_ref is its "
                  "n_harmonic_ref-th harmonic (n = 1 the fundamental). Harmonic numbers, not "
                  "overtone numbers: an open pipe's second overtone is n = 3, a closed pipe's "
                  "is n = 5.",
    required_knowns=['f_fundamental', 'n_harmonic_ref'], solves_for=['f_ref'],
    build_equations=_chain_harmonic_eqs,
    output_units={'f_ref': 'Hz'},
    pitfalls="Counting overtones as harmonics; using an even harmonic of a closed pipe, which "
             "has only odd ones.",
    must_be_positive=['f_ref'],
    verify_fn=_chain_harmonic_verify,
)


def _chain_next_eqs(k):
    # Every harmonic present (string fixed at both ends, open pipe): neighbouring resonances
    # differ by the fundamental, f_(n+1) - f_n = f1, so f = n f1 gives n = f / (f_next - f).
    n, f1 = S('n_res'), S('f_fundamental')
    return _subs_inputs(k, ('f', 'f_res_next'), lambda f, fn: [
        sp.Eq(f1, fn - f), sp.Eq(n, f / (fn - f))])


def _chain_next_verify(knowns, solved):
    # n must come out a whole number: two resonances of a closed pipe (odd harmonics only,
    # 2 f1 apart) give a half-integer and are flagged. Independent route: rebuild both
    # resonances as n f1 and (n + 1) f1.
    f, fn = knowns['f'], knowns['f_res_next']
    n, f1 = solved['n_res'], solved['f_fundamental']
    if not _is_whole(n, rel=1e-6):
        return False, (f"n = f/(f_next - f) = {n:.6g} is not a whole number: not two "
                       f"neighbouring resonances of a string or open pipe")
    k = round(n)
    ok = (abs(k * f1 - f) <= 1e-9 * abs(f) and abs((k + 1) * f1 - fn) <= 1e-9 * abs(fn))
    return ok, (f"n = {k}, f1 = {f1:.6g} Hz: n f1 = {k * f1:.6g} Hz (stated {f:.6g}), "
                f"(n+1) f1 = {(k + 1) * f1:.6g} Hz (stated {fn:.6g})")


CHAIN003 = FormulaCard(
    id="WAVE-NEXT-RESONANCE", name="Harmonic number and fundamental from two neighbouring resonances",
    topic="Mechanics", subtopic="Vibrations and Waves",
    applicability="A string fixed at both ends, or a pipe open at both ends (every harmonic "
                  "present), resonates at f and at the next resonance above it, f_res_next. "
                  "Gives the fundamental (their difference) and which harmonic f is. Not for "
                  "a closed pipe, whose neighbouring resonances are 2 f1 apart.",
    required_knowns=['f', 'f_res_next'], solves_for=['n_res', 'f_fundamental'],
    build_equations=_chain_next_eqs,
    output_units={'n_res': 'dimensionless', 'f_fundamental': 'Hz'},
    pitfalls="Taking the lower resonance as the fundamental; using two resonances that are "
             "not neighbours; a closed pipe (difference 2 f1).",
    must_be_positive=['n_res', 'f_fundamental'],
    verify_fn=_chain_next_verify,
)


def _chain_return_eqs(k):
    # After stopping at its highest point (t_stop, d_up up the slope), the block slides back
    # down with a = g (sin - mu cos) for the rest of the time; position measured up the slope
    # from the launch point: x = d_up - a (t - t_stop)^2 / 2.
    sin_t, cos_t = _sin_cos_deg(k['theta_deg'])
    x = S('x_incline')
    return _subs_inputs(k, ('t_stop', 'd_up', 't', 'mu', 'g'), lambda ts, du, t, mu, g: [
        sp.Eq(x, du - g * (sin_t - mu * cos_t) * (t - ts)**2 / 2)])


def _chain_return_verify(knowns, solved):
    # Applies only after the stop, and only if gravity beats kinetic friction (tan > mu).
    # Independent route, work-energy: the speed after sliding back for t - t_stop is
    # v = a (t - t_stop); the distance slid back D must satisfy 1/2 v^2 = g (sin - mu cos) D.
    th = math.radians(knowns['theta_deg'])
    ts, du, t = knowns['t_stop'], knowns['d_up'], knowns['t']
    mu, g = knowns['mu'], knowns['g']
    if t < ts:
        return False, f"t = {t:.6g} s is before the stop at t_stop = {ts:.6g} s"
    if not math.tan(th) > mu:
        return False, f"tan(theta) = {math.tan(th):.6g} <= mu = {mu:.6g}: it does not slide back"
    a = g * (math.sin(th) - mu * math.cos(th))
    v = a * (t - ts)
    d_back = du - solved['x_incline']
    ok = abs(0.5 * v**2 - a * d_back) <= 1e-9 * max(0.5 * v**2, 1e-300)
    return ok, (f"sliding back {t - ts:.6g} s at {a:.6g} m/s^2 reaches {v:.6g} m/s; "
                f"1/2 v^2 = {0.5 * v**2:.6g} vs g(sin - mu cos) D = {a * d_back:.6g} "
                f"(D = {d_back:.6g} m)")


CHAIN004 = FormulaCard(
    id="MECH-DYN-INCLINE-RETURN", name="Block that stopped on an incline sliding back down",
    topic="Mechanics", subtopic="Dynamics",
    applicability="A block slid UP a fixed incline, stopped at its highest point after t_stop "
                  "at d_up along the slope, and slides back down with the same kinetic "
                  "friction (tan(theta) > mu). Gives its position x_incline up the slope from "
                  "where it started, at time t after the start (t >= t_stop).",
    required_knowns=['t_stop', 'd_up', 't', 'theta_deg', 'mu', 'g'], solves_for=['x_incline'],
    build_equations=_chain_return_eqs,
    output_units={'x_incline': 'm'},
    pitfalls="Counting t from the stop instead of the start; using g(sin + mu cos) on the way "
             "down (friction now points UP the slope).",
    verify_fn=_chain_return_verify,
)


def _chain_flux_eqs(k):
    # Power per unit area I_flux on an area A_collect for a time t, of which a fraction
    # eta_convert is kept: E = eta I A t.
    E = S('E_collected')
    return _subs_inputs(k, ('I_flux', 'A_collect', 't', 'eta_convert'), lambda I, A, t, eta: [
        sp.Eq(E, eta * I * A * t)])


def _chain_flux_verify(knowns, solved):
    # Independent route: collected power first, then energy per second times seconds.
    # eta_convert must be a fraction in (0, 1].
    I, A, t, eta = (knowns['I_flux'], knowns['A_collect'], knowns['t'],
                    knowns['eta_convert'])
    if not 0 < eta <= 1:
        return False, f"eta_convert = {eta:.6g} is not a fraction between 0 and 1"
    power = I * A
    e = (power * eta) * t
    ok = abs(e - solved['E_collected']) <= 1e-9 * abs(e)
    return ok, (f"collected power I A = {power:.6g} W, kept {eta:.6g} of it for {t:.6g} s: "
                f"{e:.6g} J vs card {solved['E_collected']:.6g} J")


CHAIN005 = FormulaCard(
    id="MECH-ENE-FLUX-COLLECTED", name="Energy collected from a steady power flux",
    topic="Mechanics", subtopic="Work & Energy",
    applicability="A steady flux I_flux (power per unit area, e.g. sunlight's solar constant) "
                  "falls squarely on an area A_collect for a time t, and a fraction eta_convert "
                  "of it is kept. Gives the energy kept.",
    required_knowns=['I_flux', 'A_collect', 't', 'eta_convert'], solves_for=['E_collected'],
    build_equations=_chain_flux_eqs,
    output_units={'E_collected': 'J'},
    pitfalls="A percentage left as a percentage (1% is 0.01); hours not converted to seconds.",
    must_be_positive=['E_collected'],
    verify_fn=_chain_flux_verify,
)


def _chain_ke_disk_eqs(k):
    # Solid disk (or cylinder) about its axis: I = M R^2 / 2, KE = I omega^2 / 2, so
    # omega = sqrt(4 KE / (M R^2)). Written for omega directly: one branch, omega > 0.
    w = S('omega')
    return _subs_inputs(k, ('KE_rot', 'M', 'R'), lambda KE, M, R: [
        sp.Eq(w, sp.sqrt(4 * KE / (M * R**2)))])


def _chain_ke_disk_verify(knowns, solved):
    # Independent route through angular momentum: L = I omega, and KE = L^2 / (2 I).
    KE, M, R = knowns['KE_rot'], knowns['M'], knowns['R']
    inertia = 0.5 * M * R**2
    ang_mom = inertia * solved['omega']
    ke_back = ang_mom**2 / (2 * inertia)
    ok = abs(ke_back - KE) <= 1e-9 * abs(KE)
    return ok, (f"I = M R^2/2 = {inertia:.6g} kg m^2, L = I omega = {ang_mom:.6g}: "
                f"L^2/(2I) = {ke_back:.6g} J vs stated {KE:.6g} J")


CHAIN006 = FormulaCard(
    id="MECH-ROT-KE-DISK", name="Angular speed of a solid disk from its rotational kinetic energy",
    topic="Mechanics", subtopic="Rotation",
    applicability="Solid disk or cylinder (I = M R^2 / 2) spinning about its own axis, starting "
                  "from rest, with all of KE_rot in its rotation. Not a ring or a sphere.",
    required_knowns=['KE_rot', 'M', 'R'], solves_for=['omega'],
    build_equations=_chain_ke_disk_eqs,
    output_units={'omega': 'rad/s'},
    pitfalls="Using a ring's I = M R^2; forgetting the 1/2 in KE = I omega^2 / 2.",
    must_be_positive=['omega'],
    verify_fn=_chain_ke_disk_verify,
)

CHAIN_CARDS = [CHAIN001, CHAIN002, CHAIN003, CHAIN004, CHAIN005, CHAIN006]

ALL_CARDS = MECHANICS_CARDS + EM_CARDS + WAVE_CARDS + THERMO_CARDS + CHAIN_CARDS


# Two-step chain links (pipeline.find_chains). A link lets the value card `src` solves for
# (`out`) stand in for the input `into` of card `dst`, when the problem does not give that
# input. Only the links listed here exist: matching names across cards would chain
# unrelated quantities (`f` is a pipe's frequency on one card and a string's on another;
# `T` is a tension or a period). An answer reached through a link is never Verified.
CHAIN_LINKS = [
    # Doppler from a source moving on a circle: its speed is the rim speed (the speed
    # along the line of sight only where it moves straight toward or away from the
    # listener). A speed, not a direction: toward (+) and away (-) are two chains, and
    # which one the question means (highest pitch, lowest, approaching) is not decided here.
    dict(src="MECH-ROT-RIM-SPEED", out="v_rim", dst="WAVE-DOPPLER", into="v_source",
         signs=(1, -1)),
] + [
    # A harmonic of one system gives the frequency a pipe or string card needs.
    dict(src="WAVE-HARMONIC-OF-FUNDAMENTAL", out="f_ref", dst=dst, into="f")
    for dst in ("WAVE-PIPE-OPEN-LENGTH", "WAVE-PIPE-CLOSED-LENGTH",
                "WAVE-STRING-TENSION", "WAVE-STRING-FIXED")
] + [
    # Two neighbouring resonances give the harmonic number of the lower one. Only for
    # systems with every harmonic: no closed-pipe card here.
    dict(src="WAVE-NEXT-RESONANCE", out="n_res", dst=dst, into="n_harmonic")
    for dst in ("WAVE-PIPE-OPEN-LENGTH", "WAVE-STRING-TENSION", "WAVE-STRING-FIXED")
] + [
    # Up an incline until it stops, then back down.
    dict(src="MECH-DYN-INCLINE-UP", out="t_stop", dst="MECH-DYN-INCLINE-RETURN", into="t_stop"),
    dict(src="MECH-DYN-INCLINE-UP", out="d_up", dst="MECH-DYN-INCLINE-RETURN", into="d_up"),
    # Energy collected, then spent spinning up a disk.
    dict(src="MECH-ENE-FLUX-COLLECTED", out="E_collected", dst="MECH-ROT-KE-DISK", into="KE_rot"),
]
