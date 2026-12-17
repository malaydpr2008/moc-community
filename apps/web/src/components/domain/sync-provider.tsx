"use client";

import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { localDb, type LocalOutboxItem } from "@/lib/offline/db";
import {
  clearOfflineCacheSafely,
  dismissRejectedMutation,
  getMeta,
  pullDeltaFromServer,
  retryRejectedMutation,
  runSyncNow,
} from "@/lib/offline/sync-client";

interface SyncContextValue {
  isOnline: boolean;
  shellCached: boolean;
  isSyncing: boolean;
  authExpired: boolean;
  outboxItems: LocalOutboxItem[];
  pendingCount: number;
  openConflictsCount: number;
  lastSyncedAt: string | null;
  cachedMemberCount: number;
  syncNow: () => Promise<void>;
  refreshOfflineCache: () => Promise<void>;
  clearLocalCache: () => Promise<{ cleared: boolean; reason?: string }>;
  dismissRejected: (mutationId: string) => Promise<void>;
  retryRejected: (mutationId: string) => Promise<void>;
  refreshLocalState: () => Promise<void>;
}

const SyncContext = React.createContext<SyncContextValue>({
  isOnline: true,
  shellCached: false,
  isSyncing: false,
  authExpired: false,
  outboxItems: [],
  pendingCount: 0,
  openConflictsCount: 0,
  lastSyncedAt: null,
  cachedMemberCount: 0,
  syncNow: async () => {},
  refreshOfflineCache: async () => {},
  clearLocalCache: async () => ({ cleared: true }),
  dismissRejected: async () => {},
  retryRejected: async () => {},
  refreshLocalState: async () => {},
});

export function SyncProvider({ children }: { children: React.ReactNode }) {
  const { session, refreshSession } = useAuth();
  const [isOnline, setIsOnline] = React.useState(true);
  const [shellCached, setShellCached] = React.useState(false);
  const [isSyncing, setIsSyncing] = React.useState(false);
  const [authExpired, setAuthExpired] = React.useState(false);
  const [outboxItems, setOutboxItems] = React.useState<LocalOutboxItem[]>([]);
  const [openConflictsCount, setOpenConflictsCount] = React.useState(0);
  const [lastSyncedAt, setLastSyncedAt] = React.useState<string | null>(null);
  const [cachedMemberCount, setCachedMemberCount] = React.useState(0);

  const refreshLocalState = React.useCallback(async () => {
    try {
      const [items, conflicts, lastSynced, count] = await Promise.all([
        localDb.sync_outbox.orderBy("created_at").toArray(),
        getMeta<number>("open_conflicts_count", 0),
        getMeta<string | null>("last_synced_at", null),
        localDb.members.count(),
      ]);
      setOutboxItems(items);
      setOpenConflictsCount(conflicts);
      setLastSyncedAt(lastSynced);
      setCachedMemberCount(count);
    } catch {
      // Ignore IndexedDB unavailability in SSR
    }
  }, []);

  const syncNow = React.useCallback(async () => {
    if (!session.authenticated) return;
    setIsSyncing(true);
    try {
      const outcome = await runSyncNow();
      setAuthExpired(outcome.authExpired);
      setOpenConflictsCount(outcome.openConflictsCount);
      if (outcome.lastSyncedAt) setLastSyncedAt(outcome.lastSyncedAt);
      await refreshLocalState();
      if (outcome.pushed > 0) {
        await refreshSession();
      }
    } finally {
      setIsSyncing(false);
    }
  }, [session.authenticated, refreshLocalState, refreshSession]);

  const refreshOfflineCache = React.useCallback(async () => {
    if (!session.authenticated) return;
    setIsSyncing(true);
    try {
      const res = await pullDeltaFromServer();
      setAuthExpired(res.authExpired);
      setOpenConflictsCount(res.openConflictsCount);
      if (res.lastSyncedAt) setLastSyncedAt(res.lastSyncedAt);
      await refreshLocalState();
    } finally {
      setIsSyncing(false);
    }
  }, [session.authenticated, refreshLocalState]);

  const clearLocalCache = React.useCallback(async () => {
    const result = await clearOfflineCacheSafely();
    await refreshLocalState();
    return result;
  }, [refreshLocalState]);

  const dismissRejected = React.useCallback(
    async (mutationId: string) => {
      await dismissRejectedMutation(mutationId);
      await refreshLocalState();
    },
    [refreshLocalState],
  );

  const retryRejected = React.useCallback(
    async (mutationId: string) => {
      await retryRejectedMutation(mutationId);
      await refreshLocalState();
      await syncNow();
    },
    [refreshLocalState, syncNow],
  );

  // Track online/offline & Service Worker controller
  React.useEffect(() => {
    const updateConnectivity = () => {
      setIsOnline(typeof navigator !== "undefined" ? navigator.onLine : true);
      setShellCached(
        typeof navigator !== "undefined" &&
          "serviceWorker" in navigator &&
          Boolean(navigator.serviceWorker.controller),
      );
    };
    updateConnectivity();
    void refreshLocalState();

    const onOnline = () => {
      setIsOnline(true);
      void syncNow();
    };
    const onOffline = () => setIsOnline(false);
    const onVisibility = () => {
      if (document.visibilityState === "visible" && navigator.onLine) {
        void syncNow();
      }
    };

    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    document.addEventListener("visibilitychange", onVisibility);

    return () => {
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [refreshLocalState, syncNow]);

  // Initial pull/sync once authenticated
  React.useEffect(() => {
    if (session.authenticated && isOnline) {
      setAuthExpired(false);
      void syncNow();
    }
  }, [session.authenticated, isOnline, syncNow]);

  // 30-second periodic sync while online and outbox has pending items
  const pendingCount = outboxItems.filter(
    (i) => i.status === "QUEUED" || i.status === "RETRYING",
  ).length;

  React.useEffect(() => {
    if (!session.authenticated || !isOnline || pendingCount === 0) return;
    const timer = setInterval(() => {
      void syncNow();
    }, 30_000);
    return () => clearInterval(timer);
  }, [session.authenticated, isOnline, pendingCount, syncNow]);

  return (
    <SyncContext.Provider
      value={{
        isOnline,
        shellCached,
        isSyncing,
        authExpired,
        outboxItems,
        pendingCount,
        openConflictsCount,
        lastSyncedAt,
        cachedMemberCount,
        syncNow,
        refreshOfflineCache,
        clearLocalCache,
        dismissRejected,
        retryRejected,
        refreshLocalState,
      }}
    >
      {children}
    </SyncContext.Provider>
  );
}

export function useSync() {
  return React.useContext(SyncContext);
}
