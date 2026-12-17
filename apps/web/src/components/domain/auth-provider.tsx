"use client";

import * as React from "react";
import { apiFetch, type AuthSession } from "@moc-community/api-client";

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
      } else {
        setSession(EMPTY_SESSION);
      }
    } catch {
      setSession(EMPTY_SESSION);
    } finally {
      setIsLoading(false);
    }
  }, []);

  React.useEffect(() => {
    void refreshSession();
  }, [refreshSession]);

  const logout = React.useCallback(async () => {
    await apiFetch("/api/v1/auth/logout/", { method: "POST" });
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
