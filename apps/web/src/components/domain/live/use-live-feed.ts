"use client";

import * as React from "react";
import type { LiveFeed } from "@moc-community/api-client";

import { fetchLiveFeed } from "@/lib/events/api";

export const LIVE_REFRESH_MS = 15_000;

/**
 * Spec 019 FR-002: the event's live feed, refreshed every 15 s while the page is visible. Each refresh
 * sends the version it has; an unchanged reply keeps the data. Offline, the last data stays on screen.
 */
export function useLiveFeed(slug: string, refreshMs = LIVE_REFRESH_MS) {
  const [feed, setFeed] = React.useState<LiveFeed | null>(null);
  const [checkedAt, setCheckedAt] = React.useState<number | null>(null);
  const [offline, setOffline] = React.useState(false);
  const [loading, setLoading] = React.useState(true);
  const versionRef = React.useRef<string | undefined>(undefined);

  const load = React.useCallback(async () => {
    try {
      const res = await fetchLiveFeed(slug, versionRef.current);
      if (res.ok && res.data) {
        if (!res.data.unchanged) {
          versionRef.current = res.data.version;
          setFeed(res.data);
        }
        setCheckedAt(Date.now());
        setOffline(false);
      } else if (res.status === 0) {
        setOffline(true);
      }
    } catch {
      setOffline(true);
    } finally {
      setLoading(false);
    }
  }, [slug]);

  React.useEffect(() => {
    versionRef.current = undefined;
    void load();
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") void load();
    }, refreshMs);
    const onVisible = () => {
      if (document.visibilityState === "visible") void load();
    };
    document.addEventListener("visibilitychange", onVisible);
    window.addEventListener("online", onVisible);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
      window.removeEventListener("online", onVisible);
    };
  }, [load, refreshMs]);

  /** Ask now, e.g. right after posting a notice. */
  const refresh = React.useCallback(() => {
    versionRef.current = undefined;
    return load();
  }, [load]);

  return { feed, checkedAt, offline, loading, refresh };
}

/** Re-renders every second so "Updated 10 s ago" stays true. */
export function useNow(intervalMs = 1000): number {
  const [now, setNow] = React.useState(() => Date.now());
  React.useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), intervalMs);
    return () => window.clearInterval(timer);
  }, [intervalMs]);
  return now;
}
