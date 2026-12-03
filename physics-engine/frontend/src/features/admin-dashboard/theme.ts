import { useEffect, useState } from "react";

// Chart.js draws on a canvas and can't read CSS variables, so the dashboard reads the colour
// tokens itself and redraws when light/dark changes (tokens.css: the system setting, or
// data-theme on <html>).

export interface ChartColors {
  verified: string;
  review: string;
  unverified: string;
  /** Axis labels and legend text. */
  text: string;
  /** Grid lines. */
  grid: string;
}

export function readChartColors(): ChartColors {
  const s = getComputedStyle(document.documentElement);
  const token = (name: string, fallback: string) => s.getPropertyValue(name).trim() || fallback;
  return {
    verified: token("--color-verified-border", "#1b6b2f"),
    review: token("--color-review-border", "#8a4b00"),
    unverified: token("--color-unverified-border", "#a32020"),
    text: token("--color-text-muted", "#6b6b6b"),
    grid: token("--color-border-subtle", "#e3e3e3"),
  };
}

/** A number that changes whenever light/dark changes, so charts know to redraw. */
export function useThemeVersion(): number {
  const [version, setVersion] = useState(0);
  useEffect(() => {
    const bump = () => setVersion((n) => n + 1);
    const media =
      typeof window.matchMedia === "function"
        ? window.matchMedia("(prefers-color-scheme: dark)")
        : null;
    media?.addEventListener("change", bump);
    const observer = new MutationObserver(bump);
    observer.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-theme"],
    });
    return () => {
      media?.removeEventListener("change", bump);
      observer.disconnect();
    };
  }, []);
  return version;
}
