# First end-to-end measurement on the UGPhysics DEV split (2026-12-13)

Engine and a plain model on the same 83 frozen DEV problems (`eval/split_dev.txt`), same
parser model, same scorer (`eval/answer_match.py`: 2% tolerance, the benchmark's unit
converted to SI). TEST was not opened. Problem text is not committed (CC-BY-NC-SA); only IDs.

- Model: `gemini-3.1-flash-lite` (free tier), temperature 0, one call per problem per side.
- Engine: `eval/run_benchmark.py --ids eval/split_dev.txt --model gemini-3.1-flash-lite`.
- Plain model: `eval/baseline_ugphysics.py --ids eval/split_dev.txt --model gemini-3.1-flash-lite`
  (the model solves alone and boxes SI numbers or a LaTeX expression).
- Regraded from the saved replies with no new model calls.

## Result

| | Engine, as run | Engine, same replies after naming fixes | Plain model |
|---|---|---|---|
| Answered | 25 | 28 | 83 (70 gradable) |
| Verified, matches the key | 13 | 16 | — |
| Verified, does not match the key | 1 (CE-21) | 1 (CE-21) | — |
| Needs review: would match / would be wrong / not comparable | 7 / 3 / 1 | 7 / 3 / 1 | — |
| Plain answer matches the key | — | — | 53 of 70 (76%) |
| Plain answer wrong, shown with no warning | — | — | 17 |
| Declined: no card / missing knowns | 19 / 39 | 19 / 36 | — |

- **CE-21:** the dataset's printed answer (1.11e-11 C) is 10× off its own formula
  (Q = 4πε₀RV = 1.11e-10 C). The engine and the plain model both give 1.11e-10. Counted
  as a mismatch above because the key says so.
- **All 3 wrong answers the engine produced were badged Needs review**, not Verified:
  CM-1565 and CE-54 by the new `parse used every given quantity` rule (a value the problem
  gives was left out of the parse), CM-1583 by grounding (a cm-to-m slip).
- **On the 17 problems the engine Verified, the plain model got 15 right**, 1 wrong
  (CE-21, same key error), 1 not gradable. The engine's gain on DEV is not more right
  answers on the problems it covers; it is that it says which of its answers to trust,
  and declines the rest.
- **Coverage is the gap:** the engine answers 28 of 83. On the 55 it declined, the plain
  model was right 28 times, wrong 15, ungradable 12.
- **Naming fixes:** the "after" column replays the same saved replies through three
  rename rules added afterwards (CM-1566, CE-38, CE-246 now reach their cards; CI check
  `DEV parse names reach the card`). This is development on DEV, so it is not a
  held-out number.

## Known limits

- One model, one run. A stronger parser would change both columns.
- 13 plain answers could not be graded (symbolic answers the LaTeX reader could not read,
  or a number with a variable attached such as "1.1mg"). They are not counted as wrong.
- CM-1990 (plain model gave −17.37 for a speed of 17.4) is scored wrong on sign.
- Remaining engine declines that a card covers are model misreads, not naming: CM-1670,
  CM-1990, CM-2223, CM-2239, CE-87 (wrong quantity, missing value, or omitted harmonic).

## After DEV cards pass 4 (62 cards)

Seven more cards (CM-1573, CM-1600, CE-23, CE-519, CE-265, CE-30, CE-54) were added after
this run. Replaying the same saved replies through 62 cards changes nothing (Verified
16 + 1, Needs review 11, declined 55): the replies were written before those cards' names
were in the prompt's glossary, so they never use them. Only a fresh parse can show whether
the new cards are reached. Hand parses: 35/83 (not an accuracy number).

## Fresh parses of the six pass-4 problems (current prompt, 6 model calls)

Same model, today's prompt and glossary (which now include the pass-4 card names):

| ID | Outcome | Matches the key | Why not Verified |
|---|---|---|---|
| CE-265 | Needs review (was Verified) | yes | the open-circuit load `Y_term = 0` came from the words "open-circuited". It had been grounded only by the stray 0 in "0 ≤ t"; `word values need their words` now flags it |
| CM-1600 | Needs review | yes | the beat-counting time was taken from words, not a written number |
| CE-23 | Needs review | yes | the two coil angles were taken from words |
| CE-519 | Needs review | yes | a pulse amplitude the formula does not need was flagged by `card used every parsed value`. The pulse really is irrelevant here, so this is a false alarm of that rule |
| CM-1573 | declined | — | the parse gave no mode number for the clamped rod |
| CE-30 | declined | — | the parse gave the charge as a magnitude (`q_abs`), but the plane card needs the signed `q_near_plane`. Renaming it would assume a positive charge, so it is left declined |

Four of six now reach their card, and all four answers are right. All four go to Needs review
for the reasons shown. CE-265 was Verified at first; the word-value rule, added later the same
day, moved it to Needs review. The answer is right, but its zero was never written as a number.
Same saved replies, 0 model calls.
