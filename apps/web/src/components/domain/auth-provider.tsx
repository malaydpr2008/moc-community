"use client";

import * as React from "react";
import { apiFetch, type AuthSession } from "@moc-community/api-client";

import { getMeta, setMeta } from "@/lib/offline/sync-client";

interface AuthContextValue {
  session: AuthSession;
  isLoading: boolean;
  refreshSession: () => Promise<void>;
  logout: () => Promise<void>;
}

const EMPTY_SESSION: AuthSession = {
  authenticated: false,
  has_workspace_access: false,
  is_global_admin: false,
  profile: null,
};

const SESSION_META_KEY = "cached_auth_session";

const AuthContext = React.createContext<AuthContextValue>({
  session: EMPTY_SESSION,
  isLoading: true,
  refreshSession: async () => {},
  logout: async () => {},
});

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [session, setSession] = React.useState<AuthSession>(EMPTY_SESSION);
  const [isLoading, setIsLoading] = React.useState(true);

  const refreshSession = React.useCallback(async () => {
    try {
      const res = await apiFetch<AuthSession>("/api/v1/auth/session/");
      if (res.ok && res.data) {
        setSession(res.data);
        if (res.data.authenticated) {
          await setMeta(SESSION_META_KEY, res.data);
        } else {
          await setMeta(SESSION_META_KEY, null);
        }
        return;
      }
    } catch {
      // Offline / network error: fall back to last cached session in IndexedDB
      const cached = await getMeta<AuthSession | null>(SESSION_META_KEY, null);
      if (cached && cached.authenticated) {
        setSession(cached);
        return;
      }
    } finally {
      setIsLoading(false);
    }
  }, []);

  React.useEffect(() => {
    void refreshSession();
  }, [refreshSession]);

  const logout = React.useCallback(async () => {
    try {
      await apiFetch("/api/v1/auth/logout/", { method: "POST" });
    } catch {
      // Clear local session even if offline
    }
    await setMeta(SESSION_META_KEY, null);
    setSession(EMPTY_SESSION);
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
