"use client";

import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { localDb, type LocalOutboxItem } from "@/lib/offline/db";
import { listWaitingNews, removeWaitingNews, sendNewsAgain, sendWaitingNews, type WaitingNews } from "@/lib/offline/news-outbox";
import {
  clearOfflineCacheSafely,
  dismissRejectedMutation,
  getMeta,
  pullDeltaFromServer,
  retryRejectedMutation,
  runSyncNow,
  savesWithoutAnswer,
  untilAnswered,
} from "@/lib/offline/sync-client";

interface SyncContextValue {
  isOnline: boolean;
  isSyncing: boolean;
  authExpired: boolean;
  outboxItems: LocalOutboxItem[];
  /** News with photos that waits on this phone, of the person who is signed in (spec 013). */
  newsItems: WaitingNews[];
  pendingCount: number;
  /** Left here by an older app, or refused and not yet looked at. Not a save that is on its way. */
  leftHere: number;
  openConflictsCount: number;
  lastSyncedAt: string | null;
  cachedMemberCount: number;
  syncNow: () => Promise<void>;
  /** For scores, where the next one comes soon: back as soon as the server has answered this save. */
  sendSave: (mutationId: string) => Promise<void>;
  refreshOfflineCache: () => Promise<void>;
  clearLocalCache: () => Promise<{ cleared: boolean; reason?: string }>;
  dismissRejected: (mutationId: string) => Promise<void>;
  retryRejected: (mutationId: string) => Promise<void>;
  refreshLocalState: () => Promise<void>;
  /** Sends the waiting news now, without the rest of the sync. */
  sendNewsNow: () => Promise<void>;
  retryNews: (id: string) => Promise<void>;
  removeNews: (id: string) => Promise<void>;
}

const SyncContext = React.createContext<SyncContextValue>({
  isOnline: true,
  isSyncing: false,
  authExpired: false,
  outboxItems: [],
  newsItems: [],
  pendingCount: 0,
  leftHere: 0,
  openConflictsCount: 0,
  lastSyncedAt: null,
  cachedMemberCount: 0,
  syncNow: async () => {},
  sendSave: async () => {},
  refreshOfflineCache: async () => {},
  clearLocalCache: async () => ({ cleared: true }),
  dismissRejected: async () => {},
  retryRejected: async () => {},
  refreshLocalState: async () => {},
  sendNewsNow: async () => {},
  retryNews: async () => {},
  removeNews: async () => {},
});

export function SyncProvider({ children }: { children: React.ReactNode }) {
  const { session, refreshSession } = useAuth();
  const [isOnline, setIsOnline] = React.useState(true);
  const [isSyncing, setIsSyncing] = React.useState(false);
  const [authExpired, setAuthExpired] = React.useState(false);
  const [outboxItems, setOutboxItems] = React.useState<LocalOutboxItem[]>([]);
  const [allNews, setAllNews] = React.useState<WaitingNews[]>([]);
  const [openConflictsCount, setOpenConflictsCount] = React.useState(0);
  const [lastSyncedAt, setLastSyncedAt] = React.useState<string | null>(null);
  const [cachedMemberCount, setCachedMemberCount] = React.useState(0);

  const refreshLocalState = React.useCallback(async () => {
    try {
      const [items, news, conflicts, lastSynced, count] = await Promise.all([
        localDb.sync_outbox.orderBy("created_at").toArray(),
        listWaitingNews(),
        getMeta<number>("open_conflicts_count", 0),
        getMeta<string | null>("last_synced_at", null),
        localDb.members.count(),
      ]);
      setOutboxItems(items);
      setAllNews(news);
      setOpenConflictsCount(conflicts);
      setLastSyncedAt(lastSynced);
      setCachedMemberCount(count);
    } catch {
      // Ignore IndexedDB unavailability in SSR
    }
  }, []);

  const profileId = session.authenticated ? (session.profile?.id ?? null) : null;

  const sendNewsNow = React.useCallback(async () => {
    if (profileId) await sendWaitingNews(profileId);
    await refreshLocalState();
  }, [profileId, refreshLocalState]);

  const sync = React.useCallback(async (score: boolean) => {
    // Signed out meanwhile: a save must still get its answer.
    if (!session.authenticated && !(await savesWithoutAnswer().catch(() => 0))) return;
    setIsSyncing(true);
    try {
      const outcome = await runSyncNow(score);
      setAuthExpired(outcome.authExpired);
      setOpenConflictsCount(outcome.openConflictsCount);
      if (outcome.lastSyncedAt) setLastSyncedAt(outcome.lastSyncedAt);
      await refreshLocalState();
      if (outcome.pushed > 0) {
        await refreshSession();
      }
      if (!outcome.authExpired) await sendNewsNow();
    } finally {
      setIsSyncing(false);
    }
  }, [session.authenticated, refreshLocalState, refreshSession, sendNewsNow]);
  const syncNow = React.useCallback(() => sync(false), [sync]);

  const sendSave = React.useCallback(
    async (mutationId: string) => {
      await untilAnswered(mutationId, () => sync(true));
      await refreshLocalState();
    },
    [sync, refreshLocalState],
  );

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

  const retryNews = React.useCallback(
    async (id: string) => {
      await sendNewsAgain(id);
      await sendNewsNow();
    },
    [sendNewsNow],
  );

  const removeNews = React.useCallback(
    async (id: string) => {
      await removeWaitingNews(id);
      await refreshLocalState();
    },
    [refreshLocalState],
  );

  // Is there a connection?
  React.useEffect(() => {
    const updateConnectivity = () => {
      setIsOnline(typeof navigator !== "undefined" ? navigator.onLine : true);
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
  // Signed out, all of it counts, so that nobody forgets it. Signed in, only what this person can send.
  const newsItems = React.useMemo(
    () => (profileId ? allNews.filter((n) => n.author_id === profileId) : allNews),
    [allNews, profileId],
  );
  const pendingCount =
    outboxItems.filter((i) => i.status === "QUEUED" || i.status === "RETRYING").length +
    newsItems.filter((n) => n.status === "QUEUED").length;

  const leftHere = outboxItems.filter((i) => i.status === "REJECTED" || i.direct_at === undefined).length + newsItems.length;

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
        isSyncing,
        authExpired,
        outboxItems,
        newsItems,
        pendingCount,
        leftHere,
        openConflictsCount,
        lastSyncedAt,
        cachedMemberCount,
        syncNow,
        sendSave,
        refreshOfflineCache,
        clearLocalCache,
        dismissRejected,
        retryRejected,
        refreshLocalState,
        sendNewsNow,
        retryNews,
        removeNews,
      }}
    >
      {children}
    </SyncContext.Provider>
  );
}

export function useSync() {
  return React.useContext(SyncContext);
}
