# API contract: sign-in and the protected endpoints

What the frontend calls, what it sends, and what comes back, including every error it should handle.
For *why* it works this way (token checks, roles, RLS), see [auth-architecture.md](auth-architecture.md).

**Status (2026-12-09):** updated for guest access, `/similar`, the admin dashboard and the weekly digest. No keys or project URLs appear here.

---

## 1. Two services, two jobs

| Job | Who the browser talks to | How |
|---|---|---|
| Sign up, sign in, sign out, reset password, refresh the session | **Supabase Auth**, directly | `@supabase/supabase-js` (`frontend/src/api/supabase.ts`) |
| Solve, parse, grade, "who am I" | **`server.py`** | `fetch` with `Authorization: Bearer <access token>` |
| Admin dashboard numbers, problem history, "most asked" | **Supabase database**, directly | `supabase.rpc(...)` and `supabase.from("problems_log")`. Admins only, enforced by the database (section 6) |

`server.py` never sees a password and never issues a token. It only checks the token the browser sends.

---

## 2. Sign-in calls (browser → Supabase)

| Action | Call | On success |
|---|---|---|
| Sign up | `supabase.auth.signUp({ email, password, options: { emailRedirectTo } })` | Hosted project: email confirmation is **on**, so there is no session until the user clicks the link. Local stack: confirmation is off, session at once |
| Sign in | `supabase.auth.signInWithPassword({ email, password })` | `data.session` holds `access_token` and `refresh_token` |
| Sign out | `supabase.auth.signOut()` | `server.py` rejects the old token immediately (401) |
| Reset password | `supabase.auth.resetPasswordForEmail(email, { redirectTo })`, then `supabase.auth.updateUser({ password })` on return | — |
| Current token | `(await supabase.auth.getSession()).data.session?.access_token` | Read it **per request**: supabase-js refreshes it before it expires (60 min) |

`emailRedirectTo` and `redirectTo` must be in the project's allowed redirect URLs (local frontend and deployed site).

**Errors worth a specific message** (`error.code` from supabase-js):

| Code | Meaning | Suggested message |
|---|---|---|
| `invalid_credentials` | Wrong email or password | "Email or password is incorrect." |
| `email_not_confirmed` | Signed up but hasn't clicked the link | "Check your inbox to confirm your email." |
| `weak_password` | Password fails the project's rules | Show `error.message` |
| `over_email_send_rate_limit` | Built-in email sender limit reached | "Too many emails sent. Try again later." |

With email confirmation on, signing up with an email that **already has an account** may not return an error. Supabase
avoids revealing which emails are registered. Show the same "check your inbox" message either way.

---

## 3. Calling `server.py`

### 3.1 Every protected call

```
POST /solve                      (same for /parse, /grade; GET for /me)
Content-Type: application/json
Authorization: Bearer <access_token from the current Supabase session>
```

**Same origin only.** The server answers no `OPTIONS` (CORS preflight) requests, so a browser call from another
origin that carries `Authorization` will fail. This works because:
- **Production:** `server.py` serves the built frontend itself (`frontend/dist`), so it's one origin.
- **Development:** Vite on `:5173` forwards API paths to `server.py` on `:8000` (`frontend/vite.config.ts` → `server.proxy`).
  **Every endpoint must be in that list.** `/me` currently isn't, so add `"/me": api`.

### 3.2 Endpoints

| Method + path | Token | Body | Returns |
|---|---|---|---|
| `GET /health` | No | — | `{"status": "ok", "commit": "<deployed git SHA, or null locally>", ...}` |
| `GET /cards` | No | — | The formula cards (`id`, `name`, `topic`, `subtopic`, `solves_for`, `applies_when`) |
| `GET /stats` | No | — | Route split and latency summary |
| `GET /me` | **Yes** | — | Who is calling and their role (below) |
| `POST /solve` | **Yes** | `{"query": str, "session_id": str, "render": "solve" \| "tutor"}` | The solve result (`frontend/src/api/types.ts`, `engine/physics_mode_api.json`) |
| `POST /parse` | **Yes** | `{"query": str}` | `{"gradable": bool, "reason"?, "unknowns", "given", "parsed", "grounding"}` |
| `POST /grade` | **Yes** | `{"query": str, "parsed": <from /parse>, "student_answer": {name: number}}` | The grade result (now with `grounding`) |
| `POST /similar` | **Yes, admins only** | *(copy from `server.py`)* | Problems similar to the typed text. The server embeds the text, then calls `match_problems` with the admin's own sign-in |

`session_id` groups usage statistics for one browser tab. It is **not** a student identifier. Keep it a random id.

### 3.3 `GET /me`

```json
{"kind": "supabase", "id": "<uuid>", "email": "<email>", "role": "user",  "guest": false}
{"kind": "supabase", "id": "<uuid>", "email": "<email>", "role": "admin", "guest": false}
{"kind": "supabase", "id": "<uuid>", "email": null,      "role": null,    "guest": true}
{"kind": "minted",   "sub": "<subject>",                 "role": null,    "guest": false}
```

Call it after sign-in (and after a page reload with a saved session) to decide whether to show admin features.
`role` is read from the database on every call, so a promotion or demotion shows up on the next `/me`.
**Use the role for what to show, never as protection.** Admin data is protected by the database (RLS), whatever the UI shows.

### 3.4 Status codes

| Status | When | Body | What the UI should do |
|---|---|---|---|
| `200` | Success | Endpoint result | — |
| `200` with `"route": "error"` | `/solve` only: the engine failed (e.g. the AI provider is down) | `verification: "unverified"`, `explanation` = a student-safe message | Show it as an unverified answer with the message |
| `400` | Malformed body (e.g. `student_answer` not numbers) | `{"error": "<what is wrong>"}` | A bug in the request; show a generic message |
| `401` | No token, expired, forged or signed out | `{"error": "unauthorized: ..."}` | Send the user to `/login` |
| `404` | Unknown path | `{"error": "not found"}` | — |
| `403` | A guest has used their problems (`GUEST_PROBLEM_LIMIT`, default 3) or the day's guest cap (`GUEST_DAILY_CAP`, default 10) | `{"error": "<message>", "guest_limit": "guest_limit" \| "daily_limit"}` | Show `error` and point to sign-up |
| `429` | The shared AI-call limit (8 per minute, for everyone) is used up | `{"error", "retry_after_seconds"}` + `Retry-After` header | "Busy, try again in N seconds" |
| `503` | **Sign-in can't be checked** (Supabase unreachable), **role lookup failed** (`/me`), or `/parse`/`/grade` engine error | `{"error": "<student-safe message>"}` | **Show `error` as-is** and offer a retry. Not a sign-out: the session may be fine |

Order of checks:
- `/solve`, `/parse`, `/grade`: **rate limit → token → guest count → work**. A bad token can still get a 429 before a 401.
- `/similar`: **token → admin → rate limit → embed call**. Admin comes first so a non-admin can never use up the shared limit or trigger an AI call.

### 3.5 Grounding: was each number written in the problem? (added in contract 1.2.0)

The AI reads the numbers out of the problem; the server now checks each one it supplied against the text.
A value counts as written in the problem only if it matches a number there (within 1%), after the conversion
its written unit allows (`25 km` → 25000; a bare `5` never stands for 5000). Values the engine adds itself
(`g`, constants, "a proton", "from rest") and symbols are not checked.

`/solve`, `/parse` and `/grade` all return a new `grounding` field. Nothing else changed shape.

```json
"grounding": {
  "a":  {"origin": "model", "status": "grounded", "basis": "source"},
  "t":  {"origin": "model", "status": "not_grounded", "code": "off_by_power_of_ten"},
  "v0": {"origin": "named_object", "status": "exempt"}
}
```

When a value the formula **uses** is `not_grounded`:
- `/solve`: the answer is still shown, but under **Needs review** (`verification: "needs_review"`), and
  `explanation` ends with a reason naming the quantity, e.g. "the value used for t doesn't match any number written in the problem".
- `/parse`: `gradable: false`, and `reason` names the quantity.
- `/grade`: `assessment: "not_assessable"`, and `feedback` names the quantity.

A `not_grounded` value that no formula uses is listed in `grounding` but changes nothing.
The UI needs no change: it already shows `explanation`, `reason` and `feedback`.

`/grade` never reads grounding (or sources) from the browser. It checks `parsed.knowns` against `query` again
itself, so send the same `query` you sent to `/parse`.

---

## 4. What happens to a solved problem

When the server has `SUPABASE_SECRET_KEY` set, each `/solve` is also stored in `problems_log` for the admin dashboard:
- The text is cleaned first: emails, phone numbers, links and ID numbers are replaced. **Names are not removed.**
- There is no user id and no session id, and the time is rounded to the hour.
- Tagging (topic, subtopic, grade, difficulty) happens in the background. 
- Each stored problem is also given an embedding (one extra AI call per solve) for "most asked by meaning" and "find similar". A failed embedding leaves the problem out of both until it is filled in later.

The answer is never delayed by this. No response field changes. Until the data-governance question (Q6) is settled,
the UI should tell students not to include personal details in problems.

---

## 5. Admin data: problem log, similar problems and dashboard

All of this is **admins only, enforced by the database**. A non-admin gets an error (`42501`), not an empty list.
Call it with the signed-in admin's normal Supabase client (publishable key + their session), never a secret key.

### 5.1 Columns the history page can show (`problems_log`)
| Column | Meaning |
|---|---|
| `problem_text` | Cleaned text: emails, phones, links and ID numbers replaced (`[EMAIL]` …). **Names may remain** |
| `redactions` | How many items were replaced |
| `verification` | `verified` / `needs_review` / `unverified` (the answer's badge) |
| `topic`, `subtopic`, `grade_level`, `difficulty` | Tags; **empty while untagged** |
| `tag_source`, `tag_model` | `engine_card` (formula card), `llm` (AI) or `admin` (corrected by hand) |
| `needs_review`, `review_reason` | Flagged for an admin to look at |
| `matched_card` | The formula card that solved it, if any |
| `tags_edited_by`, `tags_edited_at` | Last admin tag edit |
| `created_at` | **Rounded to the hour** (privacy) |
| `embedding`, `embedding_model` | For search; **don't select `embedding`** (768 numbers per row, not for display) |

Admins may update only `topic`, `subtopic`, `grade_level`, `difficulty`, `needs_review`, `review_reason`.

### 5.2 How soon a row and its tags appear
The answer goes back to the student first. The row is saved a moment later, and the tags and embedding follow
within seconds, when the AI is available. On the free AI plan they can be missing for longer; `backfill.py` fills
them in later. So **always handle untagged rows** (show "Not tagged yet"), and rows without an embedding (no
"similar problems" for them yet).

### 5.3 "Similar problems" for one logged problem: no server needed
```js
const { data, error } = await supabase.rpc("similar_problems", {
  p_id: row.id, p_limit: 5, p_min_similarity: 0.75,
});
// data: [{ id, problem_text, topic, subtopic, verification, created_at, similarity }], nearest first
```
`similarity` is 0–1 (1 = same meaning). Errors: `22023` = the row has no embedding yet, or bad input; `42501` = not an admin.

### 5.4 Search by text: `POST /similar` (server)
```
POST /similar   (admin's Authorization: Bearer <access token>)
{"query": "two masses over a pulley", "limit": 5, "min_similarity": 0.75}
→ 200 {"results": [same fields as 5.3]}
```
`401` signed out · `403` not an admin · `400` bad input · `429` model-call limit · `503` AI or database unavailable.
The server cleans the text before the AI sees it. **Dev:** add `"/similar": api` to the Vite proxy.

### 5.5 Dashboard numbers
`supabase.rpc(name, { p_from, p_to, ... })`. Dates are ISO strings; the default is the last 30 days. They return counts only, never text.

| Function | Extra parameters | Returns |
|---|---|---|
| `dashboard_summary` | — | `total, verified, needs_review, unverified, tagged, untagged, awaiting_review` |
| `dashboard_breakdown` | `p_dimension`: `topic`, `subtopic`, `grade_level`, `difficulty` or `verification` | `[{value, total, verified, needs_review, unverified}]`, biggest first; empty tags appear as `"untagged"` |
| `dashboard_most_asked` | `p_limit` (1–100) | `[{matched_card, topic, subtopic, total}]`: names via `GET /cards` |
| `dashboard_most_asked_by_meaning` | `p_limit` (1–100), `p_min_similarity` (0.5–1, default 0.85), `p_max_rows` (default 1,000) | `[{representative_id, example_text, topic, subtopic, group_size}]`: near-duplicate problems grouped, solved or not. About 2 s for 1,000 problems |
| `dashboard_trend` | `p_bucket`: `day` or `week` (weeks start Monday, UTC; range ≤ 400 days) | `[{period_start, total, verified, needs_review, unverified}]`, every period including empty ones (zeros) |
| `dashboard_export` | — | `[{section, value, total, verified, needs_review, unverified}]`: summary rows, then topic, subtopic, grade_level and difficulty breakdowns. Ask for CSV (below) |

**CSV download** (for the manager): the same call, asking for CSV:
```js
const res = await fetch(`${SUPABASE_URL}/rest/v1/rpc/dashboard_export`, {
  method: "POST",
  headers: { apikey: SUPABASE_PUBLISHABLE_KEY, Authorization: `Bearer ${accessToken}`,
             "Content-Type": "application/json", Accept: "text/csv" },
  body: JSON.stringify({ p_from, p_to }),
});
const blob = new Blob([await res.text()], { type: "text/csv" });   // then offer it as a download
```
Every cell comes from a fixed list (topics, grade and difficulty values), never from typed text, so the file can't
carry spreadsheet formula injection.

**Unverified-spike alerts.** Every hour the database compares the last 24 hours with the previous 14 days.
If the Unverified share jumps by 20 points or more (with at least 10 problems in both periods), it adds a row to
`admin_alerts`. One alert per spike.
```js
const { data: alerts } = await supabase.from("admin_alerts")
  .select("id, created_at, message, recent_share, baseline_share")
  .is("acknowledged_at", null).order("created_at", { ascending: false });     // show as a banner
await supabase.from("admin_alerts")
  .update({ acknowledged_at: new Date().toISOString(), acknowledged_by: userId }).eq("id", alert.id);  // dismiss
const { data: status } = await supabase.rpc("dashboard_unverified_status");  // current numbers, for a small chart
```
Admins can read alerts and acknowledge them (only those two columns). Nobody can create, change or delete them
from a browser.

### 5.6 Weekly digest
A short summary of last week's numbers, written once a week by `digest.py` (`docs/weekly-digest.md`).
```ts
const { data } = await supabase.from("admin_digests")
  .select("week_start, week_end, summary, source").order("week_start", { ascending: false }).limit(1);
// summary: plain sentences, then highlight lines starting with "- "; source: "ai" or "plain"
```
Admins only; read-only from a browser.

### 5.7 Limits
- The live site saves nothing until the server's secret key is set on Render.
- Grade and difficulty have no agreed definitions yet; they're the AI's own judgement.
- Each solve uses 3 AI calls (read, tag, embed) on the free plan.

## 6. Frontend checklist

- [x] Add `"/me": api` to the Vite proxy (`frontend/vite.config.ts`).
- [ ] If the frontend calls `/similar`, add `"/similar": api` to the Vite proxy.
- [x] Admin features (Problem logs, Dashboard) shown only when the admin check passes; the database refuses non-admins anyway.
- [ ] Read the access token from `supabase.auth.getSession()` for each request, not once at sign-in.
- [ ] On `401`: clear any saved state and redirect to `/login`.
- [ ] On `503`: show the server's `error` text with a retry button. Don't sign the user out.
- [ ] After sign-in: call `GET /me` and show admin features only when `role === "admin"`.
- [ ] Optional: a short note near the problem box: "Don't include personal details."
- [x] Opening `/login`, `/signup` or `/reset-password` directly on the deployed server works (SPA deep links,
      fixed by the frontend lead; checked on the live site on 8 Dec).

## 7. Admin database functions (browser → Supabase)

Called with `supabase.rpc(name, args)` and the user's own sign-in. Every function first checks
`is_admin()` and runs with the caller's permissions, so a non-admin gets an error, never empty numbers.
Signed-out visitors can't call them at all.

| Function | Args | Returns |
|---|---|---|
| `dashboard_summary` | `p_from`, `p_to` | One row: `total`, `verified`, `needs_review`, `unverified`, `tagged`, `untagged`, `awaiting_review` |
| `dashboard_breakdown` | `p_dimension` (`topic`, `subtopic`, `grade_level`, `difficulty`, `verification`), `p_from`, `p_to` | Rows: `value`, `total`, `verified`, `needs_review`, `unverified`. Empty values come back as `"untagged"` |
| `dashboard_most_asked` | `p_from`, `p_to`, `p_limit` (1–100) | Rows: `matched_card`, `topic`, `subtopic`, `total`. Card names come from `GET /cards` |
| `dashboard_most_asked_by_meaning` | `p_from`, `p_to`, `p_limit`, `p_min_similarity` (0.5–1, default 0.85), `p_max_rows` (default 1000) | Rows: `representative_id`, `example_text`, `topic`, `subtopic`, `group_size`. Only problems with an embedding, newest `p_max_rows` only |
| `similar_problems` | `p_id`, `p_limit` (1–50), `p_min_similarity` (default 0.75) | Rows: `id`, `problem_text`, `topic`, `subtopic`, `verification`, `created_at`, `similarity` |
| `match_problems` | `p_embedding` (768 numbers), `p_limit`, `p_min_similarity`, `p_exclude` | Same as `similar_problems`. Called by the server for `/similar` |

Dates are `[p_from, p_to)`, default the last 30 days. `created_at` is rounded to the hour.

| Error code | Meaning | What the UI should do |
|---|---|---|
| `42501` | Not an admin, or not signed in | Show "Admins only" |
| `22023` | A bad argument (range, dimension, limit) | A bug in the page: show a generic error, log the message |

`dashboard_most_asked_by_meaning` compares the newest `p_max_rows` problems with each other only, so its time
is capped however many problems exist (load test: 1.6 s at 10,000 problems, 1.8 s at 50,000; see
`docs/load-test.md`). Keep `p_max_rows` at 1000. Supabase stops requests that run longer than 8 seconds.
