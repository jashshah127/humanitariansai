import { act, fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { FeedbackError } from "../../api/feedback.ts";
import type { Feedback, FeedbackStore } from "../../api/feedback.ts";
import type { SolveResponse } from "../../api/types.ts";
import { axeIssues } from "../../test/axe.ts";
import { AnswerFeedback } from "./AnswerFeedback.tsx";
import { ResultPanel } from "./ResultPanel.tsx";

function recorder(fail?: Error) {
  const sent: Feedback[] = [];
  const store: FeedbackStore = {
    send: vi.fn(async (f: Feedback) => {
      if (fail) throw fail;
      sent.push(f);
    }),
  };
  return { store, sent };
}

const click = async (name: string) => {
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name }));
  });
};

function renderIt(store: FeedbackStore) {
  return render(
    <AnswerFeedback verification="verified" mode="solve" cardId="MECH-DYN-ATWOOD" store={store} />,
  );
}

describe("AnswerFeedback", () => {
  it("sends 'helpful' with the answer's label, mode and card, then thanks", async () => {
    const { store, sent } = recorder();
    renderIt(store);
    await click("Yes");
    expect(sent).toEqual([
      {
        helpful: true,
        reason: null,
        verification: "verified",
        mode: "solve",
        card_id: "MECH-DYN-ATWOOD",
      },
    ]);
    expect(screen.getByRole("status")).toHaveTextContent("Thanks for letting us know.");
    expect(screen.queryByRole("button", { name: "Yes" })).toBeNull();
  });

  it("asks why after 'No' and sends the reason picked", async () => {
    const { store, sent } = recorder();
    renderIt(store);
    await click("No");
    expect(store.send).not.toHaveBeenCalled(); // nothing goes until a reason or Skip
    await click("It misread my problem");
    expect(sent).toEqual([expect.objectContaining({ helpful: false, reason: "misread_problem" })]);
    expect(screen.getByRole("status")).toHaveTextContent("Thanks. This helps us fix it.");
  });

  it("lets the student skip the reason", async () => {
    const { store, sent } = recorder();
    renderIt(store);
    await click("No");
    await click("Skip");
    expect(sent).toEqual([expect.objectContaining({ helpful: false, reason: null })]);
  });

  it("sends once: no buttons are left after a send", async () => {
    const { store } = recorder();
    renderIt(store);
    await click("Yes");
    expect(screen.queryAllByRole("button")).toHaveLength(0);
    expect(store.send).toHaveBeenCalledTimes(1);
  });

  it("shows the store's message on failure, and retrying sends the same feedback", async () => {
    const failing = recorder(new FeedbackError("Sign in again to send feedback."));
    renderIt(failing.store);
    await click("No");
    await click("Hard to follow");
    expect(screen.getByRole("alert")).toHaveTextContent("Sign in again to send feedback.");

    await click("Try again");
    expect(failing.store.send).toHaveBeenCalledTimes(2);
    expect(vi.mocked(failing.store.send).mock.calls[1]?.[0]).toEqual(
      expect.objectContaining({ helpful: false, reason: "hard_to_follow" }),
    );
  });

  it("never shows a raw error to the student", async () => {
    const { store } = recorder(new Error("PGRST301 JWT expired"));
    renderIt(store);
    await click("Yes");
    expect(screen.getByRole("alert")).toHaveTextContent("Your feedback couldn’t be sent.");
    expect(screen.getByRole("alert")).not.toHaveTextContent("PGRST");
  });

  it("has no WCAG A/AA issues, before and after 'No'", async () => {
    const { store } = recorder();
    const { container } = renderIt(store);
    expect(await axeIssues(container)).toEqual([]);
    await click("No");
    expect(await axeIssues(container)).toEqual([]);
  });
});

const verified: SolveResponse = {
  verification: "verified",
  badge: "Verified - solved symbolically",
  needs_llm_completion: false,
  explanation: "",
  route: "deterministic_script",
  card_id: "MECH-DYN-ATWOOD",
  answer: { a: 1.96, T: 47.04 },
  formula_used: "Atwood machine",
};

describe("ResultPanel feedback", () => {
  it("is off unless asked for", () => {
    render(<ResultPanel data={verified} />);
    expect(screen.queryByText("Was this helpful?")).toBeNull();
  });

  it("sends mode 'solve' for an answer", async () => {
    const { store, sent } = recorder();
    render(<ResultPanel data={verified} feedback feedbackStore={store} />);
    await click("Yes");
    expect(sent[0]).toEqual(expect.objectContaining({ mode: "solve", card_id: "MECH-DYN-ATWOOD" }));
  });

  it("sends mode 'tutor' for hints", async () => {
    const { store, sent } = recorder();
    const hints = { ...verified, answer: null, hints: ["List what you're given."] };
    render(<ResultPanel data={hints} feedback feedbackStore={store} />);
    await click("Yes");
    expect(sent[0]).toEqual(expect.objectContaining({ mode: "tutor" }));
  });

  it("treats an unknown label as unverified, never verified", async () => {
    const { store, sent } = recorder();
    render(
      <ResultPanel
        data={{ ...verified, verification: "correct" }}
        feedback
        feedbackStore={store}
      />,
    );
    await click("Yes");
    expect(sent[0]?.verification).toBe("unverified");
  });

  it("isn't offered when only the badge came back", () => {
    const empty = { ...verified, answer: null, card_id: null };
    render(<ResultPanel data={empty} feedback />);
    expect(screen.queryByText("Was this helpful?")).toBeNull();
  });
});
