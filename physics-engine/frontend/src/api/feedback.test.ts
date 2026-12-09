import type { SupabaseClient } from "@supabase/supabase-js";
import { describe, expect, it, vi } from "vitest";
import { FeedbackError, REASONS, supabaseFeedback } from "./feedback.ts";
import type { Feedback } from "./feedback.ts";

function client(error: { code?: string; message: string } | null = null) {
  const rpc = vi.fn(async () => ({ data: null, error }));
  return { rpc, store: supabaseFeedback({ rpc } as unknown as SupabaseClient) };
}

const no: Feedback = {
  helpful: false,
  reason: "wrong_answer",
  verification: "needs_review",
  mode: "tutor",
  card_id: "MECH-DYN-ATWOOD",
};

describe("supabaseFeedback", () => {
  it("calls submit_answer_feedback with the migration's argument names", async () => {
    const { rpc, store } = client();
    await store.send(no);
    expect(rpc).toHaveBeenCalledWith("submit_answer_feedback", {
      p_helpful: false,
      p_reason: "wrong_answer",
      p_verification: "needs_review",
      p_mode: "tutor",
      p_card_id: "MECH-DYN-ATWOOD",
    });
  });

  it("never sends a reason with 'helpful' (the database would refuse it)", async () => {
    const { rpc, store } = client();
    await store.send({ ...no, helpful: true });
    expect(rpc).toHaveBeenCalledWith(
      "submit_answer_feedback",
      expect.objectContaining({ p_reason: null }),
    );
  });

  it.each([
    [{ code: "P0001", message: "feedback_limit" }, "a lot of feedback today"],
    [{ code: "42501", message: "permission denied" }, "Sign in again"],
    [{ code: "28000", message: "sign in to send feedback" }, "Sign in again"],
    [{ code: "22023", message: "invalid feedback" }, "couldn’t be sent"],
  ])("turns %o into a message for the student", async (error, text) => {
    const { store } = client(error);
    const sent = store.send(no);
    await expect(sent).rejects.toBeInstanceOf(FeedbackError);
    await expect(sent).rejects.toThrow(text);
  });

  it("lists the same reasons as the migration's check, in order", () => {
    // Keep in step with supabase/migrations/20261210120000_answer_feedback.sql.
    expect(REASONS).toEqual(["wrong_answer", "misread_problem", "hard_to_follow", "not_covered"]);
  });
});
