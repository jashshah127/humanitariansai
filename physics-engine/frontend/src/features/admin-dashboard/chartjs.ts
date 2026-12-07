// Chart.js with only the parts the dashboard uses (horizontal bars, axes, tooltip, legend), so the
// bundle carries nothing else. In its own file so tests can replace it: jsdom has no canvas.
import {
  BarController,
  BarElement,
  CategoryScale,
  Chart,
  Legend,
  LinearScale,
  Tooltip,
} from "chart.js";
import type { ChartConfiguration } from "chart.js";

Chart.register(BarController, BarElement, CategoryScale, LinearScale, Tooltip, Legend);

export type BarConfig = ChartConfiguration<"bar", number[], string>;

export interface ChartHandle {
  destroy(): void;
}

/** null when the browser can't draw (no 2D canvas); the table below the chart still works. */
export function createBarChart(canvas: HTMLCanvasElement, config: BarConfig): ChartHandle | null {
  if (!canvas.getContext("2d")) return null;
  return new Chart(canvas, config);
}
