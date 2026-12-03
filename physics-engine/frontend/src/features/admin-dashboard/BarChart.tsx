import { useEffect, useRef } from "react";
import { Link, useNavigate } from "react-router";
import { DEFAULT_LABELS } from "../../design/components/verification.ts";
import { createBarChart } from "./chartjs.ts";
import type { ChartRow } from "./chartRows.ts";
import { readChartColors, useThemeVersion } from "./theme.ts";
import styles from "./charts.module.css";

const ROW_HEIGHT = 34;
const CHROME_HEIGHT = 70; // legend + axis

/**
 * Horizontal bars, each split by verification badge. The canvas is for sighted mouse users;
 * the same numbers are in a table under it (links included), which screen readers and keyboard
 * users can open. Clicking a bar that has an href opens the problem logs page, filtered.
 */
export function BarChart({ title, rows }: { title: string; rows: ChartRow[] }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const navigate = useNavigate();
  const themeVersion = useThemeVersion();
  const clickable = rows.some((r) => r.href);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const c = readChartColors();
    const series = [
      { key: "verified", color: c.verified },
      { key: "needs_review", color: c.review },
      { key: "unverified", color: c.unverified },
    ] as const;
    const chart = createBarChart(canvas, {
      type: "bar",
      data: {
        labels: rows.map((r) => r.label),
        datasets: series.map((s) => ({
          label: DEFAULT_LABELS[s.key],
          data: rows.map((r) => r[s.key]),
          backgroundColor: s.color,
          borderWidth: 0,
        })),
      },
      options: {
        indexAxis: "y",
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        scales: {
          x: {
            stacked: true,
            beginAtZero: true,
            ticks: { color: c.text, precision: 0 },
            grid: { color: c.grid },
          },
          y: { stacked: true, ticks: { color: c.text }, grid: { display: false } },
        },
        plugins: { legend: { position: "bottom", labels: { color: c.text } } },
        onClick: (_event, elements) => {
          const href = rows[elements[0]?.index ?? -1]?.href;
          if (href) navigate(href);
        },
        onHover: (event, elements) => {
          const target = event.native?.target;
          if (target instanceof HTMLElement) {
            target.style.cursor = elements.length && clickable ? "pointer" : "default";
          }
        },
      },
    });
    return () => chart?.destroy();
  }, [rows, navigate, themeVersion, clickable]);

  return (
    <figure className={styles.chart}>
      <div
        className={styles.canvasBox}
        style={{ height: rows.length * ROW_HEIGHT + CHROME_HEIGHT }}
      >
        <canvas
          ref={canvasRef}
          role="img"
          aria-label={`${title}. The same numbers are in the table below.`}
        />
      </div>
      <details className={styles.tableToggle}>
        <summary>Show as a table</summary>
        <table className={styles.table}>
          <caption className="visually-hidden">{title}</caption>
          <thead>
            <tr>
              <th scope="col">{clickable ? "Opens the problem logs" : "Value"}</th>
              <th scope="col">{DEFAULT_LABELS.verified}</th>
              <th scope="col">{DEFAULT_LABELS.needs_review}</th>
              <th scope="col">{DEFAULT_LABELS.unverified}</th>
              <th scope="col">Total</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.label}>
                <th scope="row">{r.href ? <Link to={r.href}>{r.label}</Link> : r.label}</th>
                <td>{r.verified}</td>
                <td>{r.needs_review}</td>
                <td>{r.unverified}</td>
                <td>{r.total}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
