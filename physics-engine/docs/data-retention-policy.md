# Data-retention policy: saved problems (`problems_log`)

What the Physics Engine keeps about the problems students solve, who can see it, how long it is kept, and how it
is deleted.

**Status (2026-12-07):** proposed. The team must agree the retention period before the clean-up job is applied to
the hosted project. Until then it runs only on local and test databases.

---

## 1. Why we keep anything

Admins use saved problems to see what students ask, which topics are common, and where the engine can't verify
answers yet (the admin dashboard and the problem-history page). Nothing is kept to identify or follow a student.

## 2. What is stored, and what is not

| Stored, for each solved problem | Never stored |
|---|---|
| The problem text, **cleaned first**: emails, phone numbers, web links and ID numbers are replaced with markers such as `[EMAIL]` | Who asked: no user ID, no account, no session ID |
| How many items were removed (`redactions`) | The exact time: only the hour |
| The answer's badge (Verified, Needs review, Unverified) | The student's own answer when grading |
| Topic, subtopic, grade, difficulty, the formula card used, and review flags | IP addresses, device or browser details |
| An embedding (a list of numbers capturing meaning) for "find similar problems" | |
| For admin tag edits: which admin edited, and when | |

**Known limit:** a name typed into a problem can stay in the text. A computer can't reliably tell a person's name
from a physics name ("Jane" vs "Newton"). This is why only admins can read the text.

## 3. Who can see it

- **Admins only**, enforced by the database's row-level security, not just by the website.
- Admins may correct tags and review flags; nobody can change the text, badge or time, or add or delete rows from
  a browser.
- The server writes rows with a server-only key that never reaches a browser.
- Dashboard numbers are counts only and never include problem text.

## 4. How long it is kept

- **Proposed: 90 days** from the hour it was saved. Long enough for monthly trends and for spotting problems the
  engine needs to learn; short enough that old questions don't build up.
- The period is a single setting (`public.data_retention`, between 7 and 3,650 days). Changing it is a one-line
  update by the database owner, not a code change.

## 5. How it is deleted

- A database job, **`purge-expired-problems`**, runs **every night at 03:30 UTC** and deletes every saved problem
  older than the retention period. It runs inside the database: nobody can trigger it, or change the period, from a
  browser.
- Deletion is permanent in the live database.
- **Backups:** any backup holds copies for as long as the backup is kept. Backups must be stored privately and be
  deleted on the same schedule or sooner (for example, keep backups for at most 14 days).

## 6. Third-party processing (AI)

- To solve a problem, the student's text is sent to Google's Gemini to read it. This already happens for every
  solve, saved or not.
- To tag and embed a saved problem, only the **cleaned** text is sent.
- On Gemini's free tier, Google may use what it receives to improve its products. A paid tier, where it doesn't,
  is recommended before real student use at scale.

## 7. What students are told

A short note near the problem box (frontend):

> *Problems are saved without your name or account to help improve the engine. Please don't include personal
> details.*

## 8. Requests to delete

No problem is linked to a person, so a single student's problems can't be looked up. A student who typed something
personal can ask an admin, who can find that problem by its text in the problem-history page; it can then be
removed by the database owner. In any case it is deleted automatically after the retention period.

## 9. Review

Review this policy whenever what we store changes, and at least once per term.

---

Implementation: migration `20261207150000_problems_log_retention.sql`. Tests: `eval/rls_tests.py`, "data retention
(nightly purge)".
