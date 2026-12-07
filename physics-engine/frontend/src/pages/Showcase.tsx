import { Fragment, useId } from "react";
import { VerificationBadge } from "../design/components/Badge.tsx";
import { SHOWCASE } from "./showcase.ts";
import type { ShowcaseExample } from "./showcase.ts";
import styles from "./LandingPage.module.css";

/**
 * Three real results, one per kind of outcome. Same "answer sheet" as the hero, with its
 * edge in the color of its badge. Static: no KaTeX, no diagrams, no server calls.
 */
export function Showcase({ examples = SHOWCASE }: { examples?: ShowcaseExample[] }) {
  const prefix = useId();
  return (
    <ul className={styles.showcase} role="list">
      {examples.map((ex) => {
        const askedId = `${prefix}-${ex.id}`;
        return (
          <li key={ex.id}>
            <article className={styles.sheet} data-state={ex.state} aria-labelledby={askedId}>
              <p id={askedId} className={styles.asked}>
                {ex.asked}
              </p>
              <p className={styles.problem}>{ex.problem}</p>
              <VerificationBadge state={ex.state} />

              {ex.answers && (
                <dl className={styles.answers}>
                  {ex.answers.map((a) => (
                    <div key={a.symbol}>
                      <dt>{a.label}</dt>
                      <dd>
                        <var>{a.symbol}</var> = {a.value}
                      </dd>
                    </div>
                  ))}
                </dl>
              )}

              {ex.hints && (
                <>
                  <ol className={styles.hints}>
                    {ex.hints.shown.map((h) => (
                      <li key={h}>{h}</li>
                    ))}
                  </ol>
                  <p className={styles.check}>
                    {ex.hints.total - ex.hints.shown.length} more steps; the worked result comes
                    last.
                  </p>
                </>
              )}

              <p className={styles.readLine}>
                Read from the problem:{" "}
                {ex.read.map((r, i) => (
                  <Fragment key={`${r.symbol}-${i}`}>
                    {i > 0 && ", "}
                    <var>{r.symbol}</var> from “{r.phrase}”
                  </Fragment>
                ))}
              </p>
              <p className={styles.check}>{ex.note}</p>
            </article>
          </li>
        );
      })}
    </ul>
  );
}
