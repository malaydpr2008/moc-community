"use client";

import * as React from "react";
import { useTranslations } from "next-intl";
import { apiFetch, type AuthSession } from "@moc-community/api-client";

import {
  buildAuthRoleSignature,
  clearOfflineCacheOnLogout,
  getMeta,
  hasAuthRoleDowngradeOrUserChange,
  resetCursorAndStripRegistrationNotes,
  setMeta,
} from "@/lib/offline/sync-client";
import { setConnectionWords } from "@/lib/connection";
import { forgetAnswers } from "@/lib/offline-copies";

interface AuthContextValue {
  session: AuthSession;
  isLoading: boolean;
  refreshSession: () => Promise<void>;
  /** Ends the session here; returns the main site's sign-out page to visit next, if any (spec 007). */
  logout: () => Promise<string | null>;
}

const EMPTY_SESSION: AuthSession = {
  authenticated: false,
  has_workspace_access: false,
  is_global_admin: false,
  profile: null,
};

const SESSION_META_KEY = "cached_auth_session";

function didSessionDowngradeOrSwitch(prev: AuthSession, next: AuthSession): boolean {
  if (!prev.authenticated) return false;
  if (!next.authenticated) return true;
  if (prev.has_workspace_access && !next.has_workspace_access) return true;
  if (prev.is_global_admin && !next.is_global_admin) return true;
  const prevSig = buildAuthRoleSignature(prev.profile?.id, prev.profile?.roles);
  const nextSig = buildAuthRoleSignature(next.profile?.id, next.profile?.roles);
  if (!prevSig || !nextSig) return prevSig !== nextSig;
  return hasAuthRoleDowngradeOrUserChange(prevSig, nextSig);
}

/** Who is signed in, for noticing that another person now uses this phone. */
function personOf(session: AuthSession): string {
  return session.authenticated ? (session.profile?.id ?? "unknown") : "";
}

const AuthContext = React.createContext<AuthContextValue>({
  session: EMPTY_SESSION,
  isLoading: true,
  refreshSession: async () => {},
  logout: async () => null,
});

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [session, setSession] = React.useState<AuthSession>(EMPTY_SESSION);
  const [isLoading, setIsLoading] = React.useState(true);
  const prevSessionRef = React.useRef<AuthSession>(EMPTY_SESSION);

  const tDesk = useTranslations("desk");
  const tLoading = useTranslations("loading");
  React.useEffect(() => setConnectionWords(tDesk("offline"), tLoading("failed")), [tDesk, tLoading]);

  const refreshSession = React.useCallback(async () => {
    try {
      const res = await apiFetch<AuthSession>("/api/v1/auth/session/");
      if (res.ok && res.data) {
        const prevCached = await getMeta<AuthSession | null>(SESSION_META_KEY, null);
        const prev = prevCached?.authenticated ? prevCached : prevSessionRef.current;
        if (didSessionDowngradeOrSwitch(prev, res.data)) {
          if (!res.data.authenticated) {
            await clearOfflineCacheOnLogout();
          } else {
            await resetCursorAndStripRegistrationNotes();
          }
        }
        if (personOf(prev) !== personOf(res.data)) await forgetAnswers();
        prevSessionRef.current = res.data;
        setSession(res.data);
        // The offline copy is written in the background; the page need not wait for it.
        void setMeta(SESSION_META_KEY, res.data.authenticated ? res.data : null).catch(() => {});
        return;
      }
      // The server is restarting or too busy. That is not "signed out": treat it like no internet.
      throw new TypeError(`No session answer (${res.status})`);
    } catch {
      // Offline / network error: fall back to last cached session in IndexedDB
      const cached = await getMeta<AuthSession | null>(SESSION_META_KEY, null);
      if (cached && cached.authenticated) {
        prevSessionRef.current = cached;
        setSession(cached);
        return;
      }
    } finally {
      setIsLoading(false);
    }
  }, []);

  React.useEffect(() => {
    void refreshSession();
    // Opened without an answer from the site: find out who is signed in once the internet is back.
    const onOnline = () => void refreshSession();
    window.addEventListener("online", onOnline);
    return () => window.removeEventListener("online", onOnline);
  }, [refreshSession]);

  const logout = React.useCallback(async () => {
    let redirect: string | null = null;
    try {
      const res = await apiFetch<{ redirect: string }>("/api/v1/auth/logout/", { method: "POST" });
      redirect = res.ok ? (res.data?.redirect ?? null) : null;
    } catch {
      // Clear local session even if offline
    }
    await clearOfflineCacheOnLogout();
    await forgetAnswers();
    await setMeta(SESSION_META_KEY, null);
    prevSessionRef.current = EMPTY_SESSION;
    setSession(EMPTY_SESSION);
    return redirect;
  }, []);

  return (
    <AuthContext.Provider value={{ session, isLoading, refreshSession, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return React.useContext(AuthContext);
}
