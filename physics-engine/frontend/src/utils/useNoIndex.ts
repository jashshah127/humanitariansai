import { useEffect } from "react";

/**
 * Asks search engines not to index the page while it is shown. For pages behind a sign-in:
 * robots.txt already asks crawlers to skip /app, and this covers any that arrive anyway.
 */
export function useNoIndex() {
  useEffect(() => {
    const meta = document.createElement("meta");
    meta.name = "robots";
    meta.content = "noindex";
    document.head.appendChild(meta);
    return () => meta.remove();
  }, []);
}
