import { useId, useState } from "react";
import { feedbackStore, FeedbackError, REASONS, REASON_LABELS } from "../../api/feedback.ts";
import type { FeedbackStore, Reason } from "../../api/feedback.ts";
import { Button } from "../../design/components/Button.tsx";
import type { VerificationState } from "../../design/components/verification.ts";
import styles from "./feedback.module.css";

interface Props {
  verification: VerificationState;
  mode: "solve" | "tutor";
  cardId: string | null;
  store?: FeedbackStore;
}

type Step =
  | { kind: "ask" }
  | { kind: "why" } // "No" picked: offer the reasons, or send without one
  | { kind: "sending" }
  | { kind: "done"; helpful: boolean }
  | { kind: "failed"; message: string; retry: () => void };

/**
 * "Was this helpful?" under an answer. One answer, one send: after it goes, the buttons are
 * replaced by a thank-you, so a student can't send the same answer twice by accident.
 * The parent remounts it (key) for each new answer, which resets it.
 * "No" asks why in one optional step, from a fixed list: no free text, so nothing personal
 * can end up stored.
 */
export function AnswerFeedback({ verification, mode, cardId, store = feedbackStore }: Props) {
  const [step, setStep] = useState<Step>({ kind: "ask" });
  const questionId = useId();
  const whyId = useId();

  function send(helpful: boolean, reason: Reason | null) {
    setStep({ kind: "sending" });
    store.send({ helpful, reason, verification, mode, card_id: cardId }).then(
      () => setStep({ kind: "done", helpful }),
      (e: unknown) =>
        setStep({
          kind: "failed",
          message:
            e instanceof FeedbackError ? e.message : "Your feedback couldn’t be sent. Try again.",
          retry: () => send(helpful, reason),
        }),
    );
  }

  if (step.kind === "done") {
    return (
      <p className={styles.thanks} role="status">
        {step.helpful ? "Thanks for letting us know." : "Thanks. This helps us fix it."}
      </p>
    );
  }

  return (
    <section className={styles.feedback} aria-labelledby={questionId}>
      {step.kind !== "why" ? (
        <div className={styles.row}>
          <h2 id={questionId} className={styles.question}>
            Was this helpful?
          </h2>
          <Button
            variant="secondary"
            size="sm"
            disabled={step.kind === "sending"}
            onClick={() => send(true, null)}
          >
            Yes
          </Button>
          <Button
            variant="secondary"
            size="sm"
            disabled={step.kind === "sending"}
            onClick={() => setStep({ kind: "why" })}
          >
            No
          </Button>
        </div>
      ) : (
        <fieldset className={styles.why} aria-describedby={whyId}>
          <legend id={questionId} className={styles.question}>
            What went wrong?
          </legend>
          <p id={whyId} className={styles.hint}>
            Optional. Pick the closest one.
          </p>
          <div className={styles.reasons}>
            {REASONS.map((r) => (
              <Button key={r} variant="secondary" size="sm" onClick={() => send(false, r)}>
                {REASON_LABELS[r]}
              </Button>
            ))}
            <Button variant="ghost" size="sm" onClick={() => send(false, null)}>
              Skip
            </Button>
          </div>
        </fieldset>
      )}
      {step.kind === "failed" && (
        <p className={styles.error} role="alert">
          {step.message}{" "}
          <button type="button" className={styles.retry} onClick={step.retry}>
            Try again
          </button>
        </p>
      )}
    </section>
  );
}
