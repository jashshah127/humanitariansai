import { Link } from "react-router";
import type { ReactNode } from "react";
import { MAX_CHARS } from "../features/workspace/mode.ts";
import { REVEAL_AFTER_WRONG } from "../features/grade/answer.ts";
import { usePageTitle } from "../utils/usePageTitle.ts";
import { PRODUCT } from "../utils/product.ts";
import styles from "./HelpPage.module.css";

/**
 * Public help and FAQ at /help.
 *
 * Rules for this page (task 6 in the co-op plan):
 * - State only what the code does today. Numbers come from the code (MAX_CHARS,
 *   REVEAL_AFTER_WRONG) so they can't drift. The 2% grading tolerance is TOL in
 *   engine/grade_mode.py, and the 90 days is docs/data-retention-policy.md: change these
 *   words if either changes.
 * - No accuracy figure and no "always correct". "Verified" means checked, not guaranteed.
 * - No guest problem count: it is a server setting (GUEST_PROBLEM_LIMIT), like GuestBanner.
 */

type Item = { q: string; a: ReactNode };
type Group = { id: string; title: string; items: Item[] };

const GROUPS: Group[] = [
  {
    id: "using",
    title: "Using the engine",
    items: [
      {
        q: "How should I type a problem?",
        a: (
          <>
            <p>
              Type it the way a textbook would, with every number and its unit (for example “4 kg”,
              “25 m/s at 40°”), and say what you want to find. Up to{" "}
              {MAX_CHARS.toLocaleString("en-US")} characters.
            </p>
            <p>It reads typed text only. It can’t read a photo or a figure.</p>
          </>
        ),
      },
      {
        q: "What do Answer, Hints and Grade do?",
        a: (
          <ul>
            <li>
              <strong>Answer</strong> shows the full answer, with its label and how it was worked
              out.
            </li>
            <li>
              <strong>Hints</strong> gives one hint at a time. The answer comes last, only when you
              ask for it.
            </li>
            <li>
              <strong>Grade</strong> lets you enter your own answers, one box per quantity, with the
              unit shown. A value within 2% of the checked answer counts as right. The correct
              values appear after {REVEAL_AFTER_WRONG} wrong tries, or sooner if you choose “Show
              the correct answer”.
            </li>
          </ul>
        ),
      },
      {
        q: "Do I need an account?",
        a: (
          <p>
            No. You can try a few problems as a guest. To keep solving after that,{" "}
            <Link to="/signup">create an account</Link>.
          </p>
        ),
      },
      {
        q: "What topics does it cover?",
        a: (
          <p>
            Standard textbook setups in mechanics, electricity and magnetism, and heat. It doesn’t
            yet handle problems that need calculus to derive the answer, problems that combine
            several principles, or fluids, optics, quantum physics and relativity. The{" "}
            <Link to="/">home page</Link> lists the topics in full.
          </p>
        ),
      },
    ],
  },
  {
    id: "labels",
    title: "The labels on every answer",
    items: [
      {
        q: "Does “Verified” mean the answer is correct?",
        a: (
          <>
            <p>
              It means one formula in the library fits, a symbolic solver computed the answer, and
              the answer was checked against the equations and basic physics. It does not guarantee
              the problem was read the way you meant it.
            </p>
            <p>
              Open “How this was worked out” and look at “Read from your problem”. If a number there
              is wrong, the answer will be too.
            </p>
          </>
        ),
      },
      {
        q: "What should I do with “Needs review”?",
        a: (
          <p>
            More than one principle fits, or something in the problem didn’t fit cleanly. You see
            every candidate answer with the condition it assumes. Pick the one whose condition
            matches your problem. If none does, check it with your teacher.
          </p>
        ),
      },
      {
        q: "Why did I get “Unverified”?",
        a: (
          <p>
            Nothing in the formula library covers the problem yet, so nothing was checked. The
            engine says so instead of guessing. Check the problem has all its numbers and units; if
            it does, the topic isn’t covered yet.
          </p>
        ),
      },
      {
        q: "The answer looks wrong. What now?",
        a: (
          <ol>
            <li>Check “Read from your problem” for a misread number or unit.</li>
            <li>Rewrite the problem with every value and unit written out, and try again.</li>
            <li>If it still looks wrong, don’t rely on it: work it through yourself.</li>
          </ol>
        ),
      },
    ],
  },
  {
    id: "trouble",
    title: "When something goes wrong",
    items: [
      {
        q: "Why is the first answer so slow?",
        a: (
          <p>
            The server sleeps when nobody has used it for a while. Starting up can take up to a
            minute. After that, answers come back much faster.
          </p>
        ),
      },
      {
        q: "It says “Too many requests right now”.",
        a: (
          <p>
            Everyone shares one limit on how many problems can be read per minute. Wait for the
            countdown to finish, then try again.
          </p>
        ),
      },
      {
        q: "It says my guest problems are used up.",
        a: (
          <p>
            <Link to="/signup">Create an account</Link> or <Link to="/login">sign in</Link> to keep
            solving.
          </p>
        ),
      },
      {
        q: "I forgot my password.",
        a: (
          <p>
            Use <Link to="/reset-password">Forgot your password?</Link> on the sign-in page. We’ll
            email you a link to set a new one.
          </p>
        ),
      },
    ],
  },
  {
    id: "privacy",
    title: "Your problems and privacy",
    items: [
      {
        q: "What happens to the problems I type?",
        a: (
          <>
            <p>
              Your text is sent to Google’s Gemini AI model, which reads it and picks out the
              values. Gemini doesn’t calculate the answer.
            </p>
            <p>
              Problems may be saved to help improve the engine. A saved problem has no name, account
              or exact time attached, and emails, phone numbers, links and ID numbers are removed
              first. Only the engine’s admins can read saved problems, and they are deleted after 90
              days.
            </p>
          </>
        ),
      },
      {
        q: "Should I put personal details in a problem?",
        a: (
          <p>
            No. A name written in the middle of a problem can stay in the saved text, so leave out
            names and anything else personal.
          </p>
        ),
      },
    ],
  },
];

/** The public help page at /help: short answers, grouped, with a contents list on top. */
export default function HelpPage() {
  usePageTitle("Help");
  return (
    <div className={styles.shell}>
      <header className={styles.top}>
        <Link to="/" className={styles.wordmark}>
          {PRODUCT}
        </Link>
        <nav aria-label="Help" className={styles.nav}>
          <Link to="/app">Open the app</Link>
        </nav>
      </header>

      <main className={styles.main}>
        <h1 className={styles.title}>Help</h1>
        <p className={styles.lead}>Short answers to the questions people ask most.</p>

        <nav aria-label="On this page" className={styles.contents}>
          <ul>
            {GROUPS.map((g) => (
              <li key={g.id}>
                <a href={`#${g.id}`}>{g.title}</a>
              </li>
            ))}
          </ul>
        </nav>

        {GROUPS.map((g) => (
          <section key={g.id} id={g.id} className={styles.group} aria-labelledby={`${g.id}-title`}>
            <h2 id={`${g.id}-title`} className={styles.groupTitle}>
              {g.title}
            </h2>
            {g.items.map((item) => (
              <div key={item.q} className={styles.item}>
                <h3 className={styles.question}>{item.q}</h3>
                <div className={styles.answer}>{item.a}</div>
              </div>
            ))}
          </section>
        ))}
      </main>
    </div>
  );
}
