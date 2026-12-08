# Test battery

A list of test cases that a person or an agent can follow against the live app, and a
results file for each run.

- `cases.json`: the cases. 62 in total:
  - 23 physics correctness (P)
  - 14 interface behavior (U)
  - 16 invalid input and edge cases (V)
  - 9 failure and recovery (F)
- `results/TEMPLATE.json`: copy it to `results/YYYY-MM-DD.json` for each run.

## Rules

1. **Expected answers come first.** Every physics answer was worked out independently
   (see `reference` in each case), not copied from the app. Never edit an expected value
   to match what the app shows.
2. **Pass means the observed result matches `pass_if`.** Clicking through the steps, or
   getting an answer of some kind, is not a pass. Record what you actually saw in
   `observed`, and attach a screenshot in `evidence`.
3. **Use the normal test account**, not a guest. Guests get 3 problems, which is why
   15 cases didn't run on Dec 7.
4. **Run `needs_decision` cases only after the decision is written in.** Currently:
   V003 (missing units), V004 (negative mass), V005 (negative time), V012 (faster than
   light).
5. **`mocked` cases (F001, F003, F004) can't be forced on the live app.** They run in the
   Playwright suite. Mark them `not_run` in a live run.
6. **If you change a case, bump `test_version`** in `cases.json`, so results from
   different versions aren't compared as if they were the same test.

## Known issues the battery will show

- **P020: the UGPhysics dataset answer is wrong by a factor of 10.** It says 1.11e-11 C;
  the correct value is 1.11e-10 C. The case uses the correct value.
- **P022: the dataset answer (3 Hz) is rounded to 1 significant figure.** The case uses
  3.19 Hz.
- **V002 is expected to fail today:** the counter says "1 characters over the limit".