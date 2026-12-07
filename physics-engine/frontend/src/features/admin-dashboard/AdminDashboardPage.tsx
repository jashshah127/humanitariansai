import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import { DashboardError, dashboardStore, lastDays } from "../../api/dashboard.ts";
import type { DashboardStore, DashboardSummary } from "../../api/dashboard.ts";
import { problemLogStore } from "../../api/problemLog.ts";
import type { ProblemLogStore } from "../../api/problemLog.ts";
import { Button } from "../../design/components/Button.tsx";
import { Select } from "../../design/components/Input.tsx";
import { AdminOnly } from "../problem-log/AdminOnly.tsx";
import { daysFromParams, daysToParams, RANGE_OPTIONS } from "./range.ts";
import type { RangeDays } from "./range.ts";
import { Breakdowns } from "./Breakdowns.tsx";
import { MostAsked } from "./MostAsked.tsx";
import styles from "./adminDashboard.module.css";

/**
 * /app/admin: totals over every logged problem in a date range (docs/admin-dashboard-design.md).
 * Admins only: AdminOnly shows a clear message to anyone else, and the database refuses them
 * anyway. Loaded lazily (router.tsx), so other users never download this page or its charts.
 */
export default function AdminDashboardPage({
  store = dashboardStore,
  accessStore = problemLogStore,
}: {
  store?: DashboardStore;
  /** Answers "is this user an admin?" -- the same check the history page uses. */
  accessStore?: ProblemLogStore;
}) {
  return (
    <AdminOnly store={accessStore} deniedText="The dashboard is for admins.">
      <Dashboard store={store} />
    </AdminOnly>
  );
}

type Load =
  | { status: "loading" }
  | { status: "denied" }
  | { status: "error" }
  | { status: "ready"; summary: DashboardSummary };

/** Share of the total, as a whole percent. */
const pct = (n: number, total: number) => (total > 0 ? Math.round((n * 100) / total) : 0);

function Dashboard({ store }: { store: DashboardStore }) {
  const [params, setParams] = useSearchParams();
  const days = daysFromParams(params);
  const [load, setLoad] = useState<Load>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let live = true;
    // The range is worked out here, not during render: "now" changes on every render, and a
    // new range each time would start a new request each time.
    store.summary(lastDays(days)).then(
      (summary) => {
        if (live) setLoad({ status: "ready", summary });
      },
      (e: unknown) => {
        console.error("[dashboard] summary failed", e);
        if (!live) return;
        setLoad({
          status: e instanceof DashboardError && e.kind === "denied" ? "denied" : "error",
        });
      },
    );
    return () => {
      live = false;
    };
  }, [store, days, attempt]);

  const changeRange = (next: RangeDays) => {
    setLoad({ status: "loading" });
    setParams(daysToParams(next), { replace: true });
  };

  return (
    <main className={styles.page}>
      <header className={styles.header}>
        <Link to="/app" className={styles.back}>
          ← Back to the workspace
        </Link>
        <h1 className={styles.title}>Dashboard</h1>
        <p className={styles.lead}>What is being asked, and how well the engine copes.</p>
      </header>

      <div className={styles.controls}>
        <Select
          label="Date range"
          value={String(days)}
          onChange={(e) => changeRange(Number(e.target.value) as RangeDays)}
        >
          {RANGE_OPTIONS.map((d) => (
            <option key={d} value={d}>
              Last {d} days
            </option>
          ))}
        </Select>
      </div>

      {load.status === "loading" && <p className={styles.status}>Loading…</p>}

      {load.status === "denied" && (
        <p className={styles.status}>
          The dashboard is for admins. <Link to="/app">Back to the workspace</Link>.
        </p>
      )}

      {load.status === "error" && (
        <div role="alert" className={styles.notice}>
          <p>The dashboard couldn’t be loaded. Check your connection and try again.</p>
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

      {load.status === "ready" && load.summary.total === 0 && (
        <p className={styles.status}>
          No problems were logged in the last {days} days. Try a longer range.
        </p>
      )}

      {load.status === "ready" && load.summary.total > 0 && (
        <>
          <Headline summary={load.summary} />
          <MostAsked
            store={store}
            days={days}
            total={load.summary.total}
            notEmbedded={load.summary.not_embedded}
          />
          <Breakdowns store={store} days={days} />
        </>
      )}
    </main>
  );
}

function Headline({ summary: s }: { summary: DashboardSummary }) {
  return (
    <section aria-labelledby="headline-title" className={styles.section}>
      <h2 id="headline-title" className={styles.sectionTitle}>
        Headline numbers
      </h2>
      <dl className={styles.stats}>
        <Stat label="Problems asked" value={s.total} />
        <Stat
          label="Verified"
          value={s.verified}
          share={pct(s.verified, s.total)}
          tone="verified"
        />
        <Stat
          label="Needs review"
          value={s.needs_review}
          share={pct(s.needs_review, s.total)}
          tone="review"
        />
        <Stat
          label="Unverified"
          value={s.unverified}
          share={pct(s.unverified, s.total)}
          tone="unverified"
        />
        <Stat label="Tagged" value={s.tagged} share={pct(s.tagged, s.total)} />
        <Stat label="Flagged for a person to check" value={s.awaiting_review}>
          {s.awaiting_review > 0 && (
            <Link to="/app/history?review=needs_review" className={styles.statLink}>
              Review them
            </Link>
          )}
        </Stat>
      </dl>
      <p className={styles.footnote}>
        These counts cover every problem in the range. The problem logs page shows only the newest
        500, across all dates, so its numbers can differ.
      </p>
    </section>
  );
}

function Stat({
  label,
  value,
  share,
  tone,
  children,
}: {
  label: string;
  value: number;
  /** Percent of all problems in the range. */
  share?: number;
  tone?: "verified" | "review" | "unverified";
  children?: ReactNode;
}) {
  return (
    <div className={styles.stat} data-tone={tone}>
      <dt className={styles.statLabel}>{label}</dt>
      <dd className={styles.statValue}>
        {value.toLocaleString()}
        {share !== undefined && <span className={styles.statShare}> ({share}%)</span>}
      </dd>
      {children && <dd className={styles.statExtra}>{children}</dd>}
    </div>
  );
}
