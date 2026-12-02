import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router";
import { useAuth } from "./AuthContext.ts";
import { useNoIndex } from "../../utils/useNoIndex.ts";
import styles from "./auth.module.css";

/** Shows its children only to a signed-in user; everyone else goes to /login. */
export function RequireAuth({ children }: { children: ReactNode }) {
  useNoIndex(); // pages behind sign-in never belong in search results
  const { session, loading, configured } = useAuth();
  const location = useLocation();

  if (!configured) {
    return (
      <main className={styles.page}>
        <h1 className={styles.title}>Sign-in is unavailable</h1>
        <p className={styles.lead}>
          This site can’t sign anyone in right now. This is a problem with the site, not with your
          account.
        </p>
        {import.meta.env.DEV && (
          <p className={styles.devNote}>
            Dev: set VITE_SUPABASE_URL and VITE_SUPABASE_PUBLISHABLE_KEY in .env, then restart Vite.
          </p>
        )}
      </main>
    );
  }
  if (loading) {
    return (
      <main className={styles.page}>
        <p className={styles.note}>Checking your sign-in…</p>
      </main>
    );
  }
  if (!session) {
    return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  }
  return <>{children}</>;
}
