import { useEffect, useState } from "react";
import { Link } from "react-router";
import { lastDays, MEANING_MAX_ROWS } from "../../api/dashboard.ts";
import type { DashboardStore, MostAskedByCard, MostAskedByMeaning } from "../../api/dashboard.ts";
import { Button } from "../../design/components/Button.tsx";
import { preview } from "../problem-log/display.ts";
import { fetchCardNames } from "./cards.ts";
import type { CardNames } from "./cards.ts";
import type { RangeDays } from "./range.ts";
import pageStyles from "./adminDashboard.module.css";
import styles from "./mostAsked.module.css";

type Mode = "card" | "meaning";

type Load =
  | { status: "loading" }
  | { status: "error" }
  | { status: "card"; rows: MostAskedByCard[]; names: CardNames }
  | { status: "meaning"; rows: MostAskedByMeaning[] };

const times = (n: number) => (n === 1 ? "1 time" : `${n.toLocaleString()} times`);

/**
 * Section 2: what students ask most. Two views (docs/admin-dashboard-design.md, section 4):
 * by the formula card that solved it (exact, but solved problems only), or by meaning (groups
 * the same question in different words, solved or not, using the stored embeddings).
 */
export function MostAsked({
  store,
  days,
  total,
  notEmbedded,
  loadCardNames = fetchCardNames,
}: {
  store: DashboardStore;
  days: RangeDays;
  /** All problems in the range, from the headline numbers: tells us when grouping is capped. */
  total: number;
  /** Problems in the range with no embedding yet (headline numbers): left out of the groups. */
  notEmbedded: number;
  loadCardNames?: () => Promise<CardNames>;
}) {
  const [mode, setMode] = useState<Mode>("card");
  const [load, setLoad] = useState<Load>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let live = true;
    const range = lastDays(days);
    const fail = (e: unknown) => {
      console.error("[dashboard] most-asked failed", e);
      if (live) setLoad({ status: "error" });
    };
    if (mode === "card") {
      // Missing names aren't worth an error: the list falls back to the card ids.
      const names = loadCardNames().catch((e: unknown) => {
        console.warn("[dashboard] card names unavailable; showing ids", e);
        return {} as CardNames;
      });
      Promise.all([store.mostAskedByCard(range), names]).then(([rows, n]) => {
        if (live) setLoad({ status: "card", rows, names: n });
      }, fail);
    } else {
      store.mostAskedByMeaning(range).then((rows) => {
        if (live) setLoad({ status: "meaning", rows });
      }, fail);
    }
    return () => {
      live = false;
    };
  }, [store, days, mode, attempt, loadCardNames]);

  const switchTo = (next: Mode) => {
    if (next === mode) return;
    setLoad({ status: "loading" });
    setMode(next);
  };

  return (
    <section aria-labelledby="most-asked-title" className={pageStyles.section}>
      <h2 id="most-asked-title" className={pageStyles.sectionTitle}>
        Most asked
      </h2>

      <div className={styles.toggle} role="group" aria-label="Group problems">
        <Button
          variant={mode === "card" ? "primary" : "secondary"}
          size="sm"
          aria-pressed={mode === "card"}
          onClick={() => switchTo("card")}
        >
          By formula card
        </Button>
        <Button
          variant={mode === "meaning" ? "primary" : "secondary"}
          size="sm"
          aria-pressed={mode === "meaning"}
          onClick={() => switchTo("meaning")}
        >
          By meaning
        </Button>
      </div>

      <p className={pageStyles.status}>
        {mode === "card"
          ? "Counts only problems the engine solved with a formula card."
          : "Groups the same question asked in different words, solved or not."}
      </p>

      {load.status === "loading" && (
        <p className={pageStyles.status}>
          {mode === "meaning"
            ? "Grouping problems by meaning. This can take a few seconds…"
            : "Loading…"}
        </p>
      )}

      {load.status === "error" && (
        <div role="alert" className={pageStyles.notice}>
          <p>The most-asked list couldn’t be loaded.</p>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => {
              setLoad({ status: "loading" });
              setAttempt((n) => n + 1);
            }}
          >
            Try again
          </Button>
        </div>
      )}

      {load.status === "card" &&
        (load.rows.length === 0 ? (
          <p className={pageStyles.status}>
            No problems were solved with a formula card in this range.
          </p>
        ) : (
          <ol className={styles.list}>
            {load.rows.map((r) => (
              <li key={r.matched_card} className={styles.item}>
                <span className={styles.name}>{load.names[r.matched_card] ?? r.matched_card}</span>
                <span className={styles.meta}>
                  {r.topic ? `${r.topic} · ${r.subtopic ?? ""}` : "Not tagged"}
                </span>
                <span className={styles.count}>{times(r.total)}</span>
              </li>
            ))}
          </ol>
        ))}

      {load.status === "meaning" && (
        <>
          {load.rows.length === 0 ? (
            <p className={pageStyles.status}>No problems could be grouped in this range.</p>
          ) : (
            <ol className={styles.list}>
              {load.rows.map((g) => (
                <li key={g.representative_id} className={styles.item}>
                  <Link to={`/app/history/${g.representative_id}`} className={styles.name}>
                    {preview(g.example_text, 120)}
                  </Link>
                  <span className={styles.meta}>
                    {g.topic ? `${g.topic} · ${g.subtopic ?? ""}` : "Not tagged"}
                  </span>
                  <span className={styles.count}>{times(g.group_size)}</span>
                </li>
              ))}
            </ol>
          )}
          <p className={pageStyles.footnote}>
            {total > MEANING_MAX_ROWS &&
              `Only the newest ${MEANING_MAX_ROWS.toLocaleString()} of ${total.toLocaleString()} problems are grouped. `}
            {notEmbedded > 0 &&
              `${notEmbedded.toLocaleString()} ${notEmbedded === 1 ? "problem" : "problems"} without an embedding yet ${notEmbedded === 1 ? "is" : "are"} left out. `}
            Each line links to one example.
          </p>
        </>
      )}
    </section>
  );
}
