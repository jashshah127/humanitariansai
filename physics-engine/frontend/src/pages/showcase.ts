// The landing page's examples: three real engine results, one per kind of outcome.
//
// Produced by `python eval/make_showcase.py` (0 model calls): the reading step is fixed by
// hand, and everything after it -- formula, solve, checks, badge, hints -- is the engine's
// own output. Numbers are rounded for display; hint math is written as plain text so the
// landing page doesn't need KaTeX. Re-run the script after engine changes and update here.
//
// Rules: real results only, golden-set or made-up problems only (never UGPhysics text),
// and no claims the engine's own explanation doesn't make.
import type { VerificationState } from "../design/components/verification.ts";

export interface ShowcaseExample {
  id: string;
  /** What the student asked for, in plain words. */
  asked: string;
  problem: string;
  state: VerificationState;
  answers?: { label: string; symbol: string; value: string }[];
  /** The first rungs of the hint ladder, and how many rungs there are in total. */
  hints?: { shown: string[]; total: number };
  /** What the engine read from the problem, and the phrase it read it from. */
  read: { symbol: string; phrase: string }[];
  /** One line on what the engine did, from its own explanation. */
  note: string;
}

export const SHOWCASE: ShowcaseExample[] = [
  {
    id: "proton",
    asked: "Asked for the answer",
    problem:
      "A proton at 2e6 m/s enters a 0.5 T field perpendicular to its velocity. Find the radius and period of its circular path.",
    state: "verified",
    answers: [
      { label: "Radius", symbol: "r", value: "0.04176 m" },
      { label: "Period", symbol: "T", value: "1.312 × 10⁻⁷ s" },
    ],
    read: [
      { symbol: "v", phrase: "A proton at 2e6 m/s" },
      { symbol: "B", phrase: "a 0.5 T field" },
      { symbol: "m", phrase: "proton" },
      { symbol: "q", phrase: "proton" },
    ],
    note: "Checked three ways: the answers satisfy the equations, come out positive, and an independent second derivation agrees.",
  },
  {
    id: "incline",
    asked: "Asked for hints",
    problem:
      "A block slides down a 30 degree incline with kinetic friction coefficient 0.2. Starting from rest, find the acceleration and the speed after sliding 4 m.",
    state: "verified",
    hints: {
      shown: [
        "Start by listing what you’re given and what you’re solving for. Given: θ = 30°, μ = 0.2, d = 4. Find: a, v.",
        "This is a dynamics problem. The principle that applies here: block sliding down an incline with kinetic friction.",
        "Check the conditions before using it: the block only slides if tan θ > μ.",
      ],
      total: 7,
    },
    read: [
      { symbol: "θ", phrase: "a 30 degree incline" },
      { symbol: "μ", phrase: "kinetic friction coefficient 0.2" },
      { symbol: "v₀", phrase: "from rest" },
      { symbol: "d", phrase: "sliding 4 m" },
    ],
    note: "The answer is the last hint, so you work toward it one step at a time.",
  },
  {
    id: "out-of-scope",
    asked: "Asked about something the library doesn’t cover",
    problem: "A 0.5 kg mass on a spring with damping constant 1.2 kg/s. Find the damped frequency.",
    state: "unverified",
    read: [
      { symbol: "m", phrase: "A 0.5 kg mass" },
      { symbol: "c", phrase: "damping constant 1.2 kg/s" },
    ],
    note: "No formula in the library covers damped oscillation yet, so the engine gives no answer instead of guessing.",
  },
];
