# One-time TEST checkpoint (2026-12-13)

The engine was frozen at `d35a658` (tag `engine-freeze-2026-12-13`, 62 cards) and run
once on the 55 TEST problems in `eval/split_test.txt` (39 Classical Mechanics, 16 Classical
Electromagnetism), none of which had been opened before. The plain model ran on the same 55. Same
model on both sides (`gemini-3.1-flash-lite`, free tier, temperature 0), same scorer as the
DEV run (`eval/dev_results_2026-12-13.md`). Problem text is not committed (CC-BY-NC-SA).

These numbers are final for this split. The TEST split is now spent as a held-out set:
fixes made after reading these results can't be measured on it again.

## Result

| | Engine | Plain model |
|---|---|---|
| Answered | 5 of 55 (5 Verified, 0 Needs review) | 55 (49 gradable) |
| Verified / answer matches the key | 2 of 5 | 33 of 49 (67%) |
| Verified / answer does not match the key | 3 of 5 | 16 of 49 |
| Declined: no card / missing knowns | 15 / 35 | — |

On the 50 problems the engine declined, the plain model was right 29 times, wrong 15, not
gradable 6. On the 5 the engine Verified, the plain model was right 4 times, wrong once.

## The three Verified answers that miss the key

| ID | Card | Engine | Key | What happened |
|---|---|---|---|---|
| CM-2210 | WAVE-ECHO-BEAT | 3.19 Hz | 3 Hz | The key is rounded to one significant figure; 3.19 Hz is the value the formula gives (the plain model also gave 3.19). Outside the scorer's 2% tolerance. |
| CM-1637 | SHM-CRITICAL-DAMPING | 8 | 4 | **Wrong.** The problem fixes the damped frequency as a ratio of the undamped one. The parse left the ratio out, and the engine answered with critical damping. The unused-value rule only counts numbers with units, so a bare ratio was not flagged. |
| CE-93 | EM-IND-SOLENOID | 0.0197 H | 3.94e4 J | **Wrong question.** The problem asks for the stored energy; the parse asked for the inductance. The inductance is right, but it answers a different question. The given current was parsed and then not used by the card. |

So, on problems nobody had looked at, **2 of the engine's 5 Verified answers were wrong**
(3 by the key). On DEV it had been 0 (1 by the key). The DEV result was partly tuned on DEV;
this one was not.

## What this says

- **Coverage on unseen problems is low:** 5 of 55 answered (DEV: 28 of 83 after tuning).
  Most declines are parses missing a value a card needs (35).
- **Verified is not yet safe enough to trust on unseen problems.** Both real failures share a
  shape the existing rules miss:
  1. a stated relation that isn't a number with a unit (a ratio) is dropped from the parse;
  2. the parse asks for a different quantity than the problem does, and a parsed known goes
     unused by the card.
- Possible follow-ups, each a candidate Needs-review rule (to be checked on DEV and the
  battery, not on TEST): flag a Verified answer when a parsed known goes unused by the card;
  flag when the problem's question word ("energy", "charge", "time") doesn't match the
  asked variable's quantity; count bare ratios ("√3/2 times", "half of") as given values.

## Follow-up: the three rules, built after the checkpoint

Built and tested on DEV and the battery only. They are **not** scored on TEST, which is spent.

| CI check | Catches | DEV cost (correct Verified moved) | Battery parses flagged |
|---|---|---|---|
| `card used every parsed value` | a value the problem gives and the parse read, but the solved card doesn't use (the CE-93 shape: current given, inductance answered) | 0 of 16 | 0 of 23 |
| `question asks for the solved quantity` | the question asks for one kind of quantity (energy) and the engine solved for another (an inductance) | 0 of 16 | 0 of 23 |
| `stated ratios count as given` | a stated ratio ("0.6 times the undamped frequency") that no parsed value uses (the CM-1637 shape) | 0 of 16 | 0 of 23 |

Each failure shape is tested on synthetic problems in our own wording: Needs review with
the answer still shown, the corrected parse Verified, and 4 or more quiet counter-cases. A
mutation test confirms each check fails when its rule is switched off. On the DEV replay no
outcome changed: these rules add no false alarms there, and they also don't catch any DEV
error, because none of the wrong DEV answers had these shapes. Whether they hold up on new
problems needs a new held-out set.
