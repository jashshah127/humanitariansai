// "Was this helpful?" on answers: public.submit_answer_feedback().
//
// The database enforces the rules (migration 20261210120000_answer_feedback):
//   - signed-in users and guests may send; signed-out visitors are refused
//   - reason only with "not helpful", and only from REASONS below
//   - at most 100 clicks per account per day ('feedback_limit')
//   - rows hold no user id and no problem text, and only admins can read them
import type { SupabaseClient } from "@supabase/supabase-js";
import type { VerificationState } from "../design/components/verification.ts";
import { supabase } from "./supabase.ts";

/** Same values, in the same order, as the migration's check. */
export const REASONS = [
  "wrong_answer",
  "misread_problem",
  "hard_to_follow",
  "not_covered",
] as const;
export type Reason = (typeof REASONS)[number];

export const REASON_LABELS: Record<Reason, string> = {
  wrong_answer: "The answer is wrong",
  misread_problem: "It misread my problem",
  hard_to_follow: "Hard to follow",
  not_covered: "It didn’t cover my problem",
};

export interface Feedback {
  helpful: boolean;
  reason: Reason | null;
  verification: VerificationState;
  mode: "solve" | "tutor";
  card_id: string | null;
}

/** Why a send failed, worded for the student. */
export class FeedbackError extends Error {}

export interface FeedbackStore {
  send(f: Feedback): Promise<void>;
}

function toError(error: { code?: string; message: string }): FeedbackError {
  if (error.message === "feedback_limit") {
    return new FeedbackError("You’ve sent a lot of feedback today. Thanks! Try again tomorrow.");
  }
  // 42501: not signed in. 28000: signed in, but the session couldn't be read.
  if (error.code === "42501" || error.code === "28000") {
    return new FeedbackError("Sign in again to send feedback.");
  }
  return new FeedbackError("Your feedback couldn’t be sent. Try again.");
}

export function supabaseFeedback(client: SupabaseClient): FeedbackStore {
  return {
    async send(f) {
      const { error } = await client.rpc("submit_answer_feedback", {
        p_helpful: f.helpful,
        p_reason: f.helpful ? null : f.reason,
        p_verification: f.verification,
        p_mode: f.mode,
        p_card_id: f.card_id,
      });
      if (error) throw toError(error);
    },
  };
}

/** No Supabase settings in this build: the buttons say feedback isn't available. */
const unavailable: FeedbackStore = {
  send: () => Promise.reject(new FeedbackError("Feedback isn’t available here.")),
};

export const feedbackStore: FeedbackStore = supabase ? supabaseFeedback(supabase) : unavailable;
