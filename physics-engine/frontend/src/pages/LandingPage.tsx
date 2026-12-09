import { useId, useState } from "react";
import { Link, useNavigate } from "react-router";
import { Button } from "../design/components/Button.tsx";
import { ButtonLink } from "../design/components/ButtonLink.tsx";
import { VerificationBadge } from "../design/components/Badge.tsx";
import { useAuth } from "../features/auth/AuthContext.ts";
import { messageOf } from "../features/auth/authErrors.ts";
import { usePageTitle } from "../utils/usePageTitle.ts";
import styles from "./LandingPage.module.css";
import { Showcase } from "./Showcase.tsx";
import type { VerificationState } from "../design/components/verification.ts";

/**
 * What each badge means. Worded to match what the engine actually does (physics_mode.py):
 * "checked", never "correct", because a right formula can still meet a misread problem.
 * The "logged" clause is true only while the server's problem log is on.
 */
const LABELS: { state: VerificationState; text: string }[] = [
  {
    state: "verified",
    text: "One formula in the library fits the problem. A symbolic solver computed the answer and checked it. The same problem always gives the same answer.",
  },
  {
    state: "needs_review",
    text: "More than one principle fits, or something in the problem didn’t fit cleanly. You see every candidate answer and the condition each one assumes. Choosing needs your judgment.",
  },
  {
    state: "unverified",
    text: "Nothing in the formula library covers this problem yet, so nothing was checked. The engine says so instead of guessing, and the problem is logged so the library can grow.",
  },
];

/** The pipeline, in order: parse, retrieve and plan, solve, verify, route. */
const STEPS: { title: string; text: string }[] = [
  {
    title: "Read the problem",
    text: "An AI model reads your problem and picks out the given values and what you’re asked to find. It doesn’t calculate anything. The app shows what it read from your text, so you can catch a misread.",
  },
  {
    title: "Find a formula that fits",
    text: "The engine looks for a formula in its library that fits, and checks the formula’s conditions, such as a frictionless pulley or constant acceleration.",
  },
  {
    title: "Solve with a symbolic solver",
    text: "A symbolic math solver does all the algebra and arithmetic. No AI model touches the numbers.",
  },
  {
    title: "Check the answer",
    text: "The answer is put back into the equations to confirm they hold, and checked against basic physics, such as a tension coming out positive. Some formulas also get a second, independent derivation.",
  },
  {
    title: "Label the result",
    text: "The answer gets one of the three labels above. If no formula fits, the engine says so instead of guessing.",
  },
];

/**
 * Written from formula_kb.py's cards. Areas, not counts: a count goes stale with every new
 * card, and one card in an area is a foothold, not full coverage (see the lead sentence).
 */
const COVERAGE: { area: string; topics: string }[] = [
  {
    area: "Mechanics",
    topics:
      "Motion with constant acceleration and projectiles, forces and friction, pulleys, circular motion, energy and collisions, rotation, orbits and escape speed, springs, oscillations and waves, the Doppler effect, sound in pipes.",
  },
  {
    area: "Electricity and magnetism",
    topics:
      "Forces between charges, electric fields (including a charged sphere and a charge near a metal plate), resistor circuits, RC charging, magnetic forces on moving charges and wires, induced voltage.",
  },
  {
    area: "Heat and thermodynamics",
    topics:
      "Ideal gases, heating and phase changes, engine efficiency, entropy at constant temperature, the first law.",
  },
];

const NOT_YET = [
  "Problems that need calculus to derive the answer",
  "Problems that combine several principles in one solution",
  "Problems given as a figure or photo: it reads typed text only",
  "Fluids, optics, quantum physics and relativity",
];

import { PRODUCT } from "../utils/product.ts";

/**
 * The public page at "/". Signed-out visitors can try it as a guest or create an account;
 * signed-in visitors get "Open the app". Deliberately light: no KaTeX, no diagrams, no
 * calls to server.py, so it loads fast and never wakes the free-tier server.
 *
 * The answer sheet in the hero is a real engine result (MECH-003 in the golden set),
 * written out by hand so the page needs no API call. Change it only to another real result.
 */
export default function LandingPage() {
  usePageTitle();
  const { session, loading, configured, signInAsGuest } = useAuth();
  const navigate = useNavigate();
  const [guestBusy, setGuestBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const titleId = useId();
  const sheetId = useId();
  const labelsId = useId();
  const stepsId = useId();
  const examplesId = useId();
  const coverageId = useId();
  const signedIn = !loading && session !== null;

  async function tryAsGuest() {
    setGuestBusy(true);
    setError(null);
    try {
      await signInAsGuest();
      navigate("/app");
    } catch (e) {
      setError(messageOf(e));
      setGuestBusy(false);
    }
  }

  return (
    <div className={styles.shell}>
      <header className={styles.top}>
        <Link to="/" className={styles.wordmark}>
          {PRODUCT}
        </Link>
        <nav aria-label="Account" className={styles.nav}>
          <Link to="/help">Help</Link>
          {signedIn ? <Link to="/app">Open the app</Link> : <Link to="/login">Sign in</Link>}
        </nav>
      </header>

      <main className={styles.main}>
        <section className={styles.hero} aria-labelledby={titleId}>
          <div>
            <h1 id={titleId} className={styles.headline}>
              Physics answers that tell you whether to trust them.
            </h1>
            <p className={styles.lead}>
              Type a physics problem. A symbolic solver works it out and checks the result. Every
              answer is labelled Verified, Needs review or Unverified, so you know when to rely on
              it and when to check it yourself.
            </p>
            <div className={styles.actions}>
              {signedIn ? (
                <ButtonLink to="/app">Open the app</ButtonLink>
              ) : (
                <>
                  <Button
                    onClick={() => void tryAsGuest()}
                    loading={guestBusy}
                    disabled={!configured}
                  >
                    {guestBusy ? "Starting…" : "Try it free, no account"}
                  </Button>
                  <ButtonLink to="/signup" variant="secondary">
                    Create an account
                  </ButtonLink>
                </>
              )}
            </div>
            {error && (
              <p role="alert" className={styles.error}>
                {error}
              </p>
            )}
          </div>

          <figure className={styles.sheet} aria-labelledby={sheetId}>
            <p className={styles.problem}>
              Two blocks of 4 kg and 6 kg hang from a frictionless pulley. Find the acceleration and
              the tension.
            </p>
            <VerificationBadge state="verified" label="Verified - solved symbolically" />
            <dl className={styles.answers}>
              <div>
                <dt>Acceleration</dt>
                <dd>
                  <var>a</var> = 1.96 m/s²
                </dd>
              </div>
              <div>
                <dt>Tension</dt>
                <dd>
                  <var>T</var> = 47.04 N
                </dd>
              </div>
            </dl>
            <p className={styles.check}>
              Checked: both answers satisfy the equation for each block, and the tension is
              positive.
            </p>
            <figcaption id={sheetId} className={styles.caption}>
              A real answer from the engine.
            </figcaption>
          </figure>
        </section>

        <section className={styles.section} aria-labelledby={labelsId}>
          <h2 id={labelsId} className={styles.sectionTitle}>
            What the labels mean
          </h2>
          <dl className={styles.labels}>
            {LABELS.map((l) => (
              <div key={l.state}>
                <dt>
                  <VerificationBadge state={l.state} />
                </dt>
                <dd>{l.text}</dd>
              </div>
            ))}
          </dl>
        </section>

        <section className={styles.section} aria-labelledby={stepsId}>
          <h2 id={stepsId} className={styles.sectionTitle}>
            How it works
          </h2>
          {/* role="list": Safari drops list semantics when list-style is none. */}
          <ol className={styles.steps} role="list">
            {STEPS.map((s) => (
              <li key={s.title}>
                <div>
                  <h3 className={styles.stepTitle}>{s.title}</h3>
                  <p>{s.text}</p>
                </div>
              </li>
            ))}
          </ol>
        </section>

        <section className={styles.section} aria-labelledby={examplesId}>
          <h2 id={examplesId} className={styles.sectionTitle}>
            Examples
          </h2>
          <p className={styles.sectionLead}>
            Three real results from the engine, one for each kind of outcome.
          </p>
          <Showcase />
        </section>

        <section className={styles.section} aria-labelledby={coverageId}>
          <h2 id={coverageId} className={styles.sectionTitle}>
            What it covers
          </h2>
          <p className={styles.sectionLead}>
            Each area covers its standard textbook setups, not every problem in it. Anything outside
            the library gets the Unverified label instead of a guess.
          </p>
          <div className={styles.coverage}>
            <div>
              {COVERAGE.map((c) => (
                <div key={c.area} className={styles.area}>
                  <h3 className={styles.stepTitle}>{c.area}</h3>
                  <p>{c.topics}</p>
                </div>
              ))}
            </div>
            <div className={styles.notYet}>
              <h3 className={styles.stepTitle}>Not covered yet</h3>
              <ul className={styles.notYetList}>
                {NOT_YET.map((n) => (
                  <li key={n}>{n}</li>
                ))}
              </ul>
            </div>
          </div>
        </section>
      </main>

      <footer className={styles.footer}>
        <p>Built by Humanitarians AI for Medhavy.</p>
        <p>Please don’t include personal details in the problems you type.</p>
      </footer>
    </div>
  );
}
