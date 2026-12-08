import { useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import type { Session } from "@supabase/supabase-js";
import { arrivedFromRecoveryLink, linkError, supabase } from "../../api/supabase.ts";
import { AuthContext, signedOut } from "./AuthContext.ts";
import type { AuthValue } from "./AuthContext.ts";
import { friendly } from "./authErrors.ts";
import { useRole } from "./useRole.ts";

/** Where email links send the user back to. Each must be in Supabase's redirect list. */
function backTo(path: string): string {
  return `${window.location.origin}${path}`;
}

/** Supabase returns { error } instead of throwing; turn it into a thrown, reworded Error. */
async function check<T extends { error: { message: string } | null }>(p: Promise<T>): Promise<T> {
  const result = await p;
  if (result.error) throw new Error(friendly(result.error.message));
  return result;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [loading, setLoading] = useState(supabase !== null);
  const token = session?.access_token ?? "";
  // Keyed on the user's id, so the hourly token refresh doesn't ask again.
  const { role, roleStatus } = useRole(session?.user.id ?? null, token);

  useEffect(() => {
    if (!supabase) return;
    // Fires once at start with the saved session, then on sign-in, sign-out and
    // the hourly token refresh, so `token` is always the current one.
    const { data } = supabase.auth.onAuthStateChange((_event, next) => {
      setSession(next);
      setLoading(false);
    });
    return () => data.subscription.unsubscribe();
  }, []);

  const value = useMemo<AuthValue>(() => {
    const client = supabase;
    if (!client) return signedOut;
    return {
      session,
      token,
      loading,
      configured: true,
      isGuest: session?.user.is_anonymous === true,
      recoveryLink: arrivedFromRecoveryLink,
      linkError,
      role,
      roleStatus,
      async signIn(email, password) {
        await check(client.auth.signInWithPassword({ email, password }));
      },
      async signUp(email, password) {
        const r = await check(
          client.auth.signUp({ email, password, options: { emailRedirectTo: backTo("/login") } }),
        );
        return { needsConfirmation: r.data.session === null };
      },
      async signOut() {
        // A global sign-out needs the server. If that call fails, supabase-js keeps the
        // saved session, and the next page load would sign the user back in. A local
        // sign-out needs no network and always removes the saved session.
        const { error } = await client.auth.signOut();
        if (error) await client.auth.signOut({ scope: "local" });
        setSession(null);
      },
      async signInAsGuest() {
        await check(client.auth.signInAnonymously());
      },
      async requestReset(email) {
        await check(
          client.auth.resetPasswordForEmail(email, { redirectTo: backTo("/reset-password") }),
        );
      },
      async updatePassword(password) {
        await check(client.auth.updateUser({ password }));
      },
    };
  }, [session, loading, token, role, roleStatus]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
