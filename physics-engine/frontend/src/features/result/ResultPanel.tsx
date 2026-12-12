import type { SolveResponse } from "../../api/types.ts";
import { Card } from "../../design/components/Card.tsx";
import { VerificationBadge } from "../../design/components/Badge.tsx";
import { normalizeVerification } from "../../design/components/verification.ts";
import { AnswerList } from "./AnswerList.tsx";
import { CandidateList } from "./CandidateList.tsx";
import { HintLadder } from "./HintLadder.tsx";
import { WhyPanel } from "./WhyPanel.tsx";
import { AnswerFeedback } from "./AnswerFeedback.tsx";
import type { FeedbackStore } from "../../api/feedback.ts";
import { Visualization } from "../visualization/Visualization.tsx";
import styles from "./result.module.css";

export interface ResultPanelProps {
  data: SolveResponse;
  /** True while a newer request is in flight; the old result stays visible but dimmed. */
  busy?: boolean;
  /** Shows "Was this helpful?" under the result. Off by default; the workspace turns it on. */
  feedback?: boolean;
  /** For tests: where feedback is sent. Defaults to Supabase. */
  feedbackStore?: FeedbackStore;
}

/**
 * Renders one /solve response.
 * The badge is rendered here, once, before anything else -- not inside the
 * per-mode views -- so there is no code path that shows an answer without it.
 * `route` is never rendered (contract: debug only).
 */
/**
 * The engine's Unverified badge says "AI reasoning, not symbolically checked": right for
 * Medhavy, which writes an AI answer under it, wrong here, where no answer is shown at all.
 * So this app words it for what the student actually sees. The engine is left as it is.
 */
export const UNVERIFIED_LABEL = "Unverified - not covered by the formula library yet";

export function ResultPanel({
  data,
  busy = false,
  feedback = false,
  feedbackStore,
}: ResultPanelProps) {
  const state = normalizeVerification(data.verification);
  const answer = data.answer && Object.keys(data.answer).length > 0 ? data.answer : null;
  const candidates = data.candidates ?? [];
  const hints = data.hints ?? [];
  const hasCandidates = candidates.length > 0;
  const hasHints = hints.length > 0;
  const outOfScope = data.needs_llm_completion && state === "unverified";
  // Only the badge would show. Say so instead of leaving an empty card.
  const nothingBack = !answer && !hasCandidates && !hasHints && !outOfScope;

  return (
    <Card>
      <article className={styles.result} data-state={state} aria-busy={busy}>
        <VerificationBadge
          state={data.verification}
          label={state === "unverified" ? UNVERIFIED_LABEL : data.badge}
        />

        {/* needs_review also sets needs_llm_completion, but the candidate list
            explains that case better than a generic notice would. */}
        {outOfScope && (
          <p className={styles.notice}>
            This problem is outside what the engine can check. Any answer you get for it elsewhere
            is still unverified.
          </p>
        )}
        {nothingBack && (
          <p className={styles.empty}>
            No answer came back for this problem. Try writing it out in full, with every number and
            its unit, or start from one of the examples above.
          </p>
        )}
        {answer && (
          <AnswerList answer={answer} latex={data.general_answer_latex} units={data.units} />
        )}

        {/* Draws nothing unless the answer is verified and a diagram exists for its card. */}
        {answer && <Visualization data={data} />}

        {hasCandidates && <CandidateList candidates={candidates} />}

        {hasHints && <HintLadder hints={hints} />}

        <WhyPanel
          formula_used={data.formula_used}
          assumptions={data.assumptions}
          sources={data.sources}
          formula_latex={data.formula_latex}
          general_answer_latex={data.general_answer_latex}
        />

        {data.explanation && <p className={styles.explanation}>{data.explanation}</p>}
        {/* Nothing to rate when only the badge came back. Hints mean the Hints view. */}
        {feedback && !nothingBack && (
          <AnswerFeedback
            verification={state}
            mode={hasHints ? "tutor" : "solve"}
            cardId={data.card_id ?? null}
            store={feedbackStore}
          />
        )}
        {import.meta.env.DEV && typeof data.latency_ms === "number" && (
          <p className={styles.debug}>dev only: {Math.round(data.latency_ms)} ms</p>
        )}
      </article>
    </Card>
  );
}
