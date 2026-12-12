import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { SolveResponse } from "../../api/types.ts";
import { ResultPanel } from "./ResultPanel.tsx";

const verified: SolveResponse = {
  verification: "verified",
  badge: "Verified - solved symbolically",
  needs_llm_completion: false,
  explanation: "",
  route: "deterministic_script",
  card_id: "MECH-DYN-ATWOOD",
  answer: { a: 1.96, T: 47.04 },
};

describe("ResultPanel units", () => {
  it("prints each answer value with its unit", () => {
    render(<ResultPanel data={{ ...verified, units: { a: "m/s^2", T: "N" } }} />);
    const list = screen.getByRole("list", { name: "Answer" });
    expect(list).toHaveTextContent("a = 1.96 m/s²");
    expect(list).toHaveTextContent("T = 47.04 N");
  });

  it("prints each candidate's values with their units", () => {
    const data = {
      ...verified,
      verification: "needs_review",
      answer: null,
      candidates: [{ principle: "P", applies_when: "W", answer: { R: 10 }, units: { R: "ohm" } }],
    };
    render(<ResultPanel data={data} />);
    expect(screen.getByText(/^Gives:/)).toHaveTextContent("R = 10 Ω");
  });
});
