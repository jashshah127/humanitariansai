import { useEffect, useMemo, useState } from "react";
import { lastDays } from "../../api/dashboard.ts";
import type { BreakdownRow, DashboardStore } from "../../api/dashboard.ts";
import { DIFFICULTIES, DIFFICULTY_LABELS, GRADES, GRADE_LABELS } from "../../api/problemLog.ts";
import { Button } from "../../design/components/Button.tsx";
import { BarChart } from "./BarChart.tsx";
import { coverageGapRows, orderedRows } from "./chartRows.ts";
import type { RangeDays } from "./range.ts";
import styles from "./adminDashboard.module.css";

type Load =
  | { status: "loading" }
  | { status: "error" }
  | {
      status: "ready";
      topics: BreakdownRow[];
      grades: BreakdownRow[];
      difficulties: BreakdownRow[];
    };

/**
 * Coverage gaps, then grade and difficulty (design sections 3 and 4). Loads on its own, so the
 * headline numbers show even if this part fails.
 */
export function Breakdowns({ store, days }: { store: DashboardStore; days: RangeDays }) {
  const [load, setLoad] = useState<Load>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let live = true;
    const range = lastDays(days);
    Promise.all([
      store.breakdown("topic", range),
      store.breakdown("grade_level", range),
      store.breakdown("difficulty", range),
    ]).then(
      ([topics, grades, difficulties]) => {
        if (live) setLoad({ status: "ready", topics, grades, difficulties });
      },
      (e: unknown) => {
        console.error("[dashboard] breakdowns failed", e);
        if (live) setLoad({ status: "error" });
      },
    );
    return () => {
      live = false;
    };
  }, [store, days, attempt]);

  // Same arrays between renders, so the charts only redraw when the data changes.
  const rows = useMemo(
    () =>
      load.status === "ready"
        ? {
            gaps: coverageGapRows(load.topics),
            grades: orderedRows(load.grades, GRADES, GRADE_LABELS),
            difficulties: orderedRows(load.difficulties, DIFFICULTIES, DIFFICULTY_LABELS),
          }
        : null,
    [load],
  );

  if (load.status === "loading") return <p className={styles.status}>Loading the charts…</p>;

  if (load.status === "error" || !rows) {
    return (
      <div role="alert" className={styles.notice}>
        <p>The charts couldn’t be loaded.</p>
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
    );
  }

  return (
    <>
      <section aria-labelledby="gaps-title" className={styles.section}>
        <h2 id="gaps-title" className={styles.sectionTitle}>
          Where the engine struggles
        </h2>
        <p className={styles.status}>
          Topics with the most unverified answers. Usually no formula card covers them, so new cards
          here help most. Click a bar to see those problems.
        </p>
        {rows.gaps.length === 0 ? (
          <p className={styles.status}>No unverified answers in this range.</p>
        ) : (
          <BarChart title="Topics with the most unverified answers" rows={rows.gaps} />
        )}
      </section>

      <section aria-labelledby="grade-title" className={styles.section}>
        <h2 id="grade-title" className={styles.sectionTitle}>
          By grade level
        </h2>
        <BarChart title="Problems by grade level" rows={rows.grades} />
      </section>

      <section aria-labelledby="difficulty-title" className={styles.section}>
        <h2 id="difficulty-title" className={styles.sectionTitle}>
          By difficulty
        </h2>
        <BarChart title="Problems by difficulty" rows={rows.difficulties} />
        <p className={styles.footnote}>
          Grade and difficulty are the AI tagger’s judgement. There are no agreed definitions yet.
        </p>
      </section>
    </>
  );
}
