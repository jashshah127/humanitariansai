import styles from "./StatusPage.module.css";

/**
 * Shown while a page's code downloads, the first time a visitor opens that page directly
 * (pages load on demand; see lazyPage in router.tsx). Usually on screen for a moment only.
 */
export default function PageLoading() {
  return (
    <main className={styles.page}>
      <p role="status">Loading…</p>
    </main>
  );
}
