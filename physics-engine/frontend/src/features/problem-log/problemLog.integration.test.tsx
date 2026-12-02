// Integration tests for the admin problem history.
//
// The REAL supabase-js client and the REAL store code (supabaseProblemLog) run here. Only
// the network is faked: the client is given a fetch that records each request and answers
// the way the database's REST API (PostgREST) would. So these tests prove what the browser
// SENDS and how the page handles each REPLY.
//
// What they don't prove: that the database itself refuses non-admins. That is
// eval/rls_tests.py, which runs against the local Supabase.
import { render, screen } from "@testing-library/react";
import { createClient } from "@supabase/supabase-js";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import {
  pickProblemLogStore,
  sampleProblemLog,
  supabaseProblemLog,
  TagEditError,
} from "../../api/problemLog.ts";
import type { LogEntry, ProblemLogStore, TagEdit } from "../../api/problemLog.ts";
import ProblemLogPage from "./ProblemLogPage.tsx";

// ---------------------------------------------------------------- fake database

const KEY = "test-publishable-key";

interface Recorded {
  method: string;
  url: URL;
  headers: Headers;
  body: unknown;
}

interface Reply {
  status?: number;
  body: unknown;
}

let clients = 0;

/** A real supabase-js client whose requests go to `answer` instead of the network. */
function fakeSupabase(answer: (req: Recorded) => Reply) {
  const requests: Recorded[] = [];
  const fetch = (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const href = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const req: Recorded = {
      method: (init?.method ?? "GET").toUpperCase(),
      url: new URL(href),
      headers: new Headers(init?.headers),
      body: typeof init?.body === "string" ? (JSON.parse(init.body) as unknown) : undefined,
    };
    requests.push(req);
    const { status = 200, body } = answer(req);
    return Promise.resolve(
      new Response(JSON.stringify(body), {
        status,
        headers: { "Content-Type": "application/json" },
      }),
    );
  };
  const client = createClient("http://supabase.test", KEY, {
    auth: {
      persistSession: false,
      autoRefreshToken: false,
      detectSessionInUrl: false,
      storageKey: `integration-test-${++clients}`, // one per client: no "multiple clients" warning
    },
    global: { fetch },
  });
  return { client, requests, store: supabaseProblemLog(client) };
}

/**
 * Rows as PostgREST returns them. When the client asks for a single object (its Accept
 * header), 0 or 2+ rows is a 406 "PGRST116" -- the client turns "0 rows" into null.
 */
function rows(req: Recorded, data: unknown[]): Reply {
  if ((req.headers.get("Accept") ?? "").includes("vnd.pgrst.object")) {
    return data.length === 1
      ? { body: data[0] }
      : {
          status: 406,
          body: {
            code: "PGRST116",
            details: `The result contains ${data.length} rows`,
            hint: null,
            message: "JSON object requested, multiple (or no) rows returned",
          },
        };
  }
  return { body: data };
}

/** A database error as PostgREST sends it. */
function dbError(status: number, code: string, message: string): Reply {
  return { status, body: { code, details: null, hint: null, message } };
}

const describeReq = (r: Recorded) => `${r.method} ${r.url.pathname}`;

// ---------------------------------------------------------------- fixtures

/** Every column the history pages read. If the store stops asking for one, a test fails. */
const COLUMNS = [
  "id",
  "problem_text",
  "redactions",
  "topic",
  "subtopic",
  "grade_level",
  "difficulty",
  "verification",
  "tag_model",
  "tag_source",
  "needs_review",
  "review_reason",
  "matched_card",
  "tags_edited_by",
  "tags_edited_at",
  "created_at",
];

const ROW: LogEntry = {
  id: "11111111-1111-4111-8111-111111111111",
  problem_text: "Two blocks of 4 kg and 6 kg hang from a frictionless pulley. Find a.",
  redactions: 0,
  topic: "Mechanics",
  subtopic: "Dynamics",
  grade_level: "intro_undergrad",
  difficulty: "easy",
  verification: "verified",
  tag_model: "gemini-3.6-flash",
  tag_source: "engine_card",
  needs_review: true,
  review_reason: "model said E&M / Circuits",
  matched_card: "MECH-DYN-ATWOOD",
  tags_edited_by: null,
  tags_edited_at: null,
  created_at: "2026-11-30T15:00:00Z",
};

const EDIT: TagEdit = {
  topic: "Mechanics",
  subtopic: "Dynamics",
  grade_level: "high_school",
  difficulty: "medium",
  needs_review: false,
  review_reason: "checked by hand",
};

/** What the database sends back after an admin edit: the trigger's stamps included. */
const SAVED: LogEntry = {
  ...ROW,
  ...EDIT,
  tag_source: "admin",
  tag_model: null,
  tags_edited_by: "22222222-2222-4222-8222-222222222222",
  tags_edited_at: "2026-12-01T10:00:00Z",
};

/** The error a failed tag save produces, or null if it saved. */
async function saveError(reply: Reply): Promise<unknown> {
  const { store } = fakeSupabase((req) => (req.method === "PATCH" ? reply : { body: [] }));
  return store.updateTags(ROW.id, EDIT).then(
    () => null,
    (e: unknown) => e,
  );
}

// ---------------------------------------------------------------- the store

describe("supabaseProblemLog, through the real supabase-js client", () => {
  it("isAdmin asks the database's own is_admin() function", async () => {
    const { store, requests } = fakeSupabase(() => ({ body: true }));
    await expect(store.isAdmin()).resolves.toBe(true);
    expect(requests.map(describeReq)).toEqual(["POST /rest/v1/rpc/is_admin"]);
    expect(requests[0]?.headers.get("apikey")).toBe(KEY);
  });

  it("isAdmin is false unless the database says exactly true", async () => {
    const { store } = fakeSupabase(() => ({ body: false }));
    await expect(store.isAdmin()).resolves.toBe(false);
  });

  it("isAdmin throws when the check fails, so the page shows an error, not admin", async () => {
    const { store } = fakeSupabase(() => dbError(500, "XX000", "database down"));
    await expect(store.isAdmin()).rejects.toThrow();
  });

  it("list asks for the newest 500 rows with exactly the columns the pages read", async () => {
    const { store, requests } = fakeSupabase((req) => rows(req, [ROW]));
    await expect(store.list()).resolves.toEqual([ROW]);
    expect(requests.map(describeReq)).toEqual(["GET /rest/v1/problems_log"]);
    const q = requests[0]?.url.searchParams;
    expect(q?.get("select")?.split(",")).toEqual(COLUMNS);
    expect(q?.get("order")).toBe("created_at.desc");
    expect(q?.get("limit")).toBe("500");
  });

  it("get asks for one row by id", async () => {
    const { store, requests } = fakeSupabase((req) => rows(req, [ROW]));
    await expect(store.get(ROW.id)).resolves.toEqual(ROW);
    expect(requests.map(describeReq)).toEqual(["GET /rest/v1/problems_log"]);
    expect(requests[0]?.url.searchParams.get("id")).toBe(`eq.${ROW.id}`);
  });

  it("get returns null when the row doesn't exist (or the caller can't read it)", async () => {
    const { store } = fakeSupabase((req) => rows(req, []));
    await expect(store.get(ROW.id)).resolves.toBeNull();
  });

  it("topics come from the topics table, ordered by topic then subtopic", async () => {
    const pairs = [{ topic: "Mechanics", subtopic: "Dynamics" }];
    const { store, requests } = fakeSupabase((req) => rows(req, pairs));
    await expect(store.topics()).resolves.toEqual(pairs);
    expect(requests.map(describeReq)).toEqual(["GET /rest/v1/topics"]);
    const q = requests[0]?.url.searchParams;
    expect(q?.get("select")).toBe("topic,subtopic");
    expect(q?.get("order")).toBe("topic.asc,subtopic.asc");
  });

  it("a tag save sends only the six editable columns, for that row only", async () => {
    const { store, requests } = fakeSupabase((req) => rows(req, [SAVED]));
    await expect(store.updateTags(ROW.id, EDIT)).resolves.toEqual(SAVED);
    expect(requests.map(describeReq)).toEqual(["PATCH /rest/v1/problems_log"]);
    const req = requests[0];
    expect(req?.url.searchParams.get("id")).toBe(`eq.${ROW.id}`);
    expect(req?.url.searchParams.get("select")?.split(",")).toEqual(COLUMNS);
    expect(Object.keys(req?.body as object).sort()).toEqual([
      "difficulty",
      "grade_level",
      "needs_review",
      "review_reason",
      "subtopic",
      "topic",
    ]);
    expect(req?.body).toEqual(EDIT);
  });

  it("a save that changed no rows (not an admin any more) is an error, never 'Saved'", async () => {
    // rows(req, []) answers the way PostgREST does for 0 rows, whichever shape the client
    // asked for (an empty list, or a 406 "0 rows" that the client turns into null).
    const { store } = fakeSupabase((req) =>
      req.method === "PATCH" ? rows(req, []) : { body: [] },
    );
    const e = await store.updateTags(ROW.id, EDIT).then(
      () => null,
      (err: unknown) => err,
    );
    expect(e).toBeInstanceOf(TagEditError);
    expect((e as Error).message).toMatch(/still an admin/);
  });

  it("an invalid topic pair (23503) or failed check (23514) gets the admin a clear message", async () => {
    for (const reply of [
      dbError(409, "23503", "violates foreign key constraint"),
      dbError(400, "23514", "violates check constraint"),
    ]) {
      const e = await saveError(reply);
      expect(e).toBeInstanceOf(TagEditError);
      expect((e as Error).message).toMatch(/allowed combination/);
    }
  });

  it("no privilege (42501) says only admins can change tags", async () => {
    const e = await saveError(dbError(403, "42501", "permission denied for table problems_log"));
    expect(e).toBeInstanceOf(TagEditError);
    expect((e as Error).message).toBe("Only admins can change tags.");
  });

  it("any other database error stays a plain error (the page shows its generic message)", async () => {
    const e = await saveError(dbError(500, "XX000", "something broke"));
    expect(e).toBeInstanceOf(Error);
    expect(e).not.toBeInstanceOf(TagEditError);
  });
});

// ---------------------------------------------------------------- which store the app uses

describe("pickProblemLogStore", () => {
  it("uses the real database by default", async () => {
    const { client, requests } = fakeSupabase(() => ({ body: true }));
    for (const source of [undefined, "supabase"]) {
      const store = pickProblemLogStore(source, client);
      expect(store.sample).toBeFalsy();
      await store.isAdmin();
    }
    expect(requests.map(describeReq)).toEqual([
      "POST /rest/v1/rpc/is_admin",
      "POST /rest/v1/rpc/is_admin",
    ]);
  });

  it("uses sample data only when asked for by name, and marks it as sample", async () => {
    const store = pickProblemLogStore("sample", null);
    expect(store.sample).toBe(true);
    expect((await store.list()).length).toBeGreaterThan(0);
  });

  it("with no Supabase settings, nobody is an admin and nothing loads (never sample data)", async () => {
    const store = pickProblemLogStore(undefined, null);
    expect(store.sample).toBeFalsy();
    await expect(store.isAdmin()).resolves.toBe(false);
    await expect(store.list()).rejects.toThrow("isn't connected");
  });
});

// ---------------------------------------------------------------- the page, end to end

function openPage(store: ProblemLogStore) {
  render(
    <MemoryRouter>
      <ProblemLogPage store={store} />
    </MemoryRouter>,
  );
}

describe("problem history page with the real client", () => {
  it("an admin sees the rows the database sent, each linking to its page", async () => {
    const { store } = fakeSupabase((req) =>
      req.url.pathname === "/rest/v1/rpc/is_admin" ? { body: true } : rows(req, [ROW]),
    );
    openPage(store);
    const link = await screen.findByRole("link", { name: ROW.problem_text });
    expect(link).toHaveAttribute("href", `/app/history/${ROW.id}`);
    expect(screen.queryByRole("note")).not.toBeInTheDocument(); // no sample-data banner
  });

  it("a non-admin sees 'Admins only' and the log is never requested", async () => {
    const { store, requests } = fakeSupabase((req) =>
      req.url.pathname === "/rest/v1/rpc/is_admin" ? { body: false } : rows(req, [ROW]),
    );
    openPage(store);
    expect(await screen.findByText("Admins only")).toBeInTheDocument();
    expect(requests.map(describeReq)).toEqual(["POST /rest/v1/rpc/is_admin"]);
  });

  it("sample data is labelled as sample data on the page", async () => {
    openPage(sampleProblemLog());
    expect(await screen.findByRole("note")).toHaveTextContent("Sample data");
  });
});
